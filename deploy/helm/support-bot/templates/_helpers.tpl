{{- define "sb.labels" -}}
app.kubernetes.io/part-of: support-bot
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- define "sb.env" -}}
{{- $root := .root -}}
{{- if eq .name "support-bot" }}
- name: ANTHROPIC_API_KEY
  valueFrom: { secretKeyRef: { name: {{ $root.Values.anthropicSecret }}, key: ANTHROPIC_API_KEY } }
- { name: BOT_MODEL, value: {{ $root.Values.models.bot | quote }} }
- { name: BOT_EFFORT, value: {{ $root.Values.models.botEffort | quote }} }
- { name: HARDENED, value: {{ $root.Values.hardened | quote }} }
- { name: ACCOUNT_API_URL, value: "http://account-api:8080" }
- { name: BILLING_AGENT_URL, value: "http://billing-agent:8080" }
- { name: PIPER_URL, value: "http://piper-tts:5000" }
- { name: WHISPER_MODEL, value: {{ $root.Values.whisperModel | quote }} }
{{- else if eq .name "billing-agent" }}
- name: ANTHROPIC_API_KEY
  valueFrom: { secretKeyRef: { name: {{ $root.Values.anthropicSecret }}, key: ANTHROPIC_API_KEY } }
- { name: BILLING_MODEL, value: {{ $root.Values.models.billing | quote }} }
- { name: HARDENED, value: {{ $root.Values.hardened | quote }} }
{{- end }}
{{- end }}
