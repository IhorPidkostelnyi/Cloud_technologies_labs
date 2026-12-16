output "api_base_url" {
  value = aws_apigatewayv2_api.lab.api_endpoint
}

output "ingest_url" {
  value = "${aws_apigatewayv2_api.lab.api_endpoint}/measurements"
}

output "api_key" {
  value     = random_password.api_key.result
  sensitive = true
}

output "schema_function" {
  value = aws_lambda_function.app["schema"].function_name
}

output "worker_function" {
  value = aws_lambda_function.app["worker"].function_name
}

output "dead_letter_url" {
  value = aws_sqs_queue.failed.url
}

output "queue_url" {
  value = aws_sqs_queue.telemetry.url
}

output "raw_table" {
  value = aws_dynamodb_table.raw.name
}

output "db_identifier" {
  value = aws_db_instance.postgres.identifier
}

output "vpc_id" {
  value = aws_vpc.lab.id
}
