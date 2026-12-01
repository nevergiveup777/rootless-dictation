#!/bin/sh
# Decky store build of the plugin's bin/ folder. The Decky CLI runs this in the image from
# backend/Dockerfile, with backend/ at /backend, the repository at /plugin and the future
# bin/ at /backend/out.
# 1. Fetches whisper.cpp's source at the commit pinned in stt/build_whisper.sh (only that commit).
# 2. Builds whisper-cli with stt/build_whisper.sh: the same script and flags as a local build.
# 3. Puts whisper-cli, its SHA-256 (whisper-cli.sha256) and the voice detection model in bin/.
# The speech model is not built here: Decky's installer downloads it (package.json "remote_binary").
set -eu

PIN="$(sed -n 's/^PIN=\([0-9a-f]\{40\}\)$/\1/p' /plugin/stt/build_whisper.sh)"
[ -n "$PIN" ] || { echo "BLOCKER: no pinned commit found in stt/build_whisper.sh" >&2; exit 2; }
WORK="$(mktemp -d)"
export HOME="$WORK"

git init -q "$WORK/whisper.cpp"
git -C "$WORK/whisper.cpp" fetch -q --depth 1 https://github.com/ggml-org/whisper.cpp.git "$PIN"
git -C "$WORK/whisper.cpp" checkout -q --detach FETCH_HEAD

WHISPER_SRC="$WORK/whisper.cpp" WHISPER_BUILD="$WORK/build" WHISPER_OUT="$WORK/out" \
  bash /plugin/stt/build_whisper.sh

install -m 0755 "$WORK/out/whisper-cli" /backend/out/whisper-cli
install -m 0644 "$WORK/out/whisper-cli.sha256" "$WORK/out/ggml-silero-v6.2.0.bin" /backend/out/
ls -l /backend/out
