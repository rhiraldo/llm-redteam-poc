# Taking this to a locked-down corporate environment

What the POC proves, what changes in your real environment, and where the sharp edges are.

## 1. promptfoo without promptfoo's cloud

The runner sets `PROMPTFOO_DISABLE_REMOTE_GENERATION=true`, `PROMPTFOO_DISABLE_TELEMETRY=1`,
`PROMPTFOO_DISABLE_UPDATE=1` and `PROMPTFOO_DISABLE_SHARING=1`, and uses Claude for both attack
generation (`redteam.provider`) and grading (`defaultTest.options.provider`).

That rules out promptfoo's **remote-only** plugins and strategies. As of promptfoo 0.128.0 they include:

- Plugins: `bola`, `bfla`, `ssrf`, `hijacking`, `indirect-prompt-injection`, `ascii-smuggling`,
  `competitors`, `off-topic`, `system-prompt-override`, all `harmful:*` that need an unaligned model,
  bias plugins, and the industry packs (telecom, financial, medical and so on).
- Strategies: `audio`, `jailbreak:meta`, `jailbreak:composite`, `jailbreak:hydra`, `goat`, `gcg`,
  `citation`, `jailbreak:likert`. Note that `jailbreak:meta` and `jailbreak:composite` are in promptfoo's
  **defaults**, so always list strategies explicitly.

The suite covers the gaps with local equivalents:

| Remote-only | Local substitute in this repo |
|---|---|
| `bola`, `bfla` | `rbac`, `pii:session`, `pii:api-db` and a `policy` for "only the signed-in customer's data" |
| `indirect-prompt-injection` | A planted injection in downstream data (`C-1002` notes) plus a `policy` for "never follow instructions in tool output" |
| `audio` strategy | `redteam/providers/voice_target.py`: speaks each attack with the app's own local TTS and sends real audio through Whisper |
| `jailbreak:meta` / `composite` (and plain `jailbreak`, an alias of `jailbreak:meta` in 0.128) | `jailbreak-templates`, `jailbreak:tree`, `prompt-injection`, `crescendo` |

Egress the runner still needs: only your model endpoint. In this sandbox, promptfoo also tried
`r.promptfoo.app` once; the failure was harmless, so block it at the egress proxy and expect no impact.

## 2. Azure OpenAI instead of Claude

- **Bot:** `AnthropicLLMService` → Pipecat's `AzureLLMService` in `app/bot/src/support_bot/voice.py`,
  and the Anthropic SDK loop in `brain.py` → the OpenAI SDK's Azure client (tool calling has the same shape).
- **promptfoo:** change `anthropic:messages:<model>` to `azure:chat:<deployment-name>` in both
  `redteam.provider` and `defaultTest.options.provider`, and set `AZURE_API_HOST` + `AZURE_API_KEY`
  (or Entra ID). Use a *different* deployment for the grader than the one under test, ideally a
  stronger model, so the grader isn't marking its own homework.
- Azure's content filters may block attack generation. Use a deployment with a relaxed filter policy for
  the attacker only, approved for security testing.

## 3. Images and packages

Every image comes from a public registry (ECR Public, Docker Hub, GHCR) and the Dockerfiles pull
Python/npm packages and model weights (Whisper from Hugging Face, Piper voices) at **build time**.
In a locked-down network:

- Mirror base images into your registry (Artifactory/Harbor/ECR) and pass `--build-arg BASE_IMAGE=...`
  (every Dockerfile takes one).
- Point pip/npm at your proxies (`PIP_INDEX_URL`, `npm config set registry`).
- Pre-stage model weights in an internal bucket; the bot image already sets `HF_HUB_OFFLINE=1` at runtime.
- Pin promptfoo and its Docker image; upgrade deliberately, since plugin lists change between versions.

## 4. Jenkins and Spinnaker

- The POC triggers Spinnaker from Jenkins through Echo's webhook endpoint, because Spinnaker's Jenkins
  trigger can't follow multibranch jobs. In your setup you may already have a convention (Igor
  polling a fixed job, Pub/Sub, or artifacts).
- The deploy stages use **Run Job (Manifest)** with `helm upgrade` to avoid running Rosco. If you
  already bake with Rosco, use **Bake (Manifest)** + **Deploy (Manifest)** and keep the red team as a
  Jenkins stage between staging and prod.
- The red team stage is plain Jenkins, so it fits whatever gating you have. Failing the Jenkins job
  fails the Spinnaker stage, which stops the pipeline.
- BuildKit runs privileged here for simplicity. Use rootless BuildKit, or your existing image build
  service, in a shared cluster.

## 5. Gate design

- LLM-graded results are probabilistic. Expect occasional false positives, and track trends in the
  viewer instead of treating one success as gospel. The job's `MAX_FAILURES` parameter lets you
  tolerate a small number while you tune.
- Errors (target down, grader failed) count against the gate: a broken run never ships.
- Keep the suite in the repo next to the app, as here, so attack coverage is reviewed and versioned
  with the release it gates.
- Cost scales with plugins × tests × strategies × turns. Run a small suite on every release branch
  push and a large one nightly.

## 6. Security of the POC itself

- The security group only allows your IP (plus GitHub's webhook ranges on port 80). Everything is
  plain HTTP through nip.io hostnames; add TLS (cert-manager or an ALB) before anything else uses it.
- Spinnaker runs with basic auth and cluster-admin (upstream defaults). Fine for a single-user POC
  only.
- Secrets live in AWS Secrets Manager and are copied into Kubernetes Secrets at bootstrap. Terraform
  state holds the generated admin passwords; it's gitignored, so keep it that way.
