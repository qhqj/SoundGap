#!/bin/bash
set -eu
mkdir -p .local
cd .local
say -v Tingting -o voice.aiff '嗯，啊，呃，额，那个，这个，就是，然后，嗯嗯，啊啊，我我我，这个这个方案，我想说，还是重新讲一下。今天是二零二六年十二月二十五日，预算三千六百元。测试 API 和 Python。好啊，我们明天见。'
say -v 'Eddy (中文（中国大陆）)' -o b.aiff '嗯，我也说两句。这个版本里面啊，音频和视频一起处理。然后那个，大家觉得怎么样？好啊，我们先来测试一下。'
for i in voice b; do ffmpeg -v error -y -i "$i.aiff" -ar 16000 "$i.wav"; done
ffmpeg -v error -y -i voice.wav -i b.wav -filter_complex '[0:a]apad=pad_dur=2[a];[1:a]apad=pad_dur=2[b];[a][b]concat=n=2:v=0:a=1' pair.wav
ffmpeg -v error -y -stream_loop -1 -i pair.wav -t 60 min.wav
ffmpeg -v error -y -f lavfi -i testsrc2=size=960x540:rate=30000/1001 -i min.wav -shortest -c:v h264_videotoolbox -b:v 1800k -c:a aac demo.mp4
