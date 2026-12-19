#!/usr/bin/env bash
# Cuts video/raw/voxsure_live_raw.mp4 (the 19 Dec live notebook recording, 1920x916) into the sped-up clips the video uses.
# Every clip is cropped to the notebook area (x 0-1545, y 134-874): that removes the browser's debugging banner, the
# extension badge and the file panel. Nothing else is edited; footage is only sped up.
set -euo pipefail
cd "$(dirname "$0")"
IN="raw/voxsure_live_raw.mp4"
OUT="public/clips"
mkdir -p "$OUT"
VF="crop=1544:740:0:134"
ENC=(-an -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p -r 30)

# name  start  end  speed
cut() { ffmpeg -v error -y -ss "$2" -to "$3" -i "$IN" -vf "$VF,setpts=PTS/$4,fps=30" "${ENC[@]}" "$OUT/$1.mp4"; }

# two source ranges, each with its own speed, joined into one clip
cut2() {
  ffmpeg -v error -y -i "$IN" -filter_complex \
    "[0:v]trim=$2:$3,setpts=(PTS-STARTPTS)/$4,$VF,fps=30[a];[0:v]trim=$5:$6,setpts=(PTS-STARTPTS)/$7,$VF,fps=30[b];[a][b]concat=n=2:v=1[v]" \
    -map "[v]" "${ENC[@]}" "$OUT/$1.mp4"
}

cut2 c1_notebook 0 9 2   66 177 16     # intro, then the 34 module cells loading
cut  c2_selftest 207 223 2             # 24/24 self-test, injected-error controls, sealed split
cut2 c3_invoice 225 316 12   316 330 1.4  # live read of the demo invoice: running, then per-attempt transcripts
cut  c4_bench 386 398 1.5              # saved output from an earlier session: arm comparison
cut2 c5_live 485 531 8   531 563 2.5   # live: 3 hard sentences, raw (A) vs pipeline (D)
cut  c6_round3 628 664 3               # saved round-3 report: 116 sentences, 152 values

for f in "$OUT"/*.mp4; do
  printf '%s %s\n' "$(basename "$f")" "$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f")"
done
