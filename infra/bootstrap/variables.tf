variable "region" {
  description = "Where everything runs (ADR-0003)."
  type        = string
  default     = "eu-north-1"
}

variable "prefix" {
  description = "Every resource's name starts with it; the deploy role can touch nothing else."
  type        = string
  default     = "fantadamus"
}

variable "budget_amount" {
  description = "The monthly cost, in USD, the alarm measures against (private configuration)."
  type        = number
  default     = 10
}

variable "budget_email" {
  description = "Who the budget's alarms go to (private configuration; never in the repository)."
  type        = string
  sensitive   = true
}

variable "layer_account" {
  description = "The AWS account that publishes the Lambda Web Adapter layer (ADR-0003)."
  type        = string
  default     = "753240598075"
}
