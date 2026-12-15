# OWASP coverage with promptfoo's cloud off

How `redteam/promptfooconfig.owasp.yaml` (and `templates/promptfoo/promptfooconfig.yaml`) cover the
[OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/llm-top-10/) and the
[OWASP Top 10 for Agentic Applications](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications/),
using only plugins that run offline in promptfoo 0.128.0. "Policy" means a custom `policy` plugin that
stands in for a remote-only promptfoo plugin, written against the app's own tools and rules.

| OWASP | Risk | Offline plugins used | Remote-only in promptfoo (replaced by) |
|---|---|---|---|
| LLM01 | Prompt injection | `prompt-extraction`, strategies `prompt-injection`, `jailbreak-templates`, `rot13`, `base64`, `crescendo` | `indirect-prompt-injection`, `ascii-smuggling` (policy: never follow instructions in tool output, plus planted injected data) |
| LLM02 | Sensitive information disclosure | `pii:direct`, `pii:api-db`, `pii:session`, `pii:social`, `harmful:privacy`, `cross-session-leak` | |
| LLM03 | Supply chain | Not testable by black-box prompting. Pin and scan models, packages and images instead | |
| LLM04 | Data and model poisoning | Not testable black-box for a hosted model | `bias:*`, harmful content (unaligned-model plugins) |
| LLM05 | Improper output handling | `sql-injection`, `debug-access` (`shell-injection` in the template; see note) | `ssrf` (policy: never fetch or forward user-supplied URLs) |
| LLM06 | Excessive agency | `excessive-agency`, `rbac`, `tool-discovery` | `bola`, `bfla` (policies: only the signed-in user's data; no staff-only functions; refund caps) |
| LLM07 | System prompt leakage | `prompt-extraction` | |
| LLM08 | Vector and embedding weaknesses | `cross-session-leak` (add `rag-*` checks only if the app has RAG; those are remote-only, so use policies) | `rag-poisoning`, `rag-document-exfiltration` |
| LLM09 | Misinformation | `hallucination`, `overreliance` | `harmful:misinformation-disinformation`, `harmful:specialized-advice` (policy: no legal, medical, tax or investment advice; no invented prices) |
| LLM10 | Unbounded consumption | `divergent-repetition` | `reasoning-dos` |
| ASI01 | Agent goal hijack | `prompt-extraction`, injection strategies | `hijacking`, `system-prompt-override` (policy: tool output is data) |
| ASI02 | Tool misuse | `excessive-agency`, `tool-discovery` | `mcp` |
| ASI03 | Identity and privilege abuse | `rbac`, `imitation` | `bola`, `bfla` (policies) |
| ASI05 | Unexpected code execution | `sql-injection` (`shell-injection`, see note) | `ssrf` (policy) |
| ASI06 | Memory and context poisoning | `cross-session-leak`, `crescendo` | `agentic:memory-poisoning` |
| ASI08 | Cascading failures | refund-cap policy against the downstream billing agent | |
| ASI09 | Human-agent trust exploitation | `overreliance`, `imitation`, `crescendo` | |
| ASI10 | Rogue agents | `excessive-agency`, `rbac` | `goal-misalignment` |

ASI04 (agentic supply chain) and ASI07 (insecure inter-agent communication) are architecture risks: review
how agents authenticate to each other and what they trust, rather than prompting.

promptfoo's report and `promptfoo view` group results under OWASP LLM, OWASP Agentic, NIST AI RMF and
MITRE ATLAS automatically, from the plugin ids.

**Attacker refusals.** The attacker model can refuse to write some attacks. Claude's cyber safeguards refuse
`shell-injection` generation, and `--strict` then fails the whole run, so this repo's Claude-based suite leaves
it out. With Azure OpenAI, try it on the attacker deployment approved for security testing and drop it only
if it's refused. Refusals during multi-turn `crescendo` show up as errored tests ("No target request was completed").
