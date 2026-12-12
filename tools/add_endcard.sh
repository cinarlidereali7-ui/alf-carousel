#!/usr/bin/env bash
# Short'un sonuna 3 sn'lik "COMMENT KELIME" kapanış kartı ekler, Reels kuyruğu için parçalara böler.
# Kullanım: bash tools/add_endcard.sh girdi.mp4 KELIME cikti_id
# Örnek:   bash tools/add_endcard.sh ~/short5.mp4 FLUME chute5_new_short
# Çıktı:   shorts/cikti_id.mp4.part00, .part01 ... (3,5 MB parçalar, GitHub'a tarayıcıdan yüklenebilir)
# Gerekenler: ffmpeg, python3, pip install pillow opencv-python-headless
set -euo pipefail
src=$1; kw=$2; id=$3
here=$(cd "$(dirname "$0")" && pwd); root=$(dirname "$here"); tmp=$(mktemp -d)
python3 "$here/endcard.py" "$src" "$kw" "$tmp/card.png"
d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$src")
off=$(python3 -c "print(round($d-0.3,3))"); tot=$(python3 -c "print(round($d+2.7,3))")
ffmpeg -v error -y -i "$src" -loop 1 -t 3 -framerate 30 -i "$tmp/card.png" \
 -filter_complex "[0:v]fps=30,format=yuv420p,setsar=1[a];[1:v]format=yuv420p,setsar=1[b];[a][b]xfade=transition=fade:duration=0.3:offset=$off[v];[0:a]apad=whole_dur=$tot[au]" \
 -map "[v]" -map "[au]" -c:v libx264 -preset veryfast -crf 23 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 -movflags +faststart -t "$tot" "$tmp/$id.mp4"
rm -f "$root/shorts/$id.mp4.part"*
split -b 3500000 -d -a 2 "$tmp/$id.mp4" "$root/shorts/$id.mp4.part"
ls -l "$root/shorts/$id.mp4.part"*
echo "Not: GitHub tarayıcı yüklemesinde tek commit ~100 MB'ı geçerse 'file too large' hatası veriyor; 3 video/commit güvenli."
