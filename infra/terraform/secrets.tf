# Admin passwords are generated here and kept in Secrets Manager.
# Note: they are also in the local terraform state file; keep it private (it's gitignored).
resource "random_password" "jenkins_admin" {
  length  = 24
  special = false
}

resource "random_password" "spinnaker_admin" {
  length  = 24
  special = false
}

resource "aws_secretsmanager_secret" "admin" {
  name                    = "${var.name}/admin"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "admin" {
  secret_id = aws_secretsmanager_secret.admin.id
  secret_string = jsonencode({
    jenkins_user       = "admin"
    jenkins_password   = random_password.jenkins_admin.result
    spinnaker_user     = "admin"
    spinnaker_password = random_password.spinnaker_admin.result
  })
}

# Values for these are set out of band (see README) so they never land in terraform state.
resource "aws_secretsmanager_secret" "anthropic" {
  name                    = "${var.name}/anthropic-api-key"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret" "github" {
  name                    = "${var.name}/github-token"
  description             = "Fine-grained GitHub PAT with read access to the repo (Jenkins checkout + webhook status)."
  recovery_window_in_days = 0
}
