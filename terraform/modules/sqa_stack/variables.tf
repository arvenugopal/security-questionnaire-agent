variable "environment" {
  description = "Deployment environment name (dev or prod)."
  type        = string
}

variable "aws_region" {
  description = "Primary AWS region (default Singapore ap-southeast-1)."
  type        = string
  default     = "ap-southeast-1"
}

variable "availability_zones" {
  description = "Explicit availability zones for subnet placement."
  type        = list(string)
  default     = ["ap-southeast-1a", "ap-southeast-1b"]
}

variable "vpc_cidr" {
  description = "CIDR block for the dedicated application VPC."
  type        = string
  default     = "10.42.0.0/16"
}

variable "api_image_uri" {
  description = "Container image URI for the FastAPI backend service."
  type        = string
}

variable "ui_image_uri" {
  description = "Container image URI for the Streamlit reviewer UI service."
  type        = string
}

variable "bedrock_model_id" {
  description = "Amazon Bedrock foundation model identifier."
  type        = string
  default     = "anthropic.claude-3-5-sonnet-20241022-v2:0"
}

variable "aurora_min_capacity" {
  description = "Aurora PostgreSQL Serverless v2 minimum ACU."
  type        = number
  default     = 0.5
}

variable "aurora_max_capacity" {
  description = "Aurora PostgreSQL Serverless v2 maximum ACU."
  type        = number
  default     = 4.0
}

variable "deletion_protection" {
  description = "Enable deletion protection for stateful Aurora cluster resources."
  type        = bool
  default     = true
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention period in days."
  type        = number
  default     = 365
}
