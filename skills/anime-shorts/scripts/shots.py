"""Shot list + who is in each shot. Run with the cv4 venv: /root/cv4/bin/python shots.py
work/shots.json: [{"a", "b", "faces": [[t, cx, cy, w], ...], "people": [[t, x0, x1, score], ...]}, ...]
Faces and bodies come from deepghs imgutils (YOLO anime face / person detectors, ONNX on CPU); the old
LBP anime-face cascade is the fallback when imgutils is missing. Bodies matter for framing: a character's
arm, weapon or spell reaches far outside the face box.
"""
import cv2, json, re, os, subprocess, tempfile
SRC = os.environ.get("SRC", "src/ep.mp4"); os.makedirs("work", exist_ok=True)
if not os.path.exists("work/scenes.txt"):
    # 0.15: dark anime scenes change little between shots; 0.28 missed two cuts in three (one crop over several shots)
    subprocess.run(["ffmpeg", "-v", "error", "-i", SRC, "-vf", "scale=256:144,select='gt(scene,0.15)',metadata=print:file=work/scenes.txt", "-an", "-f", "null", "-"], check=True)
cuts = [0.0]
for x in re.findall(r"pts_time:([\d.]+)", open("work/scenes.txt").read()):
    if float(x) - cuts[-1] >= 0.3: cuts.append(float(x))   # flashes and smears give twin cuts: keep the first
cap = cv2.VideoCapture(SRC); dur = cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)
cuts.append(dur)
try:
    from imgutils.detect import detect_faces, detect_person
    from PIL import Image
    YOLO = True
except ImportError:
    YOLO = False
    cc = cv2.CascadeClassifier(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "lbpcascade_animeface.xml"))
shots = []
for a, b in zip(cuts[:-1], cuts[1:]):
    faces, people = [], []
    for f in ((0.2, 0.5, 0.8) if b - a > 0.6 else (0.5,)):
        t = a + (b - a) * f
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, im = cap.read()
        if not ok: continue
        if YOLO:
            pil = Image.fromarray(cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
            for (x0, y0, x1, y1), _, sc in detect_faces(pil, conf_threshold=0.3):
                faces.append([round(t, 2), int((x0 + x1) / 2), int((y0 + y1) / 2), int(x1 - x0)])
            for (x0, y0, x1, y1), _, sc in detect_person(pil, conf_threshold=0.4):
                people.append([round(t, 2), int(x0), int(x1), round(float(sc), 2)])
        else:
            g = cv2.equalizeHist(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))
            for (x, y, w, h) in cc.detectMultiScale(g, scaleFactor=1.08, minNeighbors=4, minSize=(40, 40)):
                faces.append([round(t, 2), int(x + w / 2), int(y + h / 2), int(w)])
    shots.append({"a": round(a, 3), "b": round(b, 3), "faces": faces, "people": people})
json.dump(shots, open("work/shots.json", "w"))
print(len(shots), "shots,", sum(1 for s in shots if s["faces"]), "with faces,", sum(1 for s in shots if s["people"]), "with people", "(yolo)" if YOLO else "(cascade)")
