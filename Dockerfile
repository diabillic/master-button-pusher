# Build: docker build --pull --build-arg PATCHED_AT=$(date +%s) --build-arg REVISION=$(git rev-parse HEAD) -t master-button-pusher .
# Run:   docker run -d --name master-button-pusher --restart unless-stopped \
#     --env-file agent.env \
#     -p 8782:8782 \
#     master-button-pusher
#
# agent.env holds the settings in .env.example (the deploy workflow renders it from repo variables and secrets).

FROM python:3.13-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
ENV TZ=America/New_York

ARG DEBIAN_FRONTEND=noninteractive
ARG PATCHED_AT=unknown
RUN echo "Patching the base OS ($PATCHED_AT)" \
 && apt-get update \
 && apt-get -y full-upgrade \
 && apt-get install -y --no-install-recommends ca-certificates tzdata \
 && ln -snf "/usr/share/zoneinfo/$TZ" /etc/localtime && echo "$TZ" > /etc/timezone \
 && apt-get clean && rm -rf /var/lib/apt/lists/*

RUN groupadd --system master-button-pusher \
 && useradd --system --gid master-button-pusher --home-dir /var/lib/master-button-pusher --shell /usr/sbin/nologin master-button-pusher \
 && install -d -o master-button-pusher -g master-button-pusher /var/lib/master-button-pusher

WORKDIR /opt/master-button-pusher/app
COPY requirements.txt ./
RUN pip install -r requirements.txt
COPY master_button_pusher/ ./master_button_pusher/
ARG REVISION=unknown
RUN echo "$REVISION" > REVISION

USER master-button-pusher
EXPOSE 8782
HEALTHCHECK --interval=60s --timeout=15s --start-period=2m --retries=5 \
  CMD ["python", "-m", "master_button_pusher.health"]
CMD ["python", "-m", "master_button_pusher"]
