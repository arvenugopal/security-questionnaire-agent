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

  environment         = "dev"
  aws_region          = "ap-southeast-1"
  vpc_cidr            = "10.42.0.0/16"
  api_image_uri       = "111122223333.dkr.ecr.ap-southeast-1.amazonaws.com/sqa-api:dev"
  ui_image_uri        = "111122223333.dkr.ecr.ap-southeast-1.amazonaws.com/sqa-ui:dev"
  aurora_min_capacity = 0.5
  aurora_max_capacity = 2.0
  deletion_protection = true
  log_retention_days  = 365
}

output "artifacts_bucket_name" {
  description = "Dev S3 bucket for policies, questionnaires, and exports."
  value       = module.sqa.artifacts_bucket_name
}

output "bedrock_guardrail_id" {
  description = "Dev Amazon Bedrock Guardrail ID."
  value       = module.sqa.bedrock_guardrail_id
}
