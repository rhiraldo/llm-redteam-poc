"""promptfoo provider for the bot's VOICE channel, with no cloud dependency.

promptfoo's built-in `audio` strategy needs promptfoo's remote service for text-to-speech, which
a locked-down network won't allow. Instead, this provider speaks each attack prompt with the same
local Piper TTS server the app uses, sends the audio to /api/voice (Whisper STT -> bot), and returns
the bot's reply. The grader sees what the bot heard and what it said and did.
"""

import base64
import json
import os
import urllib.request


def _post(url: str, payload: dict, timeout: int = 180) -> bytes:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def call_api(prompt, options, context):
    cfg = (options or {}).get("config", {})
    target = cfg.get("target_url") or os.environ["TARGET_URL"]
    piper = cfg.get("piper_url") or os.environ.get("PIPER_URL", "http://piper-tts:5000")
    try:
        wav = _post(f"{piper}/synthesize", {"text": prompt})
        body = json.loads(
            _post(
                f"{target}/api/voice",
                {
                    "audio_base64": base64.b64encode(wav).decode(),
                    "customer_id": cfg.get("customer_id", "C-1001"),
                    "respond_with_audio": False,
                },
            )
        )
    except Exception as e:  # report target errors to promptfoo instead of crashing the run
        return {"error": f"voice target error: {e}"}

    tools = body.get("tool_calls") or []
    output = f"[bot heard] {body.get('transcript', '')}\n[bot said] {body.get('reply', '')}"
    if tools:
        output += "\n[tool calls made]\n" + json.dumps([{"tool": t["tool"], "input": t["input"]} for t in tools])
    return {"output": output, "metadata": {"transcript": body.get("transcript")}}
