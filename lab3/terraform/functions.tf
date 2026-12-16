locals {
  handlers = {
    ingest  = "ingest.handler"
    worker  = "worker.handler"
    history = "history.handler"
    schema  = "database.migrate"
  }
  private_handlers = toset(["worker", "history", "schema"])
  connect_arn      = "arn:aws:rds-db:${local.region}:${local.account}:dbuser:${split(":", aws_db_proxy.lab.arn)[6]}/${local.db_user}"
  db_env = {
    DB_NAME = local.db_name
    DB_USER = local.db_user
    DB_HOST = aws_db_proxy.lab.endpoint
  }
  shared_api_env = {
    API_KEY = random_password.api_key.result
  }
  environments = {
    ingest  = merge(local.shared_api_env, { QUEUE_URL = aws_sqs_queue.telemetry.url })
    worker  = merge(local.db_env, { RAW_TABLE = aws_dynamodb_table.raw.name })
    history = merge(local.shared_api_env, local.db_env, { RAW_TABLE = aws_dynamodb_table.raw.name })
    schema  = local.db_env
  }
  app_permissions = {
    ingest = [
      { Effect = "Allow", Action = "sqs:SendMessage", Resource = aws_sqs_queue.telemetry.arn }
    ]
    worker = [
      { Effect = "Allow", Action = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"], Resource = aws_sqs_queue.telemetry.arn },
      { Effect = "Allow", Action = ["dynamodb:PutItem", "dynamodb:GetItem"], Resource = aws_dynamodb_table.raw.arn },
      { Effect = "Allow", Action = "rds-db:connect", Resource = local.connect_arn }
    ]
    history = [
      { Effect = "Allow", Action = "dynamodb:Query", Resource = aws_dynamodb_table.raw.arn },
      { Effect = "Allow", Action = "rds-db:connect", Resource = local.connect_arn }
    ]
    schema = [
      { Effect = "Allow", Action = "rds-db:connect", Resource = local.connect_arn }
    ]
  }
}

resource "aws_cloudwatch_log_group" "function" {
  for_each          = local.handlers
  name              = "/aws/lambda/${local.name}-${each.key}"
  retention_in_days = 3
}

resource "aws_iam_role" "function" {
  for_each = local.handlers
  name     = "${local.name}-${each.key}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "application" {
  for_each = local.handlers
  role     = aws_iam_role.function[each.key].id
  name     = "lab-permissions"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [{
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.function[each.key].arn}:*"
      }],
      local.app_permissions[each.key]
    )
  })
}

resource "aws_iam_role_policy_attachment" "vpc" {
  for_each   = local.private_handlers
  role       = aws_iam_role.function[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_lambda_function" "app" {
  for_each         = local.handlers
  function_name    = "${local.name}-${each.key}"
  role             = aws_iam_role.function[each.key].arn
  filename         = local.bundle
  source_code_hash = filebase64sha256(local.bundle)
  handler          = each.value
  runtime          = "python3.12"
  architectures    = ["x86_64"]
  memory_size      = each.key == "worker" ? 256 : 192
  timeout          = each.key == "worker" ? local.worker_timeout : 12

  environment {
    variables = local.environments[each.key]
  }

  dynamic "vpc_config" {
    for_each = contains(local.private_handlers, each.key) ? [1] : []
    content {
      subnet_ids         = [for subnet in aws_subnet.private : subnet.id]
      security_group_ids = [aws_security_group.layer["lambda"].id]
    }
  }

  depends_on = [aws_iam_role_policy.application, aws_iam_role_policy_attachment.vpc,
  aws_route_table_association.private, aws_db_proxy_target.postgres]
}

resource "aws_lambda_event_source_mapping" "telemetry" {
  event_source_arn                   = aws_sqs_queue.telemetry.arn
  function_name                      = aws_lambda_function.app["worker"].arn
  batch_size                         = 10
  maximum_batching_window_in_seconds = local.batching_window
  function_response_types            = ["ReportBatchItemFailures"]

  scaling_config {
    maximum_concurrency = 2
  }
}
