import json, sys
a, b = float(sys.argv[1]), float(sys.argv[2])
for s in json.load(open('src/ep_asr.json')):
    ws = [w for w in s['w'] if a <= w[0] < b]
    if ws: print(f"[{ws[0][0]:.2f}-{ws[-1][1]:.2f}] " + " ".join(f"{w[2].strip()}@{w[0]:.2f}" for w in ws))
