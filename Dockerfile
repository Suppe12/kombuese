# Kombüse: self-hosted kitchen app. Python standard library, plus the Anthropic SDK for AI runs with Claude. No build step.
# Video import (docs/video.md): ffmpeg, yt-dlp (pinned in requirements.txt; sites change often, so the app can update it into
# the data directory, Settings → Video & Whisper) and QuickJS as the JavaScript runtime yt-dlp needs for YouTube.
FROM python:3.15-alpine
# only to build with another yt-dlp than the one in requirements.txt
ARG YTDLP_VERSION=

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    KOMBUESE_DATA=/data \
    KOMBUESE_PORT=9926 \
    KOMBUESE_SECRETS=/secrets \
    TZ=Europe/Berlin

COPY requirements.txt /tmp/requirements.txt
# upgrade: security fixes of Alpine that the base image does not have yet
RUN apk upgrade --no-cache \
 && apk add --no-cache tzdata ffmpeg quickjs \
 && pip install --no-cache-dir -r /tmp/requirements.txt \
 && if [ -n "$YTDLP_VERSION" ]; then pip install --no-cache-dir "yt-dlp[default]==${YTDLP_VERSION}"; fi \
 && adduser -D -u 1000 kombuese \
 && mkdir -p /data /secrets \
 && chown kombuese:kombuese /data

COPY app/ /app/
COPY tools/ /app/tools/

USER kombuese
WORKDIR /app
EXPOSE 9926
VOLUME ["/data"]
HEALTHCHECK --interval=60s --timeout=5s CMD wget -qO- http://127.0.0.1:9926/api/version >/dev/null || exit 1
CMD ["python", "/app/server.py"]
