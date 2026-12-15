"""Shared loading for every anime-shorts script: defaults.json < project.json < clip JSON.
Flat legacy keys in a clip (pad, gap_min, keep, xfade, upscale, layout, uniq, grade, variants, show_words) still win."""
import copy, json, os

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJ = os.environ.get("PROJ", os.getcwd())


def _merge(a, b):
    out = copy.deepcopy(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def base():
    d = json.load(open(os.path.join(SKILL, "defaults.json")))
    pj = os.path.join(PROJ, "project.json")
    return _merge(d, json.load(open(pj))) if os.path.exists(pj) else d


def load_clip(path):
    """The clip with every default filled in; flat cut keys (pad, gap_min, keep, xfade) mirror cuts.*."""
    c = _merge(base(), json.load(open(path)))
    for k in ("pad", "gap_min", "keep", "xfade", "min_gap", "snap_reach"):
        c.setdefault(k, c["cuts"][k])
    return c


def save_clip(path, c):
    """Write back only what the clip file had plus pieces (defaults stay out of clip files)."""
    raw = json.load(open(path)) if os.path.exists(path) else {}
    raw["pieces"] = c["pieces"]
    json.dump(raw, open(path, "w"), ensure_ascii=False, indent=1)
