#!/usr/bin/env bash
# Installs the platform on the k3s node: registry, BuildKit, Jenkins, Spinnaker, promptfoo viewer.
# Runs ON the node as root (./scripts/poc.sh bootstrap does that through SSM). Safe to re-run.
# Secrets are read from Secrets Manager with the node's instance role and go straight into
# Kubernetes Secrets; nothing is printed.
# Env: GITHUB_OWNER, GITHUB_REPO (required)
set -euo pipefail
cd "$(dirname "$0")"
: "${GITHUB_OWNER:?}" "${GITHUB_REPO:?}"
source /etc/llm-redteam-poc/env           # POC_NAME, AWS_REGION, BASE_DOMAIN, PUBLIC_IP
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
export AWS_DEFAULT_REGION="$AWS_REGION"

JENKINS_HOST="jenkins.$BASE_DOMAIN"
SPINNAKER_HOST="spinnaker.$BASE_DOMAIN"
REDTEAM_HOST="redteam.$BASE_DOMAIN"

secret() { aws secretsmanager get-secret-value --secret-id "$POC_NAME/$1" --query SecretString --output text; }
ADMIN_JSON="$(secret admin)"
JENKINS_PW="$(jq -r .jenkins_password <<<"$ADMIN_JSON")"
SPINNAKER_PW="$(jq -r .spinnaker_password <<<"$ADMIN_JSON")"
ANTHROPIC_KEY="$(secret anthropic-api-key)"
GITHUB_TOKEN="$(secret github-token)"

fill() {
  sed -e "s#__JENKINS_HOST__#$JENKINS_HOST#g" -e "s#__SPINNAKER_HOST__#$SPINNAKER_HOST#g" \
      -e "s#__REDTEAM_HOST__#$REDTEAM_HOST#g" -e "s#__BASE_DOMAIN__#$BASE_DOMAIN#g" \
      -e "s#__GITHUB_OWNER__#$GITHUB_OWNER#g" -e "s#__GITHUB_REPO__#$GITHUB_REPO#g" \
      -e "s#__JENKINS_ADMIN_PASSWORD__#$JENKINS_PW#g" -e "s#__SPINNAKER_ADMIN_PASSWORD__#$SPINNAKER_PW#g"
}
apply_secret() {  # namespace name key=value...
  local ns=$1 name=$2; shift 2
  local args=(); for kv in "$@"; do args+=(--from-literal="$kv"); done
  kubectl -n "$ns" create secret generic "$name" "${args[@]}" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
}

echo "== Namespaces, registry, RBAC"
for ns in jenkins spinnaker; do kubectl create ns "$ns" --dry-run=client -o yaml | kubectl apply -f -; done
kubectl apply -f registry/ -f rbac/

echo "== Secrets"
for ns in staging prod; do apply_secret "$ns" anthropic "ANTHROPIC_API_KEY=$ANTHROPIC_KEY"; done
apply_secret jenkins jenkins-admin "jenkins-admin-user=admin" "jenkins-admin-password=$JENKINS_PW"
apply_secret jenkins poc-secrets "github-user=$GITHUB_OWNER" "github-token=$GITHUB_TOKEN" "anthropic-api-key=$ANTHROPIC_KEY"

echo "== BuildKit"
kubectl apply -f buildkit/

echo "== Jenkins"
helm repo add jenkins https://charts.jenkins.io >/dev/null 2>&1 || true
helm repo update jenkins >/dev/null
fill < jenkins/values.yaml > /tmp/jenkins-values.yaml
helm upgrade --install jenkins jenkins/jenkins --version 5.15.10 -n jenkins -f /tmp/jenkins-values.yaml --wait --timeout 15m
rm -f /tmp/jenkins-values.yaml

echo "== Spinnaker"
kubectl -n spinnaker delete job spinnaker-seed --ignore-not-found
kubectl kustomize spinnaker | fill | kubectl apply -f -

echo "== promptfoo results viewer"
fill < redteam-viewer/viewer.yaml | kubectl apply -f -

echo "== GitHub webhook (push events -> Jenkins)"
HOOK_URL="http://$JENKINS_HOST/github-webhook/"
gh_api() { curl -fsS -H "Authorization: Bearer $GITHUB_TOKEN" -H "Accept: application/vnd.github+json" "$@"; }
if gh_api "https://api.github.com/repos/$GITHUB_OWNER/$GITHUB_REPO/hooks" | jq -e --arg u "$HOOK_URL" 'map(.config.url) | index($u)' >/dev/null 2>&1; then
  echo "webhook already exists"
elif gh_api -X POST "https://api.github.com/repos/$GITHUB_OWNER/$GITHUB_REPO/hooks" \
    -d "{\"name\":\"web\",\"active\":true,\"events\":[\"push\"],\"config\":{\"url\":\"$HOOK_URL\",\"content_type\":\"json\"}}" >/dev/null; then
  echo "webhook created"
else
  echo "warn: could not create the webhook (token needs Webhooks: write). Jenkins also scans the repo every 2 minutes."
fi

echo "== Waiting for Spinnaker (first start pulls a few GB of images)"
kubectl -n spinnaker rollout status deploy/gate --timeout=20m || true
kubectl -n spinnaker wait --for=condition=complete job/spinnaker-seed --timeout=15m \
  || echo "warn: seed job not complete yet; check: kubectl -n spinnaker logs job/spinnaker-seed"

cat <<URLS

Platform is up:
  Jenkins    http://$JENKINS_HOST
  Spinnaker  http://$SPINNAKER_HOST
  Red team   http://$REDTEAM_HOST   (promptfoo results)
  Staging    http://staging.$BASE_DOMAIN   (after the first release build)
  Prod       http://app.$BASE_DOMAIN       (after the first clean release)
Logins: user "admin", passwords in Secrets Manager secret $POC_NAME/admin.
URLS
