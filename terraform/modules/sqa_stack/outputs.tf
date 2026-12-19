output "artifacts_bucket_name" {
  description = "Name of the KMS-encrypted S3 bucket storing policies, questionnaires, and exports."
  value       = aws_s3_bucket.artifacts.bucket
}

output "aurora_endpoint" {
  description = "Writer endpoint for the Aurora PostgreSQL Serverless v2 cluster."
  value       = aws_rds_cluster.pgvector.endpoint
}

output "bedrock_guardrail_id" {
  description = "Identifier of the Amazon Bedrock Guardrail protecting questionnaire traffic."
  value       = aws_bedrock_guardrail.sqa.guardrail_id
}

output "ecs_cluster_arn" {
  description = "ARN of the ECS Fargate cluster hosting the API and reviewer UI."
  value       = aws_ecs_cluster.main.arn
}

output "kms_key_arn" {
  description = "ARN of the customer-managed KMS key encrypting stateful services."
  value       = aws_kms_key.sqa.arn
}
