#!/usr/bin/env bash
# Build whisper.cpp's whisper-cli for the Steam Deck, as a normal user.
#
#   bash stt/build_whisper.sh
#
# - Uses the source in stt/src/whisper.cpp (see README), which must be at the pinned
#   commit below, the same commit upstream Decktation builds. The Decky store's build
#   (backend/entrypoint.sh) runs this same script on a fresh copy of that commit.
# - CPU only, no GPU/Vulkan, no OpenMP, no network during the build. The flags below
#   keep the ARM-only KleidiAI download (FetchContent) disabled.
# - Targets the Deck's Zen 2 CPU (AVX2/FMA/F16C), not the build machine (GGML_NATIVE=OFF).
# - Fully static: glibc, libstdc++ and libgcc are inside the program, so it does not
#   depend on the libraries of the SteamOS version it runs on.
# - Also copies the voice detection model from the same source tree, and writes
#   whisper-cli.sha256 next to the program.
# - Refuses to run as root.
#
# Optional folders: WHISPER_SRC (default stt/src/whisper.cpp), WHISPER_BUILD
# (default <source>/build) and WHISPER_OUT (default stt/out).
set -euo pipefail

PIN=f24588a272ae8e23280d9c220536437164e6ed28
VAD_SHA256=2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="${WHISPER_SRC:-$HERE/src/whisper.cpp}"
BUILD="${WHISPER_BUILD:-$SRC/build}"
OUT="${WHISPER_OUT:-$HERE/out}"

if [ "$(id -u)" -eq 0 ]; then echo "REFUSING: do not build as root" >&2; exit 1; fi
command -v cmake >/dev/null || { echo "BLOCKER: cmake not found (sudo apt install cmake)" >&2; exit 2; }
[ "$(git -C "$SRC" rev-parse HEAD)" = "$PIN" ] || { echo "BLOCKER: source is not at pinned commit $PIN" >&2; exit 2; }
[ -z "$(git -C "$SRC" status --porcelain --untracked-files=no)" ] || { echo "BLOCKER: source has local modifications" >&2; exit 2; }

cmake -S "$SRC" -B "$BUILD" \
  -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_SHARED_LIBS=OFF \
  -DGGML_NATIVE=OFF -DGGML_AVX=ON -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON \
  -DGGML_OPENMP=OFF -DGGML_CPU_KLEIDIAI=OFF \
  -DWHISPER_CURL=OFF -DWHISPER_SDL2=OFF \
  -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_SERVER=OFF -DWHISPER_BUILD_EXAMPLES=ON \
  -DCMAKE_EXE_LINKER_FLAGS="-static"
cmake --build "$BUILD" --config Release --target whisper-cli -j"$(nproc)"

mkdir -p "$OUT"
install -m 0755 "$BUILD/bin/whisper-cli" "$OUT/whisper-cli"
VAD="$SRC/models/for-tests-silero-v6.2.0-ggml.bin"
[ "$(sha256sum "$VAD" | cut -d' ' -f1)" = "$VAD_SHA256" ] || { echo "BLOCKER: $VAD does not match its pinned SHA-256" >&2; exit 2; }
install -m 0644 "$VAD" "$OUT/ggml-silero-v6.2.0.bin"

# (Outputs go into variables first: with pipefail, "cmd | grep -q" can fail when grep stops early.)
HEADERS="$(readelf -lW "$OUT/whisper-cli")$(readelf -dW "$OUT/whisper-cli")"
case "$HEADERS" in
  *INTERP*|*NEEDED*) echo "BLOCKER: whisper-cli is not fully static" >&2; exit 2 ;;
esac
# miniaudio's audio-device code references dlopen, so the linker warns about it; whisper-cli
# only decodes the WAV file it is given and never opens an audio device.
LIBC="$(ldd --version)"
echo "--- fully static; C library built in: ${LIBC%%$'\n'*} ---"
echo "--- file mode (must not be setuid/setgid) ---"
stat -c '%A %n' "$OUT/whisper-cli"
(cd "$OUT" && sha256sum whisper-cli | tee whisper-cli.sha256)
