resource "aws_bedrock_guardrail" "sqa" {
  name                      = "sqa-${var.environment}-guardrail"
  description               = "PII redaction, prompt attack defense, and contextual grounding guardrail"
  blocked_input_messaging   = "Input blocked by security policy guardrail."
  blocked_outputs_messaging = "Output blocked pending human security review."
  kms_key_arn               = aws_kms_key.sqa.arn

  content_policy_config {
    filters_config {
      input_strength  = "HIGH"
      output_strength = "NONE"
      type            = "PROMPT_ATTACK"
    }
  }

  sensitive_information_policy_config {
    pii_entities_config {
      action = "ANONYMIZE"
      type   = "EMAIL"
    }
    pii_entities_config {
      action = "ANONYMIZE"
      type   = "PHONE"
    }
    regexes_config {
      action      = "ANONYMIZE"
      description = "Singapore NRIC and FIN identifier pattern"
      name        = "sg_nric_fin"
      pattern     = "\\b[STFGM][0-9]{7}[A-Z]\\b"
    }
  }

  contextual_grounding_policy_config {
    filters_config {
      threshold = 0.75
      type      = "GROUNDING"
    }
    filters_config {
      threshold = 0.70
      type      = "RELEVANCE"
    }
  }
}

resource "aws_ecs_cluster" "main" {
  name = "sqa-${var.environment}-cluster"

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_ecs_task_definition" "api" {
  family                   = "sqa-${var.environment}-api"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "512"
  memory                   = "1024"
  execution_role_arn       = aws_iam_role.ecs_execution.arn
  task_role_arn            = aws_iam_role.ecs_task.arn

  container_definitions = jsonencode([
    {
      name                   = "api"
      image                  = var.api_image_uri
      essential              = true
      readonlyRootFilesystem = true
      portMappings = [
        {
          containerPort = 8000
          protocol      = "tcp"
        }
      ]
      environment = [
        { name = "SQA_LLM_MODE", value = "bedrock" },
        { name = "SQA_VECTOR_BACKEND", value = "pgvector" },
        { name = "SQA_BEDROCK_REGION", value = var.aws_region },
        { name = "SQA_BEDROCK_MODEL_ID", value = var.bedrock_model_id },
        { name = "SQA_BEDROCK_GUARDRAIL_ID", value = aws_bedrock_guardrail.sqa.guardrail_id },
        { name = "SQA_BEDROCK_GUARDRAIL_VERSION", value = aws_bedrock_guardrail.sqa.version }
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.api.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "api"
        }
      }
    }
  ])
}

resource "aws_ecs_task_definition" "ui" {
  family                   = "sqa-${var.environment}-ui"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "512"
  memory                   = "1024"
  execution_role_arn       = aws_iam_role.ecs_execution.arn
  task_role_arn            = aws_iam_role.ecs_task.arn

  container_definitions = jsonencode([
    {
      name                   = "ui"
      image                  = var.ui_image_uri
      essential              = true
      readonlyRootFilesystem = true
      portMappings = [
        {
          containerPort = 8501
          protocol      = "tcp"
        }
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.ui.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "ui"
        }
      }
    }
  ])
}

resource "aws_ecs_service" "api" {
  name            = "sqa-${var.environment}-api"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.api.arn
  desired_count   = var.environment == "prod" ? 2 : 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = aws_subnet.private[*].id
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = false
  }
}

resource "aws_ecs_service" "ui" {
  name            = "sqa-${var.environment}-ui"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.ui.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = aws_subnet.private[*].id
    security_groups  = [aws_security_group.ecs.id]
    assign_public_ip = false
  }
}
