variable "name" {
  description = "Name prefix for every resource."
  type        = string
  default     = "llm-redteam-poc"
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "instance_type" {
  description = "4 vCPU / 16 GB is the floor for app + Jenkins + Spinnaker on one node. m6a avoids burst-credit surprises."
  type        = string
  default     = "m6a.xlarge"
}

variable "root_volume_gb" {
  type    = number
  default = 60
}

variable "allowed_cidrs" {
  description = "Your public IP(s) in CIDR form, e.g. [\"203.0.113.10/32\"]. Only these can reach the UIs and the Kubernetes API."
  type        = list(string)
}

variable "web_only_cidrs" {
  description = "Extra CIDRs allowed to the web UIs only (ports 80 and 443), not the Kubernetes API."
  type        = list(string)
  default     = []
}

variable "allow_github_webhooks" {
  description = "Open port 80 to GitHub's webhook source ranges so pushes trigger Jenkins instantly."
  type        = bool
  default     = true
}

variable "vpc_cidr" {
  type    = string
  default = "10.20.0.0/16"
}
