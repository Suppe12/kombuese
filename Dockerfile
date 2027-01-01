# Kombüse: self-hosted kitchen app. Python standard library, plus the Anthropic SDK for AI runs with Claude. No build step.
# Video import (docs/video.md): a small ffmpeg (first stage), yt-dlp (pinned in requirements.txt; sites change often, so the app can
# update it into the data directory, Settings → Video & Whisper) and QuickJS as the JavaScript runtime yt-dlp needs for YouTube.

# ffmpeg with only what the video import uses: read the usual formats, join picture and sound, write MP3/WAV and JPEG stills.
# No network, no devices, a dozen of several hundred filters: most security holes are found in the parts left out here, or in the
# libraries Alpine's package brings along. FFMPEG_COMMIT is the tip of FFmpeg's branch release/9.1 (fixes after 9.1); git checks the
# download by that hash. FFMPEG_FIXES: security fixes of the main branch that are not in there yet (hflip CVE-2026-151033, scaler
# CVE-2026-150646). Update: take the newest commit of the branch (or of the next release) and drop the fixes it already has.
FROM python:3.15-alpine AS ffmpeg
ARG FFMPEG_COMMIT=6642cd76fc7925f84ae6a00836c11ad6174d6d02
ARG FFMPEG_VERSION=9.1-71-g6642cd7
ARG FFMPEG_FIXES="24f8e5dc69c12bb0eb8bcf471ff00fbb0c9ac49d 9b549fe43de316f360614e47a0a86f0787812a24"
RUN apk add --no-cache build-base nasm pkgconf git dav1d-dev lame-dev zlib-dev \
 && mkdir /src && cd /src && git init -q \
 && git fetch -q --depth 1 https://github.com/FFmpeg/FFmpeg.git "$FFMPEG_COMMIT" && git checkout -q FETCH_HEAD \
 && for fix in $FFMPEG_FIXES; do git fetch -q --depth 2 https://github.com/FFmpeg/FFmpeg.git "$fix" \
      && git diff "$fix^" "$fix" -- '*.c' '*.h' > /tmp/fix.patch && test -s /tmp/fix.patch && git apply /tmp/fix.patch || exit 1; done \
 && rm -rf .git && echo "$FFMPEG_VERSION" | tee VERSION RELEASE
RUN cd /src && ./configure --prefix=/out --disable-everything --disable-autodetect --disable-network --disable-avdevice \
      --disable-doc --disable-debug --disable-ffplay --enable-zlib --enable-libdav1d --enable-libmp3lame \
      --enable-protocol=file,pipe \
      --enable-demuxer=mov,matroska,mpegts,flv,avi,ogg,mp3,aac,wav,flac \
      --enable-muxer=mp4,mov,ipod,matroska,webm,mp3,wav,adts,image2,null \
      --enable-decoder=h264,hevc,vp8,vp9,libdav1d,mpeg4,h263,flv,mpeg2video,mjpeg \
      --enable-decoder=aac,aac_latm,mp3float,mp3,opus,vorbis,ac3,eac3,flac,alac,pcm_s16le,pcm_s16be,pcm_s24le,pcm_f32le,pcm_u8,pcm_alaw,pcm_mulaw \
      --enable-parser=h264,hevc,vp8,vp9,av1,mpeg4video,h263,mpegvideo,mjpeg,aac,aac_latm,mpegaudio,opus,vorbis,ac3,flac \
      --enable-bsf=aac_adtstoasc,h264_mp4toannexb,hevc_mp4toannexb,extract_extradata,setts,vp9_superframe,vp9_superframe_split,av1_frame_merge,av1_frame_split,null \
      --enable-encoder=libmp3lame,pcm_s16le,mjpeg \
      --enable-filter=scale,fps,format,null,trim,setpts,transpose,hflip,vflip,aresample,aformat,anull,atrim,asetpts \
 && make -j"$(nproc)" && make install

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
# upgrade: security fixes of Alpine that the base image does not have yet. sqlite-libs: Alpine 3.25 still has 3.54 with known holes,
# the next Alpine has 3.55. pip goes at the end: the app updates yt-dlp without it, and it carries old copies of other packages.
RUN apk upgrade --no-cache \
 && apk add --no-cache --repository=https://dl-cdn.alpinelinux.org/alpine/edge/main "sqlite-libs>=3.55.0" \
 && apk add --no-cache tzdata quickjs libdav1d lame-libs \
 && pip install --no-cache-dir -r /tmp/requirements.txt \
 && if [ -n "$YTDLP_VERSION" ]; then pip install --no-cache-dir "yt-dlp[default]==${YTDLP_VERSION}"; fi \
 && rm -rf /usr/local/bin/pip* /usr/local/lib/python3.*/site-packages/pip /usr/local/lib/python3.*/site-packages/pip-*.dist-info \
      /usr/local/lib/python3.*/ensurepip \
 && adduser -D -u 1000 kombuese \
 && mkdir -p /data /secrets \
 && chown kombuese:kombuese /data

COPY --from=ffmpeg /out/bin/ffmpeg /out/bin/ffprobe /usr/local/bin/
COPY app/ /app/
COPY tools/ /app/tools/

USER kombuese
WORKDIR /app
EXPOSE 9926
VOLUME ["/data"]
HEALTHCHECK --interval=60s --timeout=5s CMD wget -qO- http://127.0.0.1:9926/api/version >/dev/null || exit 1
CMD ["python", "/app/server.py"]
