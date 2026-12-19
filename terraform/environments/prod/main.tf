terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.70.0"
    }
  }
}

provider "aws" {
  region = "ap-southeast-1"
}

module "sqa" {
  source = "../../modules/sqa_stack"

  environment         = "prod"
  aws_region          = "ap-southeast-1"
  vpc_cidr            = "10.43.0.0/16"
  api_image_uri       = "111122223333.dkr.ecr.ap-southeast-1.amazonaws.com/sqa-api:prod"
  ui_image_uri        = "111122223333.dkr.ecr.ap-southeast-1.amazonaws.com/sqa-ui:prod"
  aurora_min_capacity = 1.0
  aurora_max_capacity = 8.0
  deletion_protection = true
  log_retention_days  = 365
}

output "artifacts_bucket_name" {
  description = "Prod S3 bucket for policies, questionnaires, and exports."
  value       = module.sqa.artifacts_bucket_name
}

output "bedrock_guardrail_id" {
  description = "Prod Amazon Bedrock Guardrail ID."
  value       = module.sqa.bedrock_guardrail_id
}
