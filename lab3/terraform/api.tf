locals {
  routes = {
    ingest  = { key = "POST /measurements", permission = "POST/measurements" }
    history = { key = "GET /sensors/{sensor_id}/history", permission = "GET/sensors/*/history" }
  }
}

resource "aws_apigatewayv2_api" "lab" {
  name          = local.name
  protocol_type = "HTTP"
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/apigateway/${local.name}"
  retention_in_days = 3
}

resource "aws_apigatewayv2_stage" "lab" {
  api_id      = aws_apigatewayv2_api.lab.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_burst_limit = 200
    throttling_rate_limit  = 160
  }

  route_settings {
    route_key              = local.routes.history.key
    throttling_burst_limit = 5
    throttling_rate_limit  = 3
  }

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api.arn
    format = jsonencode({
      requestId = "$context.requestId"
      route     = "$context.routeKey"
      status    = "$context.status"
      latencyMs = "$context.responseLatency"
    })
  }
  depends_on = [aws_apigatewayv2_route.app, aws_lambda_permission.api]
}

resource "aws_apigatewayv2_integration" "app" {
  for_each               = local.routes
  api_id                 = aws_apigatewayv2_api.lab.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.app[each.key].invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "app" {
  for_each  = local.routes
  api_id    = aws_apigatewayv2_api.lab.id
  route_key = each.value.key
  target    = "integrations/${aws_apigatewayv2_integration.app[each.key].id}"
}

resource "aws_lambda_permission" "api" {
  for_each      = local.routes
  statement_id  = "AllowApiGateway"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.app[each.key].function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.lab.execution_arn}/$default/${each.value.permission}"
}
