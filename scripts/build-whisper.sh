#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREFIX="$ROOT/.local/whisper"
SRC="$ROOT/.cache/whisper.cpp"
BUILD="$SRC/build"
if ! command -v apt-get >/dev/null 2>&1; then echo "Gunakan Ubuntu/Debian untuk builder ini."; exit 1; fi
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y git cmake ninja-build build-essential pkg-config libvulkan-dev glslc vulkan-tools ffmpeg
mkdir -p "$ROOT/.cache" "$PREFIX/bin"
if [ ! -d "$SRC/.git" ]; then git clone --depth 1 https://github.com/ggml-org/whisper.cpp.git "$SRC"; else git -C "$SRC" pull --ff-only; fi
cmake -S "$SRC" -B "$BUILD" -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_VULKAN=ON -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON
cmake --build "$BUILD" --config Release --target whisper-cli -j "$(nproc)"
install -m 0755 "$BUILD/bin/whisper-cli" "$PREFIX/bin/whisper-cli"
printf '%s\n' "vulkan" > "$PREFIX/bin/whisper-build-backend"
echo "Build whisper.cpp selesai. Binary: $PREFIX/bin/whisper-cli"
echo "Catatan: build Vulkan berhasil tidak menjamin driver Mali dapat diakses dari PRoot."
if command -v vulkaninfo >/dev/null 2>&1; then vulkaninfo --summary || true; fi
echo "Unduh model multilingual dan set WHISPER_MODEL_PATH pada backend/.env."
