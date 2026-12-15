#!/usr/bin/env bash
# One-time tools for anime-shorts (CPU only, no keys).
set -e
pip install -q faster-whisper
[ -x /root/cv4/bin/python ] || python3 -m venv /root/cv4
/root/cv4/bin/pip install -q "opencv-python-headless<5" numpy && /root/cv4/bin/pip install -q --no-deps scenedetect
# anime face + person detectors (YOLO, ONNX, weights from Hugging Face deepghs) for action-aware framing
/root/cv4/bin/pip install -q dghs-imgutils platformdirs
/root/cv4/bin/python -c "from imgutils.detect import detect_faces, detect_person; from PIL import Image; im=Image.new('RGB',(64,64)); detect_faces(im); detect_person(im)" >/dev/null 2>&1 || true
D="$(cd "$(dirname "$0")/.." && pwd)/assets"; mkdir -p "$D"
[ -f "$D/Montserrat-ExtraBold.ttf" ] || curl -sSfL -o "$D/Montserrat-ExtraBold.ttf" https://raw.githubusercontent.com/JulietaUla/Montserrat/master/fonts/ttf/Montserrat-ExtraBold.ttf
[ -f "$D/lbpcascade_animeface.xml" ] || curl -sSfL -o "$D/lbpcascade_animeface.xml" https://raw.githubusercontent.com/nagadomi/lbpcascade_animeface/master/lbpcascade_animeface.xml

M="$(cd "$(dirname "$0")/.." && pwd)/models"; mkdir -p "$M"; pip install -q safetensors
[ -f "$M/av3.safetensors" ] || curl -sSfL -o "$M/av3.safetensors" https://huggingface.co/mlx-community/Real-ESRGAN-animevideov3/resolve/main/model.safetensors
python3 -c "from faster_whisper import WhisperModel; WhisperModel('large-v3-turbo', device='cpu', compute_type='int8')" >/dev/null 2>&1 || true
# caption timing: CTC forced alignment with a Russian wav2vec2 model (align.py), numbers spelled out for it
pip install -q transformers num2words
python3 -c "from huggingface_hub import snapshot_download as s; s('jonatasgrosman/wav2vec2-large-xlsr-53-russian', allow_patterns=['*.json', 'pytorch_model.bin'])" >/dev/null 2>&1 || true
echo "anime-shorts ready"
