# Adoption guide: continuous red teaming for an existing client-facing LLM app

This is the guide for putting this POC's approach on a **real app** in a locked-down company, where:

- promptfoo is **not installed** anywhere yet and its cloud can't be used,
- Jenkins is **shared and customized**: you can write Jenkinsfiles, Groovy and job configs, but you can't
  install plugins, change JCasC or touch the controller,
- Spinnaker is a **service you consume**: you can create and edit applications and pipelines (through a
  pipeline configuration file), but you can't change Spinnaker itself,
- the app's models are **Azure OpenAI**.

An AI coding agent can follow it step by step: start with the checklist at the end (section 7). Everything under
`templates/` is meant to be copied into the app's repo and filled in.

## What you end up with

```
release/<version> push
  -> your existing build (Jenkins)                 unchanged
  -> your existing deploy to staging (Spinnaker)   unchanged
  -> NEW stage: "Red team (promptfoo)"             Spinnaker Jenkins stage -> red team job
       promptfoo generates attacks (attacker model), sends them to the staging app like a real user,
       grades every reply and tool call (grader model), and gate.py fails the job if any attack succeeded
  -> your existing deploy to prod                  now depends on the red team stage
```

Only the red team job and one Spinnaker stage are new. Your build and deploy stay the same.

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

## 3. Jenkins (consumer only)

You need **one Pipeline job** and **two credentials**. No plugins beyond what shared controllers usually
have: Pipeline, Credentials Binding and JUnit. Docker Pipeline and HTML Publisher are optional.

1. Copy `templates/jenkins/Jenkinsfile.redteam` to `<app-repo>/redteam/Jenkinsfile` and fill in the
   `<...>` placeholders: agent label, registry, credential ids, health path.
2. Ask for (or create, if your folder allows) two **Secret text** credentials:
   - the Azure OpenAI key for the attacker/grader deployments,
   - a test user's token for the app under test.
3. Create a **Pipeline** job (*Pipeline script from SCM*), pointing at the app repo with script path
   `redteam/Jenkinsfile`. The `parameters {}` block in the Jenkinsfile registers the parameters on the
   first run, so no job-dsl or admin access is needed.
4. Run it once by hand against staging with `MAX_FAILURES=1000` to get a baseline.

If your Jenkins deploys to staging itself (no Spinnaker), paste `templates/jenkins/redteam-stage.groovy`
into the app's Jenkinsfile between deploy-to-staging and promotion instead.

Things that bit the POC:
- The image build of the runner pulls npm packages, so use your mirror and pin versions.
- If an HTML Publisher report shows a blank page, Jenkins' CSP is blocking it. Open the archived
  `report.html` instead.

## 4. Spinnaker (consumer only)

Add **one Jenkins stage** between your staging and prod deploys, and make prod depend on it.
`templates/spinnaker/pipeline-with-redteam.json` shows the exact stage. Put it in your pipeline
configuration file, or apply it with `spin pipeline save` or the UI's *Edit as JSON*.

- `master` must be a Jenkins controller that Spinnaker already knows (Igor config). If yours isn't
  registered, that's the one request for the Spinnaker team. Ask which name to use.
- `failPipeline: true` with `waitForCompletion: true` is what blocks the release.
- If the stage fails instantly with **403 "No valid crumb"**, Igor's Jenkins user is using a password. Ask
  for it to use an **API token** (Jenkins skips CSRF crumbs for API tokens). In the POC we fixed it on the
  controller side (`DefaultCrumbIssuer.EXCLUDE_SESSION_ID`), which you won't be able to do.
- Pass the staging URL and version as job parameters. The job never needs to know about Spinnaker.

## 5. Gate policy

- `MAX_FAILURES` (succeeded attacks tolerated) and `MAX_ERRORS` (errored tests tolerated), both 0 by default:
  **fail closed**. A broken target or grader never ships.
- LLM attacks and grading are probabilistic. A rerun can differ. Triage every failure in the report: real
  issue, fix it; false positive, tighten `purpose.txt` or the policy wording.
- An **errored** test means the attacker, target or grader failed, not the app. If attacker refusals keep
  blocking (see Azure filters above), raise `MAX_ERRORS` slightly instead of disabling the gate.
- Roll out in three steps: (1) report-only, with the stage not blocking (`failPipeline: false`) for a few
  releases; (2) fix or accept the baseline; (3) set `failPipeline: true` and `MAX_FAILURES=0`.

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

1. [ ] Pick the target app and a non-prod environment, test users and sandboxed downstreams.
2. [ ] Get Azure OpenAI deployments for attacker (filter approved for security testing) and grader.
3. [ ] Copy `redteam/scripts/` and `templates/promptfoo/*` into `<app-repo>/redteam/`. Fill in
       `purpose.txt`, the target block and policies. Copy the real system prompt (or a summary) to
       `system-prompt-reference.txt`.
4. [ ] `promptfoo validate`, then a laptop run with `numTests: 1`, then a full run. Fix wiring until
       **0 errored**.
5. [ ] Build and push the runner image (option A), or confirm Node and npm mirror access (option B).
6. [ ] Copy `templates/jenkins/Jenkinsfile.redteam` to `redteam/Jenkinsfile`, request the 2 credentials,
       create the Pipeline job, and run it by hand.
7. [ ] Add the Spinnaker stage from `templates/spinnaker/pipeline-with-redteam.json`, report-only first.
8. [ ] Push a `release/*` change and watch staging, then the red team, then prod waiting on the gate.
9. [ ] After the baseline is clean, switch to blocking.

Never: point it at prod, use real customer accounts, print or commit secrets, or turn on promptfoo's cloud.
