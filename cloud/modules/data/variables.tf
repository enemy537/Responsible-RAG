variable "name_prefix" {
  description = "Prefix applied to every resource name."
  type        = string
}

variable "site_origins" {
  description = "Browser origins allowed to PUT to the uploads bucket (CORS)."
  type        = list(string)
}
