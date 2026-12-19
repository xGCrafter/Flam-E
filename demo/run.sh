#!/usr/bin/env bash
# Build and run the Flam-E PC demo (real engine + renderer, terminal UI).
#
# Usage: ./run.sh [--script | --headless]
set -euo pipefail
cd "$(dirname "$0")/.."

clang++ -std=c++17 -Wall -Wextra -O2 \
  -Iengine/include -Irender/include \
  engine/src/engine.cpp render/src/render.cpp render/src/animator.cpp demo/main.cpp \
  -o /tmp/flam_e_demo

/tmp/flam_e_demo "$@"
