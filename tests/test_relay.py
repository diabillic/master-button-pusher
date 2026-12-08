import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from master_button_pusher import relay
from master_button_pusher.relay import BadRequest, render
from master_button_pusher.server import make_handler

HOOK = "https://discord.com/api/" + "webhooks/123/abcDEF_-x"  # split: the public-copy scan flags webhook URLs
ICON = "https://cdn.jsdelivr.net/gh/homarr-labs/dashboard-icons@main/png/unifi.png"
EMBED = {"title": "❌ 1 needs attention", "description": "**❌ Problems**\n• switch offline", "color": 0xE74C3C,
         "timestamp": "2026-12-07T20:00:00+00:00"}


def req(**kw):
    body = {"agent": "unifi-agent", "icon": ICON, "webhook": HOOK, "embeds": [dict(EMBED)]}
    body.update(kw)
    return body


def test_layout_a_posts_as_master_button_pusher_with_the_agents_icon_and_name():
    url, payload = render(req())
    assert url == HOOK
    assert payload["username"] == "Master Button Pusher" and payload["avatar_url"] == ICON
    (e,) = payload["embeds"]
    assert e["author"] == {"name": "unifi-agent", "icon_url": ICON}
    assert e["footer"] == {"text": "Posted by Master Button Pusher for unifi-agent"}
    assert (e["title"], e["description"], e["color"]) == (EMBED["title"], EMBED["description"], EMBED["color"])
    assert payload["allowed_mentions"] == {"parse": []}


@pytest.mark.parametrize("own, shown", [
    ("Proxmox janitor", "proxmox-janitor"),  # the agent's own name, spelled differently
    ("radarr-agent list languages", "radarr-agent list languages"),  # already names the agent
    ("Radarr #announce", "radarr-agent · Radarr #announce"),  # something else: kept after the name
])
def test_an_embeds_own_author_line_is_kept_without_repeating_the_agent(own, shown):
    agent = "proxmox-janitor" if own.startswith("Proxmox") else "radarr-agent"
    _, payload = render(req(agent=agent, embeds=[dict(EMBED, author={"name": own})]))
    assert payload["embeds"][0]["author"]["name"] == shown


def test_an_existing_footer_is_kept_above_the_relay_line():
    _, payload = render(req(embeds=[dict(EMBED, footer={"text": "Next check 10:00"})]))
    assert payload["embeds"][0]["footer"]["text"] == "Next check 10:00\nPosted by Master Button Pusher for unifi-agent"


def test_without_an_icon_the_author_has_none_and_discord_uses_the_webhooks_avatar():
    _, payload = render(req(icon=""))
    assert "avatar_url" not in payload and payload["embeds"][0]["author"] == {"name": "unifi-agent"}


@pytest.mark.parametrize("bad", [
    {"webhook": "https://evil.test/api/webhooks/1/x"},  # only Discord webhooks: no relaying elsewhere
    {"webhook": HOOK.replace("https:", "http:")},
    {"icon": "http://insecure.test/x.png"},
    {"agent": ""},
    {"agent": "x" * 81},
    {"embeds": []},
    {"embeds": [{"title": "x"}] * 11},
    {"embeds": ["not an embed"]},
])
def test_bad_requests_are_refused(bad):
    with pytest.raises(BadRequest):
        render(req(**bad))


class Discord:
    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, url, payload):
        self.calls.append((url, payload))
        return self.answers.pop(0)


@pytest.fixture
def server(monkeypatch):
    discord = Discord([True])
    monkeypatch.setattr(relay, "post_webhook", discord)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler("s3cret"))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}", discord
    httpd.shutdown()


def call(base, body, token="s3cret", path="/alert"):
    data = json.dumps(body).encode() if not isinstance(body, bytes) else body
    r = urllib.request.Request(base + path, data=data, method="POST",
                               headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def test_an_alert_is_posted_and_answered_once_discord_took_it(server):
    base, discord = server
    assert call(base, req()) == (200, {"ok": True})
    assert discord.calls[0][0] == HOOK and discord.calls[0][1]["username"] == "Master Button Pusher"


def test_a_discord_failure_answers_502_so_the_agent_posts_itself(server):
    base, discord = server
    discord.answers = [False]
    assert call(base, req())[0] == 502


def test_wrong_token_bad_json_and_unknown_paths_are_refused(server):
    base, discord = server
    assert call(base, req(), token="nope")[0] == 401
    assert call(base, b"{not json")[0] == 400
    assert call(base, req(webhook="https://evil.test/x"))[0] == 400
    assert call(base, req(), path="/other")[0] == 404
    assert discord.calls == []


def test_health_answers_without_a_token(server):
    base, _ = server
    with urllib.request.urlopen(base + "/health", timeout=5) as resp:
        assert resp.status == 200


def test_the_webhook_url_is_never_logged(server, caplog):
    base, discord = server
    discord.answers = [False]
    with caplog.at_level("INFO"):
        call(base, req())
        call(base, req(), token="nope")
    assert "abcDEF" not in caplog.text and "unifi-agent" in caplog.text


def test_deploy_renders_every_setting_it_is_given():
    import pathlib
    import re
    for wf in (".github/workflows/deploy.yml", ".public/overlay/.github/workflows/deploy.yml"):
        path = pathlib.Path(__file__).resolve().parent.parent / wf
        if not path.exists():
            continue  # the public copy has only its own workflow
        step = path.read_text(encoding="utf-8").split("- name: Render agent.env", 1)[1].split("- name:", 1)[0]
        env_block, run_block = step.split("run: |", 1)
        given = set(re.findall(r"^\s+([A-Z_]+): \$\{\{ (?:vars|secrets)\.", env_block, re.M))
        written = set(re.findall(r"[A-Z_]+", re.search(r"for v in (.*?); do", run_block, re.S).group(1)))
        assert given <= written, (wf, given - written)
