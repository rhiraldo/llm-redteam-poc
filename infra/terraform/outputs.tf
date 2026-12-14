output "instance_id" {
  value = aws_instance.node.id
}

output "public_ip" {
  value = local.public_ip
}

output "base_domain" {
  value = local.base_domain
}

output "urls" {
  value = {
    jenkins   = "http://jenkins.${local.base_domain}"
    spinnaker = "http://spinnaker.${local.base_domain}"
    app       = "http://app.${local.base_domain}"
    staging   = "http://staging.${local.base_domain}"
    redteam   = "http://redteam.${local.base_domain}"
  }
}

output "secret_names" {
  value = {
    admin     = aws_secretsmanager_secret.admin.name
    anthropic = aws_secretsmanager_secret.anthropic.name
    github    = aws_secretsmanager_secret.github.name
  }
}
