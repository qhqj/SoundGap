#!/bin/bash
set -eu
mkdir -p .local
cd .local
ff=$(python -c "import imageio_ffmpeg as f; print(f.get_ffmpeg_exe())")
"$ff" -v error -y -f lavfi -i 'testsrc2=s=960x540:d=5:r=60' -f lavfi -i 'anullsrc=r=48000:d=5' -vf "select='if(lt(t,2),not(mod(n,3)),not(mod(n,2)))'" -fps_mode vfr -c:v h264_videotoolbox -allow_sw 0 -b:v 2M -c:a aac vfr.mp4
printf '1\n00:00:00,100 --> 00:00:03,000\n声隙硬字幕测试\n' > qa.srt
"$ff" -v error -y -i vfr.mp4 -vf 'subtitles=qa.srt' -c:v libx264 -c:a copy hard.mp4
"$ff" -v error -y -i vfr.mp4 -i qa.srt -c copy -c:s mov_text soft.mp4
for i in vfr hard soft; do
 ffprobe -v error -show_entries stream=codec_name,avg_frame_rate,r_frame_rate,duration -of compact "$i.mp4"
 "$ff" -v error -xerror -i "$i.mp4" -f null -
done
