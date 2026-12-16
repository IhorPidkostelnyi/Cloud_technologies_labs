terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.7"
    }
  }
}

provider "aws" {
  region              = "eu-north-1"
  profile             = var.aws_profile
  allowed_account_ids = [var.aws_account_id]

  default_tags {
    tags = {
      Project   = "CloudLab3"
      ManagedBy = "Terraform"
    }
  }
}

variable "aws_profile" {
  type    = string
  default = "cloud-lab-admin"
}

variable "aws_account_id" {
  type        = string
  description = "12-digit AWS account ID."
  validation {
    condition     = can(regex("^[0-9]{12}$", var.aws_account_id))
    error_message = "Enter a 12-digit AWS account ID."
  }
}

locals {
  name            = "cloudlab3"
  region          = "eu-north-1"
  account         = var.aws_account_id
  bundle          = "${path.module}/lambda.zip"
  db_name         = "telemetry"
  db_user         = "lab3admin"
  worker_timeout  = 15
  batching_window = 1
}

resource "random_password" "api_key" {
  length  = 40
  special = false
}
