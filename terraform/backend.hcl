bucket         = "riskuw-terraform-state"
key            = "prod/terraform.tfstate"
region         = "eu-central-1"
encrypt        = true
dynamodb_table = "terraform-locks"