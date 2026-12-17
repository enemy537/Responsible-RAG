# Dependency layers published from the B4 zips (backend/dist/layers/). The zips are
# named by content hash, and source_code_hash makes a new layer version appear only
# when the contents change.
terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }
}

locals {
  zips = {
    deps-core   = var.deps_core_zip
    deps-api    = var.deps_api_zip
    deps-ingest = var.deps_ingest_zip
  }
}

resource "aws_lambda_layer_version" "this" {
  for_each = local.zips

  layer_name               = "${var.name_prefix}-${each.key}"
  filename                 = each.value
  source_code_hash         = filebase64sha256(each.value)
  compatible_runtimes      = ["python3.13"]
  compatible_architectures = ["arm64"]
}
