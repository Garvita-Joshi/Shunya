variable "aws_region" {
  description = "AWS region for Shunya infrastructure."
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Resource name prefix."
  type        = string
  default     = "shunya"
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)."
  type        = string
  default     = "prod"
}

variable "db_instance_class" {
  description = "RDS PostgreSQL instance class."
  type        = string
  default     = "db.t4g.micro"
}

variable "db_username" {
  description = "RDS PostgreSQL master username."
  type        = string
  default     = "shunya_admin"
}

variable "db_password" {
  description = "RDS PostgreSQL master password (supply via TF_VAR_db_password or Secrets Manager)."
  type        = string
  sensitive   = true
}

variable "subnet_ids" {
  description = "Private subnet IDs for RDS subnet group."
  type        = list(string)
  default     = []
}

variable "security_group_ids" {
  description = "VPC security group IDs allowed to reach RDS."
  type        = list(string)
  default     = []
}
