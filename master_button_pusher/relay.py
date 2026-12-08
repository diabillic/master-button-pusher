"""What Master Button Pusher posts for an agent: the agent's own embeds, sent under the name
"Master Button Pusher" with the agent's icon, its name above the title and a footer saying who it's for.

Only Discord webhook URLs are accepted as destinations, so the relay can't be used to reach anything else.
Webhook URLs carry their token: they're never logged.
"""

from __future__ import annotations

import logging
import re
import time

import requests

log = logging.getLogger(__name__)

NAME = "Master Button Pusher"
WEBHOOK = re.compile(r"^https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+/?$")
MAX_EMBEDS = 10  # Discord's limit per message


class BadRequest(Exception):
    pass


def _norm(text: str) -> str:
    return re.sub(r"[\s_]+", "-", text.strip().lower())


def _author(agent: str, own: str) -> str:
    """The agent's name, keeping an embed's own author line when it says more than that."""
    if not own or _norm(own) == _norm(agent):
        return agent
    return own if _norm(agent) in _norm(own) else f"{agent} · {own}"


def render(body: dict) -> tuple[str, dict]:
    """(webhook, Discord payload) for a relay request; BadRequest if it isn't one."""
    if not isinstance(body, dict):
        raise BadRequest("the body must be a JSON object")
    agent = str(body.get("agent") or "").strip()
    icon = str(body.get("icon") or "").strip()
    hook = str(body.get("webhook") or "").strip()
    embeds = body.get("embeds")
    if not agent or len(agent) > 80 or any(ord(c) < 32 for c in agent):
        raise BadRequest("agent must be a name of 1-80 characters")
    if icon and (not icon.startswith("https://") or len(icon) > 500):
        raise BadRequest("icon must be an https URL")
    if not WEBHOOK.match(hook):
        raise BadRequest("webhook must be a Discord webhook URL")
    if not isinstance(embeds, list) or not 1 <= len(embeds) <= MAX_EMBEDS or not all(isinstance(e, dict) for e in embeds):
        raise BadRequest(f"embeds must be a list of 1-{MAX_EMBEDS} embed objects")
    out = []
    for e in embeds:
        e = dict(e)
        e["author"] = {"name": _author(agent, str((e.get("author") or {}).get("name") or ""))[:256]}
        if icon:
            e["author"]["icon_url"] = icon
        own_footer = str((e.get("footer") or {}).get("text") or "")
        e["footer"] = {"text": ((own_footer + "\n") if own_footer else "") + f"Posted by {NAME} for {agent}"}
        e["footer"]["text"] = e["footer"]["text"][-2048:]
        out.append(e)
    payload = {"username": NAME, "embeds": out, "allowed_mentions": {"parse": []}}
    if icon:
        payload["avatar_url"] = icon
    return hook, payload


def post_webhook(url: str, payload: dict) -> bool:
    for _ in range(3):
        try:
            r = requests.post(url, json=payload, params={"wait": "true"}, timeout=15)
        except requests.RequestException as exc:
            log.warning("Discord didn't answer (%s)", type(exc).__name__)
            return False
        if r.status_code == 429:  # rate limited: wait as told, then retry
            try:
                wait = float(r.json().get("retry_after", 1))
            except (ValueError, TypeError, AttributeError):
                wait = 2.0
            time.sleep(min(wait, 10))
            continue
        if r.ok:
            return True
        log.warning("Discord refused the message: HTTP %s", r.status_code)
        return False
    return False
