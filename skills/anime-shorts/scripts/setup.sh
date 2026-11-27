#!/usr/bin/env bash
# One-time tools for anime-shorts (CPU only, no keys).
set -e
pip install -q faster-whisper
[ -x /root/cv4/bin/python ] || python3 -m venv /root/cv4
/root/cv4/bin/pip install -q "opencv-python-headless<5" numpy && /root/cv4/bin/pip install -q --no-deps scenedetect
D="$(cd "$(dirname "$0")/.." && pwd)/assets"; mkdir -p "$D"
[ -f "$D/Montserrat-ExtraBold.ttf" ] || curl -sSfL -o "$D/Montserrat-ExtraBold.ttf" https://raw.githubusercontent.com/JulietaUla/Montserrat/master/fonts/ttf/Montserrat-ExtraBold.ttf
[ -f "$D/lbpcascade_animeface.xml" ] || curl -sSfL -o "$D/lbpcascade_animeface.xml" https://raw.githubusercontent.com/nagadomi/lbpcascade_animeface/master/lbpcascade_animeface.xml

M="$(cd "$(dirname "$0")/.." && pwd)/models"; mkdir -p "$M"; pip install -q safetensors
[ -f "$M/av3.safetensors" ] || curl -sSfL -o "$M/av3.safetensors" https://huggingface.co/mlx-community/Real-ESRGAN-animevideov3/resolve/main/model.safetensors
echo "upscaler ready"
