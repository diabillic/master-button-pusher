"""Docker healthcheck: the relay answers /health."""

import os
import sys
import urllib.request

try:
    port = int(os.environ.get("PORT", "").strip() or 8782)
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=10) as resp:
        sys.exit(0 if resp.status == 200 else 1)
except Exception:
    sys.exit(1)
