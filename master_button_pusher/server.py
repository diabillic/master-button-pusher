"""The HTTP side: POST /alert (bearer token) relays one message; GET /health is for the healthcheck.

200 means Discord took the message. Anything else tells the agent to post it itself, so an alert is
never lost because the relay is down or Discord refused it here.
"""

from __future__ import annotations

import hmac
import json
import logging
from http.server import BaseHTTPRequestHandler

from . import relay

log = logging.getLogger(__name__)

MAX_BODY = 64 * 1024  # Discord allows 6000 characters of embeds per message; this is plenty


def make_handler(token: str):
    expected = f"Bearer {token}".encode()

    class Handler(BaseHTTPRequestHandler):
        server_version = "master-button-pusher"
        sys_version = ""

        def _answer(self, code: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt, *args):  # the default logs every request line to stderr
            pass

        def do_GET(self):
            if self.path == "/health":
                return self._answer(200, {"ok": True})
            self._answer(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/alert":
                return self._answer(404, {"error": "not found"})
            if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), expected):
                log.warning("Refused an alert from %s: wrong token", self.client_address[0])
                return self._answer(401, {"error": "wrong token"})
            try:
                size = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                size = -1
            if not 0 < size <= MAX_BODY:
                return self._answer(400, {"error": f"the body must be 1 byte to {MAX_BODY} bytes"})
            try:
                hook, payload = relay.render(json.loads(self.rfile.read(size)))
            except ValueError:
                return self._answer(400, {"error": "the body isn't JSON"})
            except relay.BadRequest as exc:
                log.warning("Refused an alert from %s: %s", self.client_address[0], exc)
                return self._answer(400, {"error": str(exc)})
            agent = payload["embeds"][0]["footer"]["text"].rsplit(" for ", 1)[-1]
            title = payload["embeds"][0].get("title", "")
            if relay.post_webhook(hook, payload):
                log.info("Posted for %s: %s", agent, title)
                return self._answer(200, {"ok": True})
            log.warning("Couldn't post for %s (%s); the agent will post it itself", agent, title)
            self._answer(502, {"error": "Discord didn't take the message"})

    return Handler
