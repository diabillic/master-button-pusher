# Master Button Pusher

The orchestrator that posts alerts to Discord on behalf of the other agents. An agent hands it a
finished alert; Master Button Pusher posts it under its own name, with the alerting agent's icon and
name, so every alert in the channel comes from one sender while still showing who raised it.

It only relays: it doesn't merge, delay or drop alerts.

## What a relayed alert looks like

- **Sender:** "Master Button Pusher", with the alerting agent's icon as the avatar.
- **Above the title:** the agent's name and icon (e.g. `unifi-agent`). If the alert has its own author
  line that says more (e.g. `Radarr #announce`), it's kept after the name: `radarr-agent · Radarr #announce`.
- **Title, text and colour:** the agent's own, unchanged.
- **Footer:** `Posted by Master Button Pusher for unifi-agent`, under the alert's own footer if it has one.

## How agents use it

Agents send alerts through a shared `notice.py`. When `ALERT_RELAY_URL` and `ALERT_TOKEN` are set,
each Discord message goes to `POST <relay>/alert` instead:

```json
{"agent": "unifi-agent", "icon": "https://.../unifi.png",
 "webhook": "https://discord.com/api/webhooks/...", "embeds": [{"title": "...", "description": "..."}]}
```

- `200` means Discord took it. Anything else (relay down, wrong token, Discord refused) makes the
  agent post the alert itself, as it did before, so an alert is never lost to the relay.
- `ALERT_RELAY_URL` may list several addresses, tried in order: containers on the relay's own Docker
  host reach it through the Docker bridge (`http://172.17.0.1:8782`), others through the host's address.
- The agent says where the alert goes (its own webhook), so channels stay as each agent has them.
  Only Discord webhook URLs are accepted, and they're never logged (they carry their token).

`GET /health` answers without a token; the container's healthcheck uses it.

## Settings

| Name | Kind | |
| --- | --- | --- |
| `ALERT_TOKEN` | secret, required | shared with every agent; at least 16 characters |
| `PORT` | variable, optional | listening and published port (8782) |
| `AGENT_HOST`, `PRIORITY` | variables, required | the Docker host to deploy to, `high` |

## Deploy

Pushing to `main` runs the tests and deploys to `AGENT_HOST` through the host's `agent-deploy`,
like the other agents.

## Develop

```sh
python -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m pytest -q
```
