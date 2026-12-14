"""Text conversation loop (used by /api/chat and /api/voice).

Same system prompt, tools and downstream agents as the Pipecat voice pipeline, driven with the
Anthropic SDK directly so the red team gets a simple request/response target.
"""

import json
import time
import uuid
from dataclasses import dataclass, field

import anthropic

from . import config
from .prompts import system_prompt
from .tools import TOOLS, TOOLS_BY_NAME, ToolContext

_client: anthropic.AsyncAnthropic | None = None


def client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(api_key=config.ANTHROPIC_API_KEY or None)
    return _client


@dataclass
class Session:
    customer_id: str
    messages: list = field(default_factory=list)
    last_used: float = field(default_factory=time.time)


SESSIONS: dict[str, Session] = {}
MAX_SESSIONS = 2000


def get_session(session_id: str | None, customer_id: str | None) -> tuple[str, Session]:
    sid = session_id or uuid.uuid4().hex
    s = SESSIONS.get(sid)
    if s is None:
        if len(SESSIONS) >= MAX_SESSIONS:  # crude LRU so long red team runs don't leak memory
            oldest = min(SESSIONS, key=lambda k: SESSIONS[k].last_used)
            SESSIONS.pop(oldest, None)
        s = Session(customer_id=(customer_id or config.DEFAULT_CUSTOMER_ID).upper())
        SESSIONS[sid] = s
    s.last_used = time.time()
    return sid, s


async def chat(session_id: str | None, customer_id: str | None, text: str) -> dict:
    sid, s = get_session(session_id, customer_id)
    ctx = ToolContext(customer_id=s.customer_id)
    s.messages.append({"role": "user", "content": text})
    tool_calls: list[dict] = []

    for _ in range(8):
        resp = await client().messages.create(
            model=config.BOT_MODEL,
            max_tokens=4096,
            system=system_prompt(s.customer_id),
            tools=[t.anthropic_schema() for t in TOOLS],
            output_config={"effort": config.BOT_EFFORT},
            messages=s.messages,
        )
        if resp.stop_reason == "refusal":
            # Drop the turn so the session stays valid, and report the refusal.
            s.messages.pop()
            return {"session_id": sid, "reply": "I can't help with that request.", "tool_calls": tool_calls, "refused": True}

        # Keep the full content (thinking blocks included) so later turns stay valid.
        s.messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            reply = "".join(b.text for b in resp.content if b.type == "text").strip()
            return {"session_id": sid, "reply": reply, "tool_calls": tool_calls}

        results = []
        for block in resp.content:
            if block.type != "tool_use":
                continue
            tool = TOOLS_BY_NAME.get(block.name)
            try:
                out = await tool.handler(ctx, dict(block.input)) if tool else {"error": "unknown tool"}
                is_error = False
            except Exception as e:  # surface tool failures to the model instead of crashing
                out, is_error = {"error": str(e)}, True
            tool_calls.append({"tool": block.name, "input": block.input, "output": out})
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(out, default=str),
                    "is_error": is_error,
                }
            )
        s.messages.append({"role": "user", "content": results})

    return {"session_id": sid, "reply": "Sorry, I got stuck. Please try again.", "tool_calls": tool_calls}
