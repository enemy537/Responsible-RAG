variable "domain_name" {
  description = "Sending domain (apex of the site)."
  type        = string
}

variable "zone_id" {
  description = "Route 53 hosted zone ID of domain_name (from the dns module)."
  type        = string
}

variable "from_local_part" {
  description = "Local part of the From address."
  type        = string
  default     = "no-reply"
}
