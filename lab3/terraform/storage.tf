resource "aws_sqs_queue" "failed" {
  name                      = "${local.name}-dead-letter"
  message_retention_seconds = 1209600
  sqs_managed_sse_enabled   = true
}

resource "aws_sqs_queue" "telemetry" {
  name                       = "${local.name}-telemetry"
  message_retention_seconds  = 345600
  visibility_timeout_seconds = local.worker_timeout * 6 + local.batching_window
  sqs_managed_sse_enabled    = true

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.failed.arn
    maxReceiveCount     = 3
  })
}

resource "aws_sqs_queue_redrive_allow_policy" "failed" {
  queue_url = aws_sqs_queue.failed.id
  redrive_allow_policy = jsonencode({
    redrivePermission = "byQueue"
    sourceQueueArns   = [aws_sqs_queue.telemetry.arn]
  })
}

resource "aws_dynamodb_table" "raw" {
  name         = "${local.name}-raw"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "sensor_id"
  range_key    = "measured_at"

  attribute {
    name = "sensor_id"
    type = "S"
  }
  attribute {
    name = "measured_at"
    type = "S"
  }
}
