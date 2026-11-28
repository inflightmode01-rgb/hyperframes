#!/usr/bin/env python3
"""Dating POV edit — gag layer as a HyperFrames project over work/base.mp4.
Usage: overlay.py edit.json        (after cut.py; writes hf/ and prints the render command)

Gags live in edit.json under "gags"; times are SOURCE times ({"src": "v2", "t": 20.9}) and are mapped
through work/map.json, so re-cutting never breaks them. "at": "end" pins a gag to the freeze at the
end of the piece that contains t. Kinds:
  title   {text, sub, dur}                    hook title at 0 s (a promise, never a cold open)
  meter   {label, keys: [{src,t,val,note}]}   running "chances" bar: the retention thread of the story
  label   {src,t,dur,text,x,y,rot,tone}       sticker chip (tone: white | yellow | red | green | dark)
  stamp   {src,t,dur,text,tone,rot}           big slammed stamp across the middle
  circle  {src,t,dur,sx,sy,rx,ry,text}        hand-drawn red ring around a thing in SOURCE pixels (+ tag)
  count   {src,t,dur,text}                    big "x2"/"x3" next to the caption
  emoji   {src,t,dur,text,x,y,size}           a lone emoji reaction (censor, shock)
  card    {src,t,dur,text,sub}                time-jump card ("чуть позже") over a black fade
Captions: from map.json words, 1-3 words, he = yellow, she = white, black outline, never during speed-ups.
"""
import json, os, shutil, sys, html
P = os.getcwd(); E = json.load(open(sys.argv[1])); M = json.load(open(f"{P}/work/map.json"))
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, T = M["W"], M["H"], M["total"]
CAP_Y = E.get("caption_y", 1290)

def piece_of(src, t):
    best = None
    for p in M["pieces"]:
        if p["src"] == src and p["a"] - 0.02 <= t <= p["b"] + 0.02:
            best = p; break
    if not best: raise SystemExit(f"gag time {src} {t} is not inside any piece")
    return best
def out_t(src, t, at=None):
    p = piece_of(src, t)
    if at == "end": return p["out"] + (p["b"] - p["a"]) / p["speed"]
    return p["out"] + (min(max(t, p["a"]), p["b"]) - p["a"]) / p["speed"]
def out_xy(src, t, sx, sy):
    p = piece_of(src, t); return (sx - p["x0"]) * p["scale"], (sy - p["y0"]) * p["scale"]

# ---------- captions ----------
ws = M["words"]; groups = []; cur = []
def flush():
    if cur: groups.append(list(cur)); cur.clear()
for w in ws:
    if cur:
        last = cur[-1]; txt = " ".join(x["c"] for x in cur + [w])
        if (w["who"] != last["who"] or w["t"] - last["e"] > 0.35 or len(cur) >= 3 or len(txt) > 17
                or last["w"].rstrip()[-1:] in ".?!,"):
            flush()
    cur.append(w)
flush()
# a group that would flash by (< 0.4 s before the next) joins the next one of the same speaker
k = 0
while k < len(groups) - 1:
    a_, b_ = groups[k], groups[k + 1]
    if (b_[0]["t"] - a_[0]["t"] < 0.4 and a_[0]["who"] == b_[0]["who"]
            and len(" ".join(x["c"] for x in a_ + b_)) <= 22 and len(a_) + len(b_) <= 4):
        groups[k] = a_ + b_; del groups[k + 1]
    else: k += 1
caps = []
for k, g in enumerate(groups):
    t0 = g[0]["t"]; nxt = groups[k + 1][0]["t"] if k + 1 < len(groups) else T
    t1 = min(nxt, g[-1]["e"] + 0.5, T - 0.01)
    if t1 - t0 < 0.25: t1 = min(nxt, t0 + 0.25)
    caps.append((round(t0, 3), round(t1, 3), " ".join(x["c"] for x in g), g[0]["who"]))

# ---------- gags ----------
els, tw = [], []
def T_(g): return round(out_t(g["src"], g["t"], g.get("at")), 3)
TONES = {"white": ("#FFFFFF", "#111"), "yellow": ("#FFD60A", "#111"), "red": ("#FF3B30", "#fff"),
         "green": ("#34C759", "#fff"), "dark": ("rgba(12,12,14,.86)", "#fff")}
gid = 0
for g in E.get("gags", []):
    gid += 1; i = f"g{gid}"; k = g["kind"]
    if k == "title":
        els.append(f'<div id="{i}" class="title"><div class="t1">{html.escape(g["text"])}</div>'
                   + (f'<div class="t2">{html.escape(g["sub"])}</div>' if g.get("sub") else "") + "</div>")
        d = g.get("dur", 3.2)
        tw += [f'tl.fromTo("#{i}",{{opacity:0,y:-30,scale:.92}},{{opacity:1,y:0,scale:1,duration:.35,ease:"back.out(2)"}},0.05);',
               f'tl.to("#{i}",{{opacity:0,y:-20,duration:.25,ease:"power2.in"}},{d - 0.25:.3f});']
    elif k == "meter":
        keys = sorted(g["keys"], key=lambda x: out_t(x["src"], x["t"], x.get("at")))
        t_in = round(out_t(keys[0]["src"], keys[0]["t"], keys[0].get("at")), 3)
        els.append(f'<div id="mt" class="meter"><div class="ml">{html.escape(g.get("label", "ШАНСЫ"))}</div>'
                   '<div class="mbar"><div id="mf" class="mfill"></div></div><div id="mv" class="mval">0%</div></div>'
                   '<div id="mn" class="mnote"></div>')
        tw.append(f'tl.fromTo("#mt",{{opacity:0,y:-24}},{{opacity:1,y:0,duration:.35,ease:"back.out(2)"}},{max(0, t_in - 0.3):.3f});')
        prev = 0
        for n, kk in enumerate(keys):
            t = round(out_t(kk["src"], kk["t"], kk.get("at")), 3); v = kk["val"]
            col = "#FF3B30" if v < 30 else "#FFD60A" if v < 65 else "#34C759"
            tw.append(f'tl.fromTo(meter,{{v:{prev}}},{{v:{v},duration:.6,ease:"power3.out",onUpdate:mu{",immediateRender:false" if n else ""}}},{t:.3f});')
            tw.append(f'tl.to("#mf",{{backgroundColor:"{col}",duration:.3}},{t:.3f});')
            tw.append(f'tl.to("#mt",{{scale:1.08,duration:.12,yoyo:true,repeat:1,ease:"power2.out"}},{t:.3f});')
            if kk.get("note"):
                nid = f"mn{n}"
                els.append(f'<div id="{nid}" class="mnote {"up" if v >= prev else "dn"}">{html.escape(kk["note"])}</div>')
                tw += [f'tl.fromTo("#{nid}",{{opacity:0,y:10,scale:.8}},{{opacity:1,y:0,scale:1,duration:.25,ease:"back.out(2.5)"}},{t:.3f});',
                       f'tl.to("#{nid}",{{opacity:0,duration:.2}},{t + 1.4:.3f});']
            prev = v
    elif k in ("label", "stamp", "count", "emoji", "circle", "card"):
        t = T_(g); d = g.get("dur", 1.4); te = min(t + d, T - 0.02)
        if k == "label":
            bg, fg = TONES[g.get("tone", "white")]
            st = f'left:{g.get("x", 540)}px;top:{g.get("y", 640)}px;background:{bg};color:{fg};--r:{g.get("rot", -3)}deg'
            els.append(f'<div id="{i}" class="lab" style="{st}">{html.escape(g["text"])}</div>')
            tw += [f'tl.fromTo("#{i}",{{opacity:0,scale:.4,rotation:{g.get("rot", -3) - 8}}},{{opacity:1,scale:1,rotation:{g.get("rot", -3)},duration:.32,ease:"back.out(2.6)"}},{t:.3f});',
                   f'tl.to("#{i}",{{opacity:0,scale:.9,duration:.18,ease:"power2.in"}},{te - 0.18:.3f});']
        elif k == "stamp":
            col = TONES[g.get("tone", "red")][0]
            els.append(f'<div id="{i}" class="stamp" style="top:{g.get("y", 700)}px"><b style="color:{col};border-color:{col}">{html.escape(g["text"])}</b></div>')
            tw += [f'tl.fromTo("#{i}",{{opacity:0,scale:2.4,rotation:{g.get("rot", -8)}}},{{opacity:1,scale:1,rotation:{g.get("rot", -8)},duration:.22,ease:"power4.in"}},{t:.3f});',
                   f'tl.fromTo("#{i}",{{x:0}},{{x:6,duration:.04,yoyo:true,repeat:3}},{t + 0.22:.3f});',
                   f'tl.to("#{i}",{{opacity:0,duration:.18}},{te - 0.18:.3f});']
        elif k == "count":
            els.append(f'<div id="{i}" class="count" style="top:{CAP_Y - 190}px">{html.escape(g["text"])}</div>')
            tw += [f'tl.fromTo("#{i}",{{opacity:0,scale:.3,rotation:-14}},{{opacity:1,scale:1,rotation:-8,duration:.26,ease:"back.out(3)"}},{t:.3f});',
                   f'tl.to("#{i}",{{opacity:0,duration:.15}},{te - 0.15:.3f});']
        elif k == "emoji":
            els.append(f'<div id="{i}" class="emo" style="left:{g.get("x", 540)}px;top:{g.get("y", CAP_Y)}px;font-size:{g.get("size", 150)}px">{g["text"]}</div>')
            tw += [f'tl.fromTo("#{i}",{{opacity:0,scale:.2}},{{opacity:1,scale:1,duration:.22,ease:"back.out(3)"}},{t:.3f});',
                   f'tl.to("#{i}",{{opacity:0,scale:.8,duration:.15}},{te - 0.15:.3f});']
        elif k == "circle":
            x, y = out_xy(g["src"], g["t"], g["sx"], g["sy"]); p = piece_of(g["src"], g["t"])
            rx, ry = g.get("rx", 60) * p["scale"], g.get("ry", 80) * p["scale"]
            path = (f"M {x + rx:.0f} {y:.0f} C {x + rx:.0f} {y - ry * 1.1:.0f}, {x - rx * 1.05:.0f} {y - ry * 1.05:.0f}, {x - rx:.0f} {y:.0f} "
                    f"C {x - rx * 0.95:.0f} {y + ry * 1.1:.0f}, {x + rx * 1.1:.0f} {y + ry:.0f}, {x + rx * 1.06:.0f} {y - ry * 0.25:.0f}")
            els.append(f'<svg id="{i}" class="ring" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><path id="{i}p" d="{path}" pathLength="1"/></svg>')
            tw += [f'tl.fromTo("#{i}",{{opacity:0}},{{opacity:1,duration:.01}},{t:.3f});',
                   f'tl.fromTo("#{i}p",{{strokeDashoffset:1}},{{strokeDashoffset:0,duration:.35,ease:"power2.out"}},{t:.3f});',
                   f'tl.to("#{i}",{{opacity:0,duration:.15}},{te - 0.15:.3f});']
            if g.get("text"):
                ty = max(420, y - ry - 120)
                els.append(f'<div id="{i}t" class="lab" style="left:{min(max(x, 260), W - 260):.0f}px;top:{ty:.0f}px;background:#FF3B30;color:#fff;--r:-4deg">{html.escape(g["text"])}</div>')
                tw += [f'tl.fromTo("#{i}t",{{opacity:0,scale:.4}},{{opacity:1,scale:1,duration:.3,ease:"back.out(2.6)"}},{t + 0.2:.3f});',
                       f'tl.to("#{i}t",{{opacity:0,duration:.15}},{te - 0.15:.3f});']
        elif k == "card":
            els.append(f'<div id="{i}" class="card"><div class="c1">{html.escape(g["text"])}</div>'
                       + (f'<div class="c2">{html.escape(g["sub"])}</div>' if g.get("sub") else "") + "</div>")
            tw += [f'tl.fromTo("#{i}",{{opacity:0,y:20}},{{opacity:1,y:0,duration:.3,ease:"power3.out"}},{t:.3f});',
                   f'tl.to("#{i}",{{opacity:0,y:-14,duration:.25,ease:"power2.in"}},{te - 0.25:.3f});']

for n, (t0, t1, txt, who) in enumerate(caps):
    els.append(f'<div id="c{n}" class="cap {who}">{html.escape(txt)}</div>')
    tw += [f'tl.fromTo("#c{n}",{{opacity:0,scale:.82}},{{opacity:1,scale:1,duration:.09,ease:"back.out(2)"}},{t0:.3f});',
           f'tl.to("#c{n}",{{opacity:0,duration:.01}},{t1:.3f});']

# ---------- project ----------
hf = f"{P}/hf"; os.makedirs(f"{hf}/assets/fonts", exist_ok=True)
shutil.copy(f"{P}/work/base.mp4", f"{hf}/assets/base.mp4")
for f in os.listdir(f"{SK}/assets/fonts"):
    if f.endswith((".woff2", ".ttf")): shutil.copy(f"{SK}/assets/fonts/{f}", f"{hf}/assets/fonts/{f}")
if not os.path.exists(f"{hf}/assets/fonts/NotoColorEmoji.ttf"):   # system emoji font (fonts-noto-color-emoji)
    shutil.copy("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", f"{hf}/assets/fonts/NotoColorEmoji.ttf")
shutil.copy(f"{SK}/assets/gsap.min.js", f"{hf}/assets/gsap.min.js")
ff = "".join(f"@font-face{{font-family:'Mont';font-weight:{w};src:url('assets/fonts/montserrat-{s}-{w}-normal.woff2') format('woff2');unicode-range:{r}}}\n"
             for w in (800, 900) for s, r in (("latin", "U+0000-024F,U+2000-206F,U+2190-21FF"), ("cyrillic", "U+0400-045F,U+0490-0491,U+04B0-04B1,U+2116")))
ff += "@font-face{font-family:'Emo';src:url('assets/fonts/NotoColorEmoji.ttf') format('truetype')}\n"
# page css (index.html only). A scene template rewrites html/body/#root to its own root, so a black page
# background there would paint over the footage: the scene gets only the gag classes and a transparent root.
page_css = ff + f"""
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:{W}px; height:{H}px; overflow:hidden; background:#000; }}
#root {{ position:relative; width:{W}px; height:{H}px; overflow:hidden; }}
#base {{ position:absolute; left:0; top:0; width:{W}px; height:{H}px; object-fit:cover; z-index:1; }}
#gags {{ position:absolute; inset:0; z-index:5; pointer-events:none; }}
"""
css = ff + f"""
#root {{ position:absolute; inset:0; background:transparent; font-family:'Mont','Emo',sans-serif; }}
.title {{ position:absolute; left:60px; right:60px; top:330px; text-align:center; opacity:0; }}
.title .t1 {{ display:inline-block; background:#fff; color:#111; font-weight:900; font-size:62px; line-height:1.1; padding:18px 30px; border-radius:22px; box-shadow:0 14px 40px rgba(0,0,0,.45); }}
.title .t2 {{ margin-top:16px; display:inline-block; background:#FFD60A; color:#111; font-weight:900; font-size:44px; padding:10px 24px; border-radius:16px; transform:rotate(-2deg); }}
.meter {{ position:absolute; left:250px; width:580px; top:236px; height:86px; display:flex; align-items:center; gap:18px; padding:0 22px; background:rgba(12,12,14,.78); border:3px solid rgba(255,255,255,.18); border-radius:44px; opacity:0; }}
.ml {{ color:#fff; font-weight:900; font-size:30px; letter-spacing:.06em; }}
.mbar {{ flex:1; height:24px; border-radius:12px; background:rgba(255,255,255,.16); overflow:hidden; }}
.mfill {{ width:100%; height:100%; border-radius:12px; background:#FF3B30; transform-origin:0 50%; transform:scaleX(0); }}
.mval {{ width:112px; text-align:right; color:#fff; font-weight:900; font-size:40px; }}
.mnote {{ position:absolute; left:540px; top:338px; transform:translateX(-50%); font-weight:900; font-size:40px; padding:8px 20px; border-radius:14px; opacity:0; white-space:nowrap; }}
.mnote.up {{ background:#34C759; color:#fff; }} .mnote.dn {{ background:#FF3B30; color:#fff; }}
.lab {{ position:absolute; transform:translate(-50%,-50%) rotate(var(--r)); font-weight:900; font-size:52px; line-height:1.1; padding:16px 28px; border-radius:20px; white-space:nowrap; box-shadow:0 12px 34px rgba(0,0,0,.5); opacity:0; }}
.stamp {{ position:absolute; left:0; right:0; text-align:center; opacity:0; }}
.stamp b {{ display:inline-block; font-weight:900; font-size:120px; line-height:1; padding:14px 40px; border:10px solid; border-radius:26px; background:rgba(10,10,12,.62); }}
.count {{ position:absolute; left:770px; font-weight:900; font-size:130px; color:#FFD60A; -webkit-text-stroke:10px #000; paint-order:stroke fill; opacity:0; }}
.emo {{ position:absolute; transform:translate(-50%,-50%); font-family:'Emo'; line-height:1; opacity:0; }}
.ring {{ position:absolute; left:0; top:0; opacity:0; }}
.ring path {{ fill:none; stroke:#FF3B30; stroke-width:12; stroke-linecap:round; stroke-dasharray:1; filter:drop-shadow(0 4px 8px rgba(0,0,0,.5)); }}
.card {{ position:absolute; left:0; right:0; top:820px; text-align:center; opacity:0; }}
.card .c1 {{ color:#fff; font-weight:900; font-size:84px; }}
.card .c2 {{ margin-top:14px; color:#FFD60A; font-weight:800; font-size:44px; }}
.cap {{ position:absolute; left:40px; right:40px; top:{CAP_Y}px; text-align:center; font-weight:900; font-size:80px; line-height:1.05; text-transform:uppercase;
       -webkit-text-stroke:12px #000; paint-order:stroke fill; text-shadow:0 6px 18px rgba(0,0,0,.6); opacity:0; }}
.cap.he {{ color:#FFD60A; }} .cap.she {{ color:#FFFFFF; }}
"""
gags_html = f"""<template>
  <style>{css}</style>
  <div id="root" data-composition-id="gags" data-width="{W}" data-height="{H}">
    {chr(10).join('    ' + e for e in els)}
  </div>
  <script>
    (function () {{
      const tl = gsap.timeline({{ paused: true }});
      const meter = {{ v: 0 }};
      const mu = () => {{ const f = document.getElementById("mf"), v = document.getElementById("mv");
        if (f) f.style.transform = "scaleX(" + (meter.v / 100) + ")"; if (v) v.textContent = Math.round(meter.v) + "%"; }};
      {chr(10).join('      ' + x for x in tw)}
      window.__timelines["gags"] = tl;
    }})();
  </script>
</template>
"""
os.makedirs(f"{hf}/compositions", exist_ok=True)
open(f"{hf}/compositions/gags.html", "w").write(gags_html)
index = f"""<!doctype html>
<html lang="ru">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <script src="assets/gsap.min.js"></script>
    <style>{page_css}</style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{T}" data-width="{W}" data-height="{H}">
      <video id="base" class="clip" src="assets/base.mp4" data-start="0" data-duration="{T}" data-track-index="0" playsinline data-has-audio="true"></video>
      <div id="gags" data-composition-id="gags" data-composition-src="compositions/gags.html" data-start="0" data-duration="{T}" data-track-index="1" data-track-kind="graphics" data-width="{W}" data-height="{H}"></div>
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});
      tl.to({{}}, {{ duration: {T} }}, 0);
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
"""
open(f"{hf}/index.html", "w").write(index)
json.dump({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json", "paths": {"assets": "assets"}},
          open(f"{hf}/hyperframes.json", "w"), indent=1)
print(f"hf/: {len(caps)} caption groups, {gid} gags, {T:.2f}s")
