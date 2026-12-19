#!/usr/bin/env bash
# Build and run the terminal preview. Usage: ./tools/preview.sh [mood] [tick]
set -e
cd "$(dirname "$0")/.."

clang++ -std=c++17 -Wall -Wextra \
  -Iinclude -I../engine/include \
  src/render.cpp tools/preview.cpp \
  -o /tmp/flam_e_preview

/tmp/flam_e_preview "$@"
