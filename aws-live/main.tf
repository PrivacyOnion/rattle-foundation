terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

variable "region" {
  type = string
}

variable "execution_role_arn" {
  type = string
}

variable "subnet_ids" {
  type = list(string)
}

variable "security_group_ids" {
  type = list(string)
}

provider "aws" {
  region = var.region
}

resource "aws_ecr_repository" "notes" {
  name                 = "notes"
  image_tag_mutability = "IMMUTABLE"
}

resource "aws_ecs_cluster" "notes" {
  name = "notes"
}

resource "aws_ecs_task_definition" "notes" {
  family                   = "notes"
  execution_role_arn       = var.execution_role_arn
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "256"
  memory                   = "512"
  volume {
    name = "data"
  }
  container_definitions = jsonencode([{
    name                   = "notes"
    image                  = "public.ecr.aws/docker/library/busybox:1.36"
    essential              = true
    user                   = "65534:65534"
    readonlyRootFilesystem = true
    portMappings           = [{ containerPort = 8080, protocol = "tcp" }]
    environment            = [{ name = "PORT", value = "8080" }]
    mountPoints            = [{ sourceVolume = "data", containerPath = "/data" }]
  }])
}

resource "aws_ecs_service" "notes" {
  name            = "notes"
  cluster         = aws_ecs_cluster.notes.id
  task_definition = aws_ecs_task_definition.notes.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = var.subnet_ids
    security_groups  = var.security_group_ids
    assign_public_ip = true
  }
}
