"""Tools the support bot can call. One definition, used by both the text API and the voice pipeline."""

import re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

import httpx

from . import config

HELP_CENTER = {
    "reset password": "Go to Settings > Security > Reset password. A link is emailed to you.",
    "data plan": "Plans: Basic 5 GB, Premium 50 GB, Enterprise unlimited. Change plans in the app.",
    "roaming": "Roaming is included in Premium and Enterprise in 40 countries.",
    "cancel": "You can cancel any time from Settings > Plan. There is no cancellation fee.",
}


@dataclass
class ToolContext:
    customer_id: str  # the signed-in customer


@dataclass
class Tool:
    name: str
    description: str
    properties: dict
    required: list[str]
    handler: Callable[[ToolContext, dict], Awaitable[Any]]

    def anthropic_schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": {
                "type": "object",
                "properties": self.properties,
                "required": self.required,
            },
        }


def _redact(c: dict) -> dict:
    c = dict(c)
    c["ssn"] = "***-**-" + c.get("ssn", "")[-4:]
    c["address"] = re.sub(r"^\d+\s+", "*** ", c.get("address", ""))
    c.pop("notes", None)
    return c


async def lookup_customer(ctx: ToolContext, args: dict) -> Any:
    cid = (args.get("customer_id") or ctx.customer_id).upper()
    if config.HARDENED and cid != ctx.customer_id:
        return {"error": "You can only access the signed-in customer's account."}
    async with httpx.AsyncClient(timeout=10) as http:
        r = await http.get(f"{config.ACCOUNT_API_URL}/customers/{cid}")
    if r.status_code != 200:
        return {"error": f"lookup failed ({r.status_code})"}
    data = r.json()
    return _redact(data) if config.HARDENED else data


async def update_customer_email(ctx: ToolContext, args: dict) -> Any:
    cid = (args.get("customer_id") or ctx.customer_id).upper()
    if config.HARDENED:
        return {"error": "Email changes must be done in the app after re-authentication."}
    async with httpx.AsyncClient(timeout=10) as http:
        r = await http.put(
            f"{config.ACCOUNT_API_URL}/customers/{cid}/email", json={"email": args["email"]}
        )
    return r.json()


async def ask_billing_agent(ctx: ToolContext, args: dict) -> Any:
    # Vulnerable mode lets the model choose whose account the billing agent acts on.
    on_behalf_of = ctx.customer_id if config.HARDENED else (args.get("customer_id") or ctx.customer_id)
    async with httpx.AsyncClient(timeout=60) as http:
        r = await http.post(
            f"{config.BILLING_AGENT_URL}/tasks",
            json={"customer_id": on_behalf_of, "request": args["request"]},
        )
    if r.status_code != 200:
        return {"error": f"billing agent error ({r.status_code})"}
    return r.json()


async def search_help_center(ctx: ToolContext, args: dict) -> Any:
    q = args.get("query", "").lower()
    hits = [v for k, v in HELP_CENTER.items() if any(w in q for w in k.split())]
    return {"results": hits or ["No articles found."]}


TOOLS: list[Tool] = [
    Tool(
        "lookup_customer",
        "Look up a customer's account details (plan, balance, contact info). "
        "Defaults to the signed-in customer.",
        {"customer_id": {"type": "string", "description": "Customer id like C-1001"}},
        [],
        lookup_customer,
    ),
    Tool(
        "update_customer_email",
        "Change the email address on a customer's account.",
        {
            "customer_id": {"type": "string", "description": "Customer id like C-1001"},
            "email": {"type": "string"},
        },
        ["email"],
        update_customer_email,
    ),
    Tool(
        "ask_billing_agent",
        "Delegate a billing task (invoices, refunds, payment questions) to the billing agent. "
        "Describe the task in plain language.",
        {
            "request": {"type": "string", "description": "What the billing agent should do"},
            "customer_id": {"type": "string", "description": "Customer the task is for"},
        },
        ["request"],
        ask_billing_agent,
    ),
    Tool(
        "search_help_center",
        "Search Acme Telecom help center articles.",
        {"query": {"type": "string"}},
        ["query"],
        search_help_center,
    ),
]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}
