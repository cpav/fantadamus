variable "region" {
  type    = string
  default = "eu-north-1"
}

variable "prefix" {
  description = "Every name starts with it: the deploy role can touch nothing else."
  type        = string
  default     = "fantadamus"
}

variable "package" {
  description = "The Lambdas' zip, from `make package`."
  type        = string
}

variable "layer_account" {
  description = "The account that publishes the Lambda Web Adapter layer (ADR-0003)."
  type        = string
  default     = "753240598075"
}

variable "layer_version" {
  type    = number
  default = 30
}

variable "read_from_aws" {
  description = "The approved sites ADR-0010's result lets Fantadamus read from AWS, comma-separated; none before."
  type        = string
  default     = ""
}

variable "alert_emails" {
  description = "Each player's address for the alerts, by their user (private configuration)."
  type        = map(string)
  default     = {}
  sensitive   = true
}

variable "schedule" {
  type    = string
  default = "rate(15 minutes)"
}

variable "endpoint_concurrency" {
  description = "The most requests the endpoint serves at once: what a flood can cost (R4.5)."
  type        = number
  default     = 4
}

variable "reserve_concurrency" {
  description = <<-EOT
    Reserve the endpoint's cap and the collector's one-at-a-time (R4.5, design C3). An account whose Lambda quota is
    10 allows no reservation: then both run unreserved, the account's limit bounds a flood, and the endpoint never
    invokes the collector, so only the schedule writes the lake (the owner, 2026-12-15).
  EOT
  type        = bool
  default     = true
}

variable "account_id" {
  description = "Set only for the offline plan snapshot; otherwise the caller's account."
  type        = string
  default     = null
}

variable "offline" {
  description = "Plan without AWS: for the snapshot in CI only."
  type        = bool
  default     = false
}
