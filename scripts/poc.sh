#!/usr/bin/env bash
# Day-to-day helper for the POC environment. Run from the repo root on YOUR machine.
#   ./scripts/poc.sh up          terraform apply
#   ./scripts/poc.sh secrets     store your Anthropic key + GitHub token in Secrets Manager (prompted, not echoed)
#   ./scripts/poc.sh kubeconfig  write .kube/config pointing at the node's public IP
#   ./scripts/poc.sh urls        print the UI URLs and where the admin passwords live
#   ./scripts/poc.sh stop|start  stop/start the instance (stopped = disk + IP cost only)
#   ./scripts/poc.sh shell       SSM shell on the node
#   ./scripts/poc.sh destroy     delete everything
set -euo pipefail
TF_DIR="infra/terraform"
export AWS_REGION="${AWS_REGION:-us-east-1}"

tfo() { terraform -chdir="$TF_DIR" output -raw "$1"; }
iid() { tfo instance_id; }

case "${1:-}" in
  up)
    terraform -chdir="$TF_DIR" init -input=false
    terraform -chdir="$TF_DIR" apply
    ;;
  secrets)
    read -rsp "Anthropic API key: " AK; echo
    aws secretsmanager put-secret-value --secret-id llm-redteam-poc/anthropic-api-key --secret-string "$AK" >/dev/null
    read -rsp "GitHub fine-grained token (Contents: read, Commit statuses: read/write, Webhooks: read/write): " GT; echo
    aws secretsmanager put-secret-value --secret-id llm-redteam-poc/github-token --secret-string "$GT" >/dev/null
    echo "Stored."
    ;;
  kubeconfig)
    id=$(iid); ip=$(tfo public_ip)
    cmd=$(aws ssm send-command --instance-ids "$id" --document-name AWS-RunShellScript \
      --parameters 'commands=["cat /etc/rancher/k3s/k3s.yaml"]' --query Command.CommandId --output text)
    sleep 4
    mkdir -p .kube
    aws ssm get-command-invocation --command-id "$cmd" --instance-id "$id" \
      --query StandardOutputContent --output text | sed "s#https://127.0.0.1:6443#https://$ip:6443#" > .kube/config
    chmod 600 .kube/config
    echo "Run: export KUBECONFIG=$PWD/.kube/config"
    ;;
  urls)
    terraform -chdir="$TF_DIR" output urls
    echo
    echo "Admin logins are in Secrets Manager secret 'llm-redteam-poc/admin' (AWS console, us-east-1)."
    ;;
  stop)  aws ec2 stop-instances --instance-ids "$(iid)" >/dev/null && echo "Stopping." ;;
  start) aws ec2 start-instances --instance-ids "$(iid)" >/dev/null && echo "Starting (give k3s 2-3 minutes)." ;;
  shell) aws ssm start-session --target "$(iid)" ;;
  destroy) terraform -chdir="$TF_DIR" destroy ;;
  *) sed -n '2,10p' "$0"; exit 1 ;;
esac
