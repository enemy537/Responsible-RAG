# S3 Vectors: one vector bucket, two indexes (spec §2.1). Requires the AWS provider
# resources aws_s3vectors_vector_bucket / aws_s3vectors_index (verified in versions.tf lock).

terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }
}

resource "aws_s3vectors_vector_bucket" "this" {
  vector_bucket_name = "${var.name_prefix}-vectors"

  encryption_configuration {
    sse_type = "AES256"
  }
}

resource "aws_s3vectors_index" "this" {
  for_each = toset(var.index_names)

  vector_bucket_name = aws_s3vectors_vector_bucket.this.vector_bucket_name
  index_name         = each.value
  data_type          = "float32"
  dimension          = var.dimension
  distance_metric    = "cosine"

  # chunk_text is stored with every vector but never filtered on; marking it
  # non-filterable lifts the 2 KB filterable-metadata limit.
  metadata_configuration {
    non_filterable_metadata_keys = ["chunk_text"]
  }
}
