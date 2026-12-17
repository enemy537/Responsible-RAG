# Partial configuration: the bucket name comes from `-backend-config=backend.hcl`
# (copy backend.hcl.example), so no account-specific value lives in git.
terraform {
  backend "s3" {
    key          = "responsible-rag/terraform.tfstate"
    encrypt      = true
    use_lockfile = true # native S3 lock, no DynamoDB lock table
  }
}
