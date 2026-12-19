#!/usr/bin/env bash
# Render a tick range of one mood to numbered PPMs, then a GIF (needs ffmpeg).
#
# Usage: ./tools/snapshot.sh [mood] [start_tick] [end_tick] [fps] [scale]
#   mood        content | happy | curious | scared | frustrated | sleepy | blownout | relighting
#   start_tick  first tick (default 0)
#   end_tick    last tick, inclusive (default 47)
#   fps         GIF frame rate (default 14, the target tick rate)
#   scale       integer upscale for the GIF (default 16 -> 256x256)
#
# PPM frames go to snapshots/<mood>/. The GIF goes to snapshots/<mood>/<mood>.gif.
set -euo pipefail
cd "$(dirname "$0")/.."

mood="${1:-content}"
start="${2:-0}"
end="${3:-47}"
fps="${4:-14}"
scale="${5:-16}"

outdir="snapshots/${mood}"
mkdir -p "$outdir"
rm -f "$outdir"/*.ppm

clang++ -std=c++17 -Wall -Wextra \
  -Iinclude -I../engine/include \
  src/render.cpp tools/preview.cpp \
  -o /tmp/flam_e_preview

count=0
for ((t = start; t <= end; t++)); do
  printf -v name "%s/%s_%03d.ppm" "$outdir" "$mood" "$t"
  /tmp/flam_e_preview "$mood" "$t" "$name" >/dev/null
  count=$((count + 1))
done
echo "wrote ${count} frames to ${outdir}"

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "ffmpeg not found; frames only"
  exit 0
fi

ffmpeg -y -loglevel error -framerate "$fps" -start_number "$start" \
  -i "$outdir/${mood}_%03d.ppm" \
  -vf "scale=iw*${scale}:ih*${scale}:flags=neighbor" \
  "$outdir/${mood}.gif"
echo "wrote ${outdir}/${mood}.gif"
