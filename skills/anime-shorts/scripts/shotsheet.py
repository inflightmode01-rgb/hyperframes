import json, subprocess, sys, os
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "Montserrat-ExtraBold.ttf")
a0, a1, out = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
shots = [s for s in json.load(open("work/shots.json")) if s["b"] > a0 and s["a"] < a1]
os.makedirs("work/tmpss", exist_ok=True); files = []
for i, s in enumerate(shots):
    t = (s["a"] + s["b"]) / 2; f = f"work/tmpss/{i:03d}.png"
    subprocess.run(["ffmpeg","-v","error","-y","-ss",f"{t:.2f}","-i","src/ep.mp4","-frames:v","1","-vf",
      f"scale=256:144,drawtext=fontfile={FONT}:text='{s['a']:.1f}-{s['b']:.1f}':x=4:y=4:fontsize=18:fontcolor=yellow:borderw=2",f],check=True)
    files.append(f)
cols = 8; rows = (len(files) + cols - 1) // cols
args = sum((["-i", f] for f in files), [])
flt = "".join(f"[{i}]" for i in range(len(files))) + f"xstack=inputs={len(files)}:layout=" + "|".join(f"{(i%cols)*256}_{(i//cols)*144}" for i in range(len(files))) + ":fill=black"
subprocess.run(["ffmpeg","-v","error","-y",*args,"-filter_complex",flt,out],check=True)
print(len(files))
