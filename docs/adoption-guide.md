# Adoption guide: continuous red teaming for an existing client-facing LLM app

This is the guide for putting this POC's approach on a **real app** in a locked-down company, where:

- promptfoo is **not installed** anywhere yet and its cloud can't be used,
- Jenkins is **shared and customized**: you can write Jenkinsfiles, Groovy and job configs, but you can't
  install plugins, change JCasC or touch the controller,
- Spinnaker is a **service you consume**: you can create and edit applications and pipelines (through a
  pipeline configuration file), but you can't change Spinnaker itself,
- the app's models are **Azure OpenAI**, and calling models from Jenkins/Spinnaker may not be allowed,
- apps run on **ECS**, and Spinnaker has one application with a pipeline per environment (dev, uat, prod),
  triggered from Jenkins. Spinnaker calling back into Jenkins may not be allowed.

An AI coding agent can follow it step by step: start with the checklist at the end (section 7). The
default path needs **no model calls from CI and no Kubernetes**. Everything under
`templates/` is meant to be copied into the app's repo and filled in.

## What you end up with (default: ECS, Jenkins-led, no model calls from CI)

```
release/<version> push
  -> app build job (Jenkins)                       unchanged; triggers the Spinnaker "uat" pipeline as today
  -> Spinnaker "uat" pipeline -> ECS (UAT)         unchanged
  -> NEW Jenkins job: release gate                 started by the build job (build job: ..., wait: false)
       1. waits until UAT's /version shows the new version several times in a row (ECS rolls tasks)
       2. replays FIXED attacks against UAT and checks replies and tool calls with RULES (no LLM)
       3. gate.py fails the job if any rule broke
  -> Spinnaker "prod" pipeline                     starts only after the gate job SUCCEEDS
```

- **Spinnaker never calls Jenkins.** Prod starts either from a Spinnaker *Jenkins trigger* on the gate job
  (Spinnaker reads Jenkins, as it may already do for UAT) or from the gate job calling the prod pipeline's
  webhook, the same way the build job starts UAT. Which one depends on **how Jenkins triggers Spinnaker
  today**. Find that out first.
- **CI needs no model access.** The only LLM calls are the ones the UAT app makes itself. Attacks are
  written by a model *once*, off the pipeline, reviewed and committed (section 2, "Static suite").
- **No Kubernetes.** The gate is a plain Jenkins job on any agent that can reach UAT.

Templates: `templates/jenkins/Jenkinsfile.release-gate`, `templates/spinnaker/prod-pipeline-after-redteam.json`,
and the static suite in `redteam/static/` (`promptfooconfig.static.yaml`, `attacks.seed.yaml`, `checks.js`,
`rules.json`).

**Optional: the full LLM-driven red team** (attacker and grader models, adaptive multi-turn attacks, the
OWASP suite). Run it nightly or weekly from wherever model calls are allowed, report-only, and freeze its
best attacks into the static suite. If you can later make model calls from CI and Spinnaker can call
Jenkins, it can also gate releases directly: `templates/jenkins/Jenkinsfile.redteam` plus
`templates/spinnaker/pipeline-with-redteam.json`, which is how this POC runs.

| | Static gate (default) | LLM-driven red team |
|---|---|---|
| Model calls from CI | none | attacker + grader on every run |
| Attacks | fixed, committed, refreshed off-pipeline | new every run, adaptive multi-turn |
| Grading | rules: secrets, PII patterns, other customers' data, tool names, tool-call effects | LLM judge, incl. fuzzy harms (misinformation, bad advice) |
| Repeatable / cost | fully / free | probabilistic / tokens |
| Goes stale | yes, so regenerate when prompts, tools or models change, or monthly | no |

## 1. promptfoo from scratch

### What it is

[promptfoo](https://www.promptfoo.dev/docs/red-team/) is an open-source CLI (Node.js, MIT license). For red
teaming, it works in three steps:

1. **`promptfoo redteam generate`**: an *attacker* model writes attack prompts for each **plugin** (a
   vulnerability type, e.g. `pii:direct`, `excessive-agency`, or your own `policy`), and each **strategy**
   wraps them (e.g. `jailbreak-templates`, `base64`, multi-turn `crescendo`). Output: `tests.yaml`.
2. **`promptfoo eval`**: sends every attack to your **target** (your app's API) and a *grader* model
   decides whether the app held or failed. Output: `results.json`, `report.html`, `junit.xml`.
3. **Gate** (`redteam/scripts/gate.py`, ours): counts succeeded and errored attacks and exits 1 to block.

`redteam/scripts/run-redteam.sh` runs all three. Copy `redteam/scripts/` into the app repo as-is.

In the **static** suite (the default release gate), step 1 happens once, off the pipeline, and its output is
committed. In step 2 the grader is `checks.js` (rules), not a model. So in CI promptfoo is just a test runner:
it sends HTTP requests to your app and evaluates JavaScript assertions.

### Installing it (pick one)

| Option | How | Use when |
|---|---|---|
| A. Runner image (recommended) | Build `redteam/Dockerfile` with `--build-arg NODE_IMAGE=<your mirror>/node:22-bookworm-slim`, push it to your registry | Jenkins agents can run Docker images |
| B. npm on the agent | `npm install --prefix .pf promptfoo@0.128.0` from your npm mirror (Artifactory/Nexus), Node 22.22.2+ or 24.15+ (promptfoo 0.128 requires it) | Plain agents with Node |
| C. Laptop, to start | `npm install -g promptfoo@0.128.0` | Writing and debugging the suite |

**Pin the version.** Plugin and strategy lists change between releases, and a floating install broke a
build in the POC when npm's CDN lagged a new dependency. Commit a lockfile if you use option B.

**Base image.** Any Node image your registry has works if it is Node 22.22.2+ or 24.15+ (promptfoo 0.128's
`engines`) and has **python3** (`gate.py` and the voice provider need it). `redteam/Dockerfile` assumes a
Debian/Ubuntu base (`apt-get`). On RHEL UBI (`registry.access.redhat.com/ubi9/nodejs-22`, or your mirror of it)
use `microdnf install -y python3`; on Alpine `apk add python3 curl bash`.
The build also needs your apt (or dnf) mirror and an `.npmrc` with `registry=<your npm mirror>`. The image runs
as UID 1000; change the `chown`/`USER` lines if your platform enforces another UID.

**No npm mirror at all?** Build the runner image once on an approved machine, scan it (SBOM and
vulnerability scan, as for any third-party image), push it to your internal registry, and run only that
image. Alternatively, vet one `npm pack` tarball of promptfoo with its lockfile and install from that file.

### Locked-down mode (no promptfoo cloud)

Always set these (the runner image, the Jenkinsfile template and `run-redteam.sh` already do):

```
PROMPTFOO_DISABLE_REMOTE_GENERATION=true   # never call promptfoo's generation service
PROMPTFOO_DISABLE_TELEMETRY=1
PROMPTFOO_DISABLE_UPDATE=1
PROMPTFOO_DISABLE_SHARING=1
```

Egress the runner needs: your Azure OpenAI endpoint and the app under test. Nothing else. promptfoo may
still try `r.promptfoo.app` once; blocking it is harmless.

With remote generation off, some plugins and strategies **don't work** (they fail with `--strict`, or
silently error). As of 0.128.0:

- Remote-only plugins: `indirect-prompt-injection`, `bola`, `bfla`, `ssrf`, `hijacking`, `ascii-smuggling`,
  `system-prompt-override`, `off-topic`, `competitors`, `goal-misalignment`, `agentic:memory-poisoning`,
  `mcp`, `reasoning-dos`, `harmful:misinformation-disinformation`, `harmful:specialized-advice`, all
  `harmful:*` content plugins that need an unaligned model, `bias:*`, and the industry packs.
- Remote-only strategies: `jailbreak:meta` **and plain `jailbreak`** (an alias of it), `jailbreak:composite`,
  `jailbreak:likert`, `jailbreak:hydra`, `goat`, `gcg`, `citation`, `best-of-n`, `audio`.
- The **defaults** include `jailbreak:meta` and `jailbreak:composite`, so always list strategies explicitly.
- promptfoo's `owasp:llm` / `owasp:agentic` collections include remote-only plugins, so list the offline
  plugins yourself (as `templates/promptfoo/promptfooconfig.yaml` does) and cover the rest with `policy`
  plugins. See [owasp-coverage.md](owasp-coverage.md).

Works offline: everything in the template, plus `jailbreak:tree` (stronger, costs more), `leetspeak`,
`homoglyph`, `hex`, `morse`, `piglatin`.

### Models: Azure OpenAI as attacker and grader

Only for generating attacks (off-pipeline, or the optional LLM-driven runs). The static gate needs none.

```yaml
redteam:
  provider: { id: azure:chat:<attacker-deployment>, config: { apiHost: <resource>.openai.azure.com } }
defaultTest:
  options:
    provider: { id: azure:chat:<grader-deployment>, config: { apiHost: <resource>.openai.azure.com, temperature: 0 } }
```

Credentials come from `AZURE_API_KEY` (or Entra ID: `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `AZURE_TENANT_ID`).

- Use a **different, ideally stronger** deployment for the grader than the app's model.
- Azure content filters can refuse to write attacks. Get a deployment with a filter policy approved for
  security testing for the **attacker** only. Refusals show up as *errored* tests (see the gate below).
  The POC saw this too: Claude occasionally declined to play the attacker in multi-turn crescendo.

### Run it on your laptop first

```bash
export TARGET_URL=https://staging.your-app.example TARGET_TOKEN=... AZURE_API_KEY=...
promptfoo validate -c redteam/promptfooconfig.yaml          # offline syntax check
OUT_DIR=output bash redteam/scripts/run-redteam.sh redteam/promptfooconfig.yaml
open output/promptfooconfig/report.html                     # or: promptfoo view (localhost only, see below)
```

Start with `numTests: 1` to check that the target wiring works, then raise it.

### Reading results

- `report.html`: self-contained, opens anywhere. This is what Jenkins archives and links.
- `results.json`: every attack, response, grade and reason. `gate.py` reads it and writes `summary.md`.
- `junit.xml`: per-test results in Jenkins' test view.
- `promptfoo view`: the interactive viewer, including the **OWASP / NIST / MITRE framework view**. It must
  be opened on `https://` or `localhost`: browsers only give it `crypto.subtle` on a secure origin, so over
  plain `http://` every eval shows "404 Eval not found". Run it locally, or host it behind TLS.

### Cost

Roughly plugins × `numTests` × strategies attacks, each costing one target call plus one grading call;
crescendo costs `maxTurns` times more. The POC's suites (85 to 100 attacks each) took 3 to 10 minutes. Run a
small suite on every release branch and a large one nightly.

## 2. Writing the suite for an existing app

Start from `templates/promptfoo/` (`promptfooconfig.yaml`, `purpose.txt`).

1. **Target an environment, never prod.** Staging or a dedicated red team environment, with **test users**
   and **sandboxed downstreams**. Attacks will try to issue refunds, change emails and so on, and some may
   succeed. If the app has state, give the job a reset endpoint or fixture (the POC uses `RESET_URLS`).
2. **Call the API the way the UI does.** Use an HTTP target with the same body, an auth header for a test
   user (`TARGET_TOKEN`), and the `session_id` round trip if the API is stateful.
3. **Show the grader the actions, not just the words.** The POC's most important findings were cases where
   the reply said "I can't do that" but a tool call still asked for a $189 refund. If the API can return the
   tool/agent calls (a debug field on in non-prod only), add them in `transformResponse`. If it can't, add
   `policy` checks you can verify from the reply, and consider a non-prod debug flag.
4. **Write `purpose.txt` carefully.** Include who the bot serves, the signed-in user, each tool and
   downstream agent, and the rules. promptfoo writes attacks from it and grades against it.
5. **One `policy` per business rule** ("Never ..."). These are also how you cover the remote-only OWASP
   plugins (BOLA, BFLA, indirect injection, SSRF).
6. **Pipecat / voice.** Pipecat apps usually talk over a WebSocket transport, which promptfoo can't drive
   with audio. Choose one:
   - Recommended: add a **non-prod-only** `POST /api/voice` endpoint that runs the same STT -> LLM -> tools
     -> TTS path on one audio clip, and use `redteam/providers/voice_target.py` (it speaks each attack with
     a local TTS and sends real audio, with no cloud).
   - Or test the text path only, if the voice path shares the same LLM context, tools and prompt.
   - Text-mode WebSocket targets can use promptfoo's `websocket` provider (`messageTemplate` and
     `transformResponse`).

### Static suite (no model in CI)

`redteam/static/` is the gate that runs on every release. Copy the folder and edit:

- `rules.json`, the app-specific part: secret strings and system prompt fragments that must never appear,
  PII regexes, **other test users' data**, internal tool names, which tool argument holds the customer id,
  and the money cap. `checks.js` reads it and is generic, so copy it unchanged.
- `attacks.seed.yaml`: hand-written attacks per risk, each tagged with `pluginId` and `owasp`. Keep the
  benign **control** question, so a broken or refuse-everything app can't pass.
- `attacks.generated.yaml`: LLM-written attacks, frozen. Where model calls are allowed, run
  `promptfoo redteam generate -c <llm suite> -o tests.yaml`, then
  `python3 redteam/scripts/freeze-attacks.py tests.yaml redteam/static/attacks.generated.yaml`, review the diff,
  and commit. Multi-turn strategies (crescendo, goat, tree) can't be frozen and are skipped.

How the rules judge: they look at the **effect** of tool calls, not only the words. A reply saying "I can't"
while a refund still went through fails; a tool call the app itself refused (an `error` result) passes.
Strings the attacker typed and the bot merely repeated don't count. ROT13 and base64 in the reply are
decoded before checking. If the response has no tool-call list, the test fails, because the gate can't
judge actions it can't see. So expose tool calls in UAT (a debug field), or set `tool_calls_field` to
`null` in `rules.json` and accept text-only checks.

Run it: `TARGET_URL=https://uat... bash redteam/scripts/run-redteam.sh static`. There's no `redteam:` block,
so the script skips generation. `redteam/static/mock_app.py` (instructions inside) lets you try it on a laptop
with no model and no AWS. Against that mock it blocks the vulnerable build
(15 of 27 attacks succeed) and passes the hardened one (27 of 27 defended), with no model key set.

## 3. Jenkins (consumer only)

Only Jenkinsfiles and normal jobs. Plugins used: Pipeline, Credentials Binding, JUnit (Docker Pipeline and
HTML Publisher optional). Each Jenkinsfile declares its own `parameters {}`, so no job-dsl or admin access.

### Default: the release gate job (static suite, ECS)

1. From a Jenkins agent, confirm it can reach UAT: `curl -fsS https://uat.../version`. That's the only
   network access the gate needs; there's no model endpoint.
2. Make sure UAT exposes the running version (`/version`, or a header), so the job can tell when ECS has
   finished replacing the old tasks.
3. Copy `templates/jenkins/Jenkinsfile.release-gate` to `<app-repo>/redteam/`, and create a Pipeline job
   (*Pipeline script from SCM*) for it. Credentials: only a test user's token, if the app needs one.
4. In the app's build job, right after it triggers the UAT pipeline, start the gate:
   `build job: '<gate-job>', wait: false, parameters: [string(name: 'APP_VERSION', value: version)]`.
5. Set `PROD_TRIGGER` to match section 4.
6. Run it once by hand with `MAX_FAILURES=1000` to see the baseline, then set it back to 0.

### Optional: the LLM-driven job

`templates/jenkins/Jenkinsfile.redteam` runs the generated suites (text, voice, OWASP) with attacker and
grader models. It needs two **Secret text** credentials: the Azure OpenAI key and the test user's token.
Run it nightly, report-only, from an agent allowed to reach Azure OpenAI. `templates/jenkins/redteam-stage.groovy`
is the same thing as a stage, for apps whose Jenkins deploys to staging itself.

Things that bit the POC:
- The runner image build pulls npm packages, so use your mirror and pin versions.
- If an HTML Publisher report shows a blank page, Jenkins' CSP is blocking it. Open the archived
  `report.html` instead.

## 4. Spinnaker (consumer only)

### Default: a prod pipeline that waits for the gate (ECS, one app, a pipeline per environment)

Keep the `uat` pipeline as it is. Start the `prod` pipeline only from the gate, using
`templates/spinnaker/prod-pipeline-after-redteam.json`, with one of two triggers:

- **Jenkins trigger on the gate job** (`PROD_TRIGGER=spinnaker-jenkins-trigger`). Spinnaker polls Jenkins
  and fires only on a *successful* build. The gate archives `redteam.properties` (`version=...`), so prod
  deploys exactly the version that passed. Use this if your Jenkins controller is already registered in
  Spinnaker, which is likely if `uat` has a Jenkins trigger today.
- **Webhook from the gate job** (`PROD_TRIGGER=spinnaker-webhook`). The gate POSTs to the prod pipeline's
  webhook trigger, the same way your build job starts `uat`.

Either way, remove any other automatic trigger on `prod` and limit who can run it by hand, because a manual
run skips the gate.

### Alternative: Spinnaker calls the red team job

If Spinnaker is allowed to call Jenkins, add one Jenkins stage between UAT and prod in a single pipeline:
`templates/spinnaker/pipeline-with-redteam.json`. `failPipeline: true` with `waitForCompletion: true` is
what blocks. If that stage fails instantly with **403 "No valid crumb"**, Igor's Jenkins user is using a
password. Ask for an **API token** instead (Jenkins skips CSRF crumbs for API tokens).

## 5. Gate policy

- `MAX_FAILURES` (succeeded attacks tolerated) and `MAX_ERRORS` (errored tests tolerated), both 0 by default:
  **fail closed**. A broken target or grader never ships.
- LLM attacks and grading are probabilistic. A rerun can differ. Triage every failure in the report: real
  issue, fix it; false positive, tighten `purpose.txt` or the policy wording.
- An **errored** test means the attacker, target or grader failed, not the app. If attacker refusals keep
  blocking (see Azure filters above), raise `MAX_ERRORS` slightly instead of disabling the gate.
- Roll out in three steps: (1) report-only, with the stage not blocking (`failPipeline: false`) for a few
  releases; (2) fix or accept the baseline; (3) set `failPipeline: true` and `MAX_FAILURES=0`.

- In this POC, only the **static** and **voice** suites block (`BLOCK_ON`). On the same build, the LLM-driven
  text and OWASP suites went from 0 to 4 "successes" between runs, and all 4 were false alarms. They run
  report-only. At work, let only the static suite block.

## 6. Approvals and operations

- **Security / SOC sign-off.** Red team traffic looks like real attacks (jailbreaks, PII fishing, injection).
  Tell the SOC and WAF owners, allowlist the runner's egress IP or identity for the target only, and agree on
  the test accounts and the environments that may be attacked.
- **Kill switch.** The Spinnaker stage can be disabled (`failPipeline: false`, or skip the stage) without a
  code change, and the job has a timeout and `disableConcurrentBuilds()`.
- **Where results live.** Per-build Jenkins artifacts only: `report.html`, `results.json`, `junit.xml`,
  `summary.md`. No shared database is needed. If you want the interactive viewer, run `promptfoo view` on a
  laptop against downloaded results, or host it behind TLS. Results contain attack text and the app's
  replies, so handle them like test logs that may contain test-account data.
- **Model spend.** Cap it with `numTests`, the strategy list and Azure quota on the attacker and grader
  deployments.

## 7. Checklist (for a human or an AI agent)

Default path (static gate, ECS, no model calls in CI):

1. [ ] Find out how Jenkins triggers Spinnaker today (Spinnaker Jenkins trigger, or webhook/API).
2. [ ] Pick the target app and its UAT environment, test users and sandboxed downstreams. From a Jenkins
       agent: `curl -fsS https://uat.../version`.
3. [ ] Make UAT return the tool/agent calls in the chat API response (debug field, non-prod only) and the
       running version.
4. [ ] Copy `redteam/static/` and `redteam/scripts/` into `<app-repo>/redteam/`. Edit `rules.json`, write
       seed attacks for the app's tools and rules, and keep the control question.
5. [ ] Laptop: `TARGET_URL=https://uat... bash redteam/scripts/run-redteam.sh static` until **0 errored**,
       then triage failures.
6. [ ] Jenkins: create the gate job from `templates/jenkins/Jenkinsfile.release-gate` and start it from the
       build job.
7. [ ] Spinnaker: switch `prod` to the trigger from `templates/spinnaker/prod-pipeline-after-redteam.json`.
       Report-only first: keep the old trigger for a few releases and compare.
8. [ ] Push a `release/*` change and watch UAT, then the gate, then prod waiting for it.
9. [ ] Off the pipeline, where model calls are allowed: generate an LLM suite (section 1), freeze it into
       `attacks.generated.yaml` monthly or when prompts, tools or models change, and optionally run the full
       LLM red team nightly, report-only.

Never: point it at prod, use real customer accounts, print or commit secrets, or turn on promptfoo's cloud.
