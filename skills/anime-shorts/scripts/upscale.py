#!/usr/bin/env python3
"""Anime upscaler: Real-ESRGAN animevideov3 (SRVGGNetCompact, x4), weights from HF mlx-community (safetensors, no pickle).
Usage: upscale.py in.mp4 out.mkv [--threads 4]   (any size in, 4x out, lossless-ish x264)"""
import sys, os, subprocess, numpy as np, torch, torch.nn as nn
from safetensors.numpy import load_file
W = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "models", "av3.safetensors")
class Net(nn.Module):
    def __init__(s):
        super().__init__(); L = [nn.Conv2d(3, 64, 3, 1, 1), nn.PReLU(64)]
        for _ in range(16): L += [nn.Conv2d(64, 64, 3, 1, 1), nn.PReLU(64)]
        L += [nn.Conv2d(64, 48, 3, 1, 1)]; s.body = nn.Sequential(*L); s.up = nn.PixelShuffle(4)
    def forward(s, x): return s.up(s.body(x)) + nn.functional.interpolate(x, scale_factor=4, mode="nearest")
def load():
    net = Net(); sd = {}
    for k, v in load_file(W).items():
        v = v.astype(np.float32)
        if v.ndim == 4: v = v.transpose(0, 3, 1, 2)   # MLX OHWI -> torch OIHW
        sd[k] = torch.from_numpy(np.ascontiguousarray(v))
    net.load_state_dict(sd); return net.eval()
if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]; torch.set_num_threads(int(os.environ.get("THREADS", "4")))
    w, h, fr = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "csv=p=0", src]).decode().strip().split(",")[:3]
    w, h = int(w), int(h); net = load().to(memory_format=torch.channels_last)
    flags = open("/proc/cpuinfo").read() if os.path.exists("/proc/cpuinfo") else ""
    BF16 = os.environ.get("BF16", "1" if ("amx_bf16" in flags or "avx512_bf16" in flags) else "0") == "1"
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w*4}x{h*4}", "-r", fr, "-i", "-",
                            "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", "-pix_fmt", "yuv420p", dst], stdin=subprocess.PIPE)
    n = reused = 0; prev = prev_y = None
    with torch.inference_mode():
        while True:
            b = dec.stdout.read(w * h * 3)
            if len(b) < w * h * 3: break
            im = np.frombuffer(b, np.uint8).reshape(h, w, 3)
            # anime is drawn on twos and threes: a held drawing is the same picture, reuse its upscale
            if prev is not None and np.abs(im.astype(np.int16) - prev).mean() < 0.6:
                y = prev_y; reused += 1
            else:
                x = (torch.from_numpy(im.copy()).permute(2, 0, 1)[None].float() / 255).to(memory_format=torch.channels_last)
                with torch.autocast("cpu", dtype=torch.bfloat16, enabled=BF16):   # AMX / AVX512-bf16: ~5x faster
                    y = net(x)
                y = y.float().clamp(0, 1)[0].permute(1, 2, 0).mul(255).round().byte().numpy()
                prev, prev_y = im.astype(np.int16), y
            enc.stdin.write(y.tobytes()); n += 1
    enc.stdin.close(); enc.wait(); print("frames", n, "reused", reused)
