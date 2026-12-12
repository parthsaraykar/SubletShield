#!/bin/sh
# Assemble labelled videos from the two REAL browser captures (no editing of content, only trimming + captions).
set -eu
cd "$(dirname "$0")/.."
T=$(mktemp -d)
F=/System/Library/Fonts/Helvetica.ttc
printf 'Recorded demonstration — results from a previous successful AI investigation' > "$T/banner.txt"
printf 'Live run 2026-12-12 01:39 UTC · real Gemma 4 screenshot reading and AI conversation check' > "$T/capA.txt"
printf 'Live run 2026-12-12 01:48 UTC · report from typed fields (no AI) · real multi-agent assistant answers' > "$T/capB.txt"
vf() { echo "drawbox=x=0:y=ih-64:w=iw:h=64:color=0x192A30@0.82:t=fill,drawtext=fontfile=$F:textfile=$T/banner.txt:fontcolor=white:fontsize=22:x=24:y=h-56,drawtext=fontfile=$F:textfile=$T/$1:fontcolor=0xC9D6DE:fontsize=16:x=24:y=h-26"; }
A=$(ls live_run/video/*.webm); B=$(ls live_assistant_run/video/*.webm)
mkdir -p video
ffmpeg -v error -y -ss 0 -to 172.5 -i "$A" -vf "$(vf capA.txt)" -c:v libx264 -pix_fmt yuv420p -r 30 -crf 23 "$T/a.mp4"
ffmpeg -v error -y -ss 105.5 -to 233.5 -i "$B" -vf "$(vf capB.txt)" -c:v libx264 -pix_fmt yuv420p -r 30 -crf 23 "$T/b.mp4"
printf "file '%s'\nfile '%s'\n" "$T/a.mp4" "$T/b.mp4" > "$T/list.txt"
ffmpeg -v error -y -f concat -safe 0 -i "$T/list.txt" -c copy video/SubletShield_full_walkthrough.mp4
ffmpeg -v error -y -i video/SubletShield_full_walkthrough.mp4 -vf "setpts=PTS/2" -r 30 -c:v libx264 -pix_fmt yuv420p -crf 24 video/SubletShield_demo_short_2x.mp4
for f in video/*.mp4; do echo "$f $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f")s $(du -h "$f" | cut -f1)"; done
