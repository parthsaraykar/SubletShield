#!/bin/sh
# Assemble videos from the two REAL browser captures (no overlays or edits to content, only trimming).
set -eu
cd "$(dirname "$0")/.."
T=$(mktemp -d)
A=$(ls live_run/video/*.webm); B=$(ls live_assistant_run/video/*.webm)
mkdir -p video
ffmpeg -v error -y -ss 0 -to 154.8 -i "$A" -c:v libx264 -pix_fmt yuv420p -r 30 -crf 23 "$T/a.mp4"
ffmpeg -v error -y -ss 112.0 -to 233.5 -i "$B" -c:v libx264 -pix_fmt yuv420p -r 30 -crf 23 "$T/b.mp4"
printf "file '%s'\nfile '%s'\n" "$T/a.mp4" "$T/b.mp4" > "$T/list.txt"
ffmpeg -v error -y -f concat -safe 0 -i "$T/list.txt" -c copy video/SubletShield_full_walkthrough.mp4
ffmpeg -v error -y -i video/SubletShield_full_walkthrough.mp4 -vf "setpts=PTS/2" -r 30 -c:v libx264 -pix_fmt yuv420p -crf 24 video/SubletShield_demo_short_2x.mp4
for f in video/*.mp4; do echo "$f $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f")s $(du -h "$f" | cut -f1)"; done
