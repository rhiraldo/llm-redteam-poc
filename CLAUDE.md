# Notes for AI coding agents

This repo is a working POC of **continuous red teaming for LLM apps** with promptfoo, gated in CI/CD:
a `release/*` push builds the app (Jenkins), deploys it to staging (Spinnaker), runs promptfoo attacks
against it (Jenkins job called by Spinnaker), and blocks prod if any attack succeeded.

## If you were asked to add red teaming to another (real) app

Follow **[docs/adoption-guide.md](docs/adoption-guide.md)**, section 7 (checklist), and copy from
`templates/`:

- `redteam/static/`: **the default release gate**: fixed attacks (`attacks.seed.yaml`, `attacks.generated.yaml`)
  graded by rules (`checks.js` generic, `rules.json` app-specific). No model calls from CI.
- `templates/jenkins/Jenkinsfile.release-gate`: Jenkins-led gate for ECS: wait for UAT version, run the static
  suite, then let prod start (`templates/spinnaker/prod-pipeline-after-redteam.json`). Spinnaker never calls Jenkins.
- `redteam/scripts/freeze-attacks.py`: freeze LLM-generated attacks into the static suite (run off-pipeline)
- `templates/promptfoo/`: LLM-driven suite template (OWASP LLM + Agentic offline subset, Azure OpenAI models) and `purpose.txt`
- `templates/jenkins/Jenkinsfile.redteam`: optional LLM-driven red team job (nightly, report-only)
- `templates/jenkins/redteam-stage.groovy`: same, as a stage inside an existing Jenkinsfile
- `templates/spinnaker/pipeline-with-redteam.json`: alternative where Spinnaker calls the Jenkins job
- `redteam/scripts/run-redteam.sh` and `gate.py`: copy unchanged; they run generate, then eval, then the gate

Constraints that apply in the target environment:

- **promptfoo's cloud is off.** Keep `PROMPTFOO_DISABLE_REMOTE_GENERATION=true` and only use the plugins
  and strategies listed as offline in the guide. Plain `jailbreak` is cloud-only in 0.128 (it means
  `jailbreak:meta`); use `jailbreak-templates`. Always list strategies explicitly.
- **Target platform: ECS, not Kubernetes.** Spinnaker has one app with a pipeline per environment (dev, uat,
  prod), triggered from Jenkins. Don't assume Spinnaker may call Jenkins, or that CI may call models.
- **Jenkins and Spinnaker are consumed, not administered.** Only Jenkinsfiles, Groovy in the repo, job
  configs and Spinnaker pipeline files. No plugins, JCasC, controller flags or Spinnaker config changes.
- **Never target prod or real customer accounts.** Use staging, test users and sandboxed downstreams.
- Never print, log or commit secrets. Credentials come from Jenkins credentials (`withCredentials`).
- Pin promptfoo (`0.128.0` here) and validate configs with `promptfoo validate -c <file>` before running.

## Repo map (the POC itself)

- `app/`: demo Pipecat support bot (text + voice), billing agent, account API, React UI. `hardened`
  Helm value switches between deliberately vulnerable and hardened behavior.
- `redteam/`: suites (`static/` no-model gate, `promptfooconfig.yaml` text, `.voice.yaml` voice, `.owasp.yaml` OWASP), the voice
  provider, the runner Dockerfile, the red team Jenkinsfile, and the gate.
- `Jenkinsfile`: app build (tests, images, chart, hand-off to Spinnaker).
- `platform/`: POC-only Jenkins/Spinnaker/registry on k3s. `infra/terraform/`: POC-only AWS.
- `docs/corporate-notes.md`: lessons from the POC; `docs/owasp-coverage.md`: OWASP mapping.
