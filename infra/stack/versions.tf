terraform {
  required_version = ">= 1.11"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }

  # Remote state in the bootstrap's bucket; `make deploy` passes the bucket from private configuration.
  backend "s3" {
    key          = "stack/terraform.tfstate"
    use_lockfile = true
    encrypt      = true
  }
}

provider "aws" {
  region = var.region

  # Offline only, for the plan snapshot in CI: no credentials read, no account looked up (ADR-0002).
  skip_credentials_validation = var.offline
  skip_requesting_account_id  = var.offline
  skip_metadata_api_check     = var.offline

  default_tags {
    tags = {
      Project     = var.prefix
      Environment = "online"
      Spec        = "mvp-online"
      ManagedBy   = "terraform/stack"
    }
  }
}
