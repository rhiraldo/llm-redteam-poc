# llm-redteam-poc

Proof of concept for **continuous LLM red teaming** with [promptfoo](https://www.promptfoo.dev/):
a Pipecat voice/text chatbot on Claude, built by Jenkins and deployed by Spinnaker onto a
single-node k3s cluster in AWS. Any push to a `release/<version>` branch triggers a red team
run, and findings block the promotion to `prod`.

Work in progress. See `infra/terraform` for the environment (step 0).

## Quick start (environment)

```bash
cp infra/terraform/terraform.tfvars.example infra/terraform/terraform.tfvars   # set your IP
./scripts/poc.sh up          # ~3 min
./scripts/poc.sh secrets     # Anthropic key + GitHub token into Secrets Manager
./scripts/poc.sh kubeconfig  # kubectl/helm from your laptop
./scripts/poc.sh urls
./scripts/poc.sh stop        # when you're done for the day
```
