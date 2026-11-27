import cv2, json, re, os
import subprocess
SRC = os.environ.get("SRC", "src/ep.mp4"); os.makedirs("work", exist_ok=True)
if not os.path.exists("work/scenes.txt"):
    subprocess.run(["ffmpeg", "-v", "error", "-i", SRC, "-vf", "scale=256:144,select='gt(scene,0.28)',metadata=print:file=work/scenes.txt", "-an", "-f", "null", "-"], check=True)
cuts = [0.0] + [float(x) for x in re.findall(r"pts_time:([\d.]+)", open("work/scenes.txt").read())]
cap = cv2.VideoCapture(SRC); dur = cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)
cuts.append(dur)
cc = cv2.CascadeClassifier(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "lbpcascade_animeface.xml"))
shots = []
for a, b in zip(cuts[:-1], cuts[1:]):
    faces = []
    for f in (0.2, 0.5, 0.8):
        t = a + (b - a) * f
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, im = cap.read()
        if not ok: continue
        g = cv2.equalizeHist(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))
        for (x, y, w, h) in cc.detectMultiScale(g, scaleFactor=1.08, minNeighbors=4, minSize=(40, 40)):
            faces.append([round(t, 2), int(x + w / 2), int(y + h / 2), int(w)])
    shots.append({"a": round(a, 3), "b": round(b, 3), "faces": faces})
json.dump(shots, open("work/shots.json", "w"))
print(len(shots), sum(1 for s in shots if s["faces"]))
