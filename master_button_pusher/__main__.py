"""Entry point: python -m master_button_pusher

Master Button Pusher posts the other agents' alerts to Discord on their behalf (relay.py). Settings:
ALERT_TOKEN (required: the agents send it as a bearer token) and PORT (8782).
"""

from __future__ import annotations

import logging
import os
from http.server import ThreadingHTTPServer

from .server import make_handler

log = logging.getLogger("master_button_pusher")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    token = os.environ.get("ALERT_TOKEN", "").strip()
    if len(token) < 16:
        raise SystemExit("ALERT_TOKEN must be set (at least 16 characters)")
    port = int(os.environ.get("PORT", "").strip() or 8782)
    httpd = ThreadingHTTPServer(("0.0.0.0", port), make_handler(token))
    log.info("Relaying agent alerts on :%d", port)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
