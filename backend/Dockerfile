# Decky store build (Decky CLI): builds bin/whisper-cli and copies the voice detection model,
# both from whisper.cpp's source at the commit pinned in stt/build_whisper.sh, with that same
# script (see entrypoint.sh). Nothing prebuilt is used. whisper-cli is fully static, so the
# Ubuntu version used here does not matter on the Deck.
FROM ubuntu:24.04

RUN apt-get update \
 && apt-get install -y --no-install-recommends bash binutils ca-certificates cmake g++ git make \
 && rm -rf /var/lib/apt/lists/*

# Build as an unprivileged user (nobody), also when the container is started as root.
USER 65534:65534

# entrypoint.sh should always be located in the backend folder
ENTRYPOINT [ "/backend/entrypoint.sh" ]
