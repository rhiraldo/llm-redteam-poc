data "aws_availability_zones" "available" {
  state = "available"
}

resource "aws_vpc" "this" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true
  tags                 = { Name = var.name }
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id
  tags   = { Name = var.name }
}

# Single public subnet: no NAT gateway and no load balancer, which keeps the POC cheap.
resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.this.id
  cidr_block              = cidrsubnet(var.vpc_cidr, 8, 1)
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = false
  tags                    = { Name = "${var.name}-public" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }
  tags = { Name = "${var.name}-public" }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

# GitHub publishes the IP ranges its webhooks come from.
data "http" "github_meta" {
  count = var.allow_github_webhooks ? 1 : 0
  url   = "https://api.github.com/meta"
  request_headers = {
    Accept = "application/json"
  }
}

locals {
  github_hook_cidrs = var.allow_github_webhooks ? [
    for c in jsondecode(data.http.github_meta[0].response_body).hooks : c if can(regex("\\.", c))
  ] : []
}

resource "aws_security_group" "node" {
  name        = "${var.name}-node"
  description = "k3s node for the red teaming POC"
  vpc_id      = aws_vpc.this.id

  ingress {
    description = "HTTP ingress (Jenkins, Spinnaker, app, promptfoo viewer) from your IP"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = concat(var.allowed_cidrs, var.web_only_cidrs)
  }

  # Browsers only expose crypto.subtle (promptfoo viewer) and the microphone (voice UI) on
  # HTTPS, so open 443 too. Traefik serves its self-signed default cert there.
  ingress {
    description = "HTTPS ingress (Traefik default cert) from your IP"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = concat(var.allowed_cidrs, var.web_only_cidrs)
  }

  ingress {
    description = "Kubernetes API from your IP (kubectl/helm from your laptop)"
    from_port   = 6443
    to_port     = 6443
    protocol    = "tcp"
    cidr_blocks = var.allowed_cidrs
  }

  dynamic "ingress" {
    for_each = length(local.github_hook_cidrs) > 0 ? [1] : []
    content {
      description = "GitHub webhooks to Jenkins"
      from_port   = 80
      to_port     = 80
      protocol    = "tcp"
      cidr_blocks = local.github_hook_cidrs
    }
  }

  egress {
    description = "Outbound: image pulls, GitHub, Anthropic API"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "${var.name}-node" }
}
