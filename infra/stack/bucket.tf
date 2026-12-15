resource "aws_s3_bucket" "home" {
  #checkov:skip=CKV2_AWS_62:nothing acts on a change to the home: the endpoint reads the collector's marker
  #checkov:skip=CKV_AWS_18:versioning keeps 30 days of old versions; access logs would need a bucket of their own
  #checkov:skip=CKV_AWS_144:one region: the home is versioned, and the round's facts can be collected again
  #checkov:skip=CKV_AWS_145:SSE-S3 encrypts it at rest; a customer key costs 1 USD a month, and the roles and the boundary would need KMS rights
  bucket = local.home
}

resource "aws_s3_bucket_ownership_controls" "home" {
  bucket = aws_s3_bucket.home.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_versioning" "home" {
  bucket = aws_s3_bucket.home.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "home" {
  bucket = aws_s3_bucket.home.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "home" {
  bucket                  = aws_s3_bucket.home.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "home" {
  bucket = aws_s3_bucket.home.id
  rule {
    id     = "old-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
  rule {
    id     = "old-packages"
    status = "Enabled"
    filter {
      prefix = "deploy/"
    }
    expiration {
      days = 30 # Lambda keeps its own copy of the code it runs
    }
  }
}

resource "aws_s3_bucket_policy" "home" {
  bucket = aws_s3_bucket.home.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "TlsOnly"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.home.arn, "${aws_s3_bucket.home.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
}
