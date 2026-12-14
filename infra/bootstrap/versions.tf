terraform {
  required_version = ">= 1.11"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }

  # Local state on purpose: this module creates the bucket every other state lives in (ADR-0003). The state file
  # is git-ignored; the resources are few, stable and importable.
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project     = var.prefix
      Environment = "shared"
      Spec        = "mvp-online"
      ManagedBy   = "terraform/bootstrap"
    }
  }
}
