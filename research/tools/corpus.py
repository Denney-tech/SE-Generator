"""The reference corpus: every blueprint the owner subscribes to on the Steam Workshop.

  python research/tools/corpus.py list            the corpus (id, name, grids, blocks)
  python research/tools/corpus.py survey          writes research/corpus/survey.json and research/corpus-survey.md

Blueprints are read in place from Steam's workshop folder (bp.sbc, or the bp.sbc inside a legacy .bin
archive, extracted to build/corpus/, which git ignores). They are other creators' work: the corpus
files are never committed, only this survey of them.
"""

import collections
import colorsys
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
WORKSHOP = r"C:\Program Files (x86)\Steam\steamapps\workshop\content\244850"
CACHE = os.path.join(ROOT, "build", "corpus")
XSI = "{http://www.w3.org/2001/XMLSchema-instance}type"


def blueprints():
    """[(workshop id, path to bp.sbc)]"""
    out = []
    for d in sorted(os.listdir(WORKSHOP)):
        p = os.path.join(WORKSHOP, d)
        files = os.listdir(p)
        bp = [f for f in files if f.lower() == "bp.sbc"]
        if bp:
            out.append((d, os.path.join(p, bp[0])))
            continue
        for f in files:
            if f.endswith("_legacy.bin"):
                try:
                    z = zipfile.ZipFile(os.path.join(p, f))
                except zipfile.BadZipFile:
                    continue
                names = [n for n in z.namelist() if n.lower().endswith("bp.sbc")]
                if names:
                    dest = os.path.join(CACHE, d)
                    os.makedirs(dest, exist_ok=True)
                    target = os.path.join(dest, "bp.sbc")
                    if not os.path.exists(target):
                        with open(target, "wb") as fh:
                            fh.write(z.read(names[0]))
                    out.append((d, target))
    return out


def parse(path):
    """{name, grids: [{size, static, name, blocks: [(type, subtype, min, fwd, up, color)]}]}"""
    root = ET.parse(path).getroot()
    sb = root.find(".//ShipBlueprint")
    name = sb.find("Id").get("Subtype") if sb is not None and sb.find("Id") is not None else os.path.basename(os.path.dirname(path))
    author = sb.findtext("DisplayName") if sb is not None else ""
    grids = []
    for g in root.iter("CubeGrid"):
        blocks = []
        cb = g.find("CubeBlocks")
        for b in (cb if cb is not None else []):
            t = b.get(XSI, "MyObjectBuilder_CubeBlock").replace("MyObjectBuilder_", "")
            st = b.findtext("SubtypeName") or ""
            mn = b.find("Min")
            m = tuple(int(float(mn.get(k, 0))) for k in "xyz") if mn is not None else (0, 0, 0)
            o = b.find("BlockOrientation")
            f, u = (o.get("Forward", "Forward"), o.get("Up", "Up")) if o is not None else ("Forward", "Up")
            c = b.find("ColorMaskHSV")
            col = tuple(round(float(c.get(k, 0)), 3) for k in "xyz") if c is not None else None
            blocks.append((t, st, m, f, u, col))
        grids.append({"size": g.findtext("GridSizeEnum") or "Large", "static": g.findtext("IsStatic") == "true",
                      "name": g.findtext("DisplayName"), "blocks": blocks})
    return {"name": name, "author": author, "grids": grids}


def hsv_to_hex(c):
    h, s, v = c[0], min(max(c[1] + 0.8, 0), 1), min(max(c[2] + 0.45, 0), 1)
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


WHEELS = ("MotorSuspension",)
SUBGRID_JOINTS = {"MotorStator": "rotor", "MotorAdvancedStator": "advanced rotor", "ExtendedPistonBase": "piston",
                  "PistonBase": "piston", "MotorSuspension": "wheel", "ShipConnector": "connector"}


def classify(bp, cat):
    """A first guess at the blueprint's class from its blocks."""
    main = max(bp["grids"], key=lambda g: len(g["blocks"]))
    types = collections.Counter(b[0] for g in bp["grids"] for b in g["blocks"])
    thrust = types.get("Thrust", 0)
    wheels = types.get("MotorSuspension", 0)
    if main["static"] or (thrust == 0 and wheels == 0 and types.get("LandingGear", 0) == 0):
        kind = "station or base"
    elif wheels >= 3:
        kind = "wheeled vehicle"
    else:
        kind = "ship"
    n = sum(len(g["blocks"]) for g in bp["grids"])
    size = "small grid" if main["size"] == "Small" else "large grid"
    scale = "tiny" if n < 100 else "small" if n < 500 else "medium" if n < 2000 else "large" if n < 8000 else "huge"
    return kind, size, scale


def survey():
    cat = json.load(open(os.path.join(ROOT, "reference", "block_catalogue.json"), encoding="utf-8"))
    rows, usage, fam_use, theme_use, unknown = [], collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    pose_use = collections.Counter()
    for wid, path in blueprints():
        try:
            bp = parse(path)
        except ET.ParseError as e:
            print("unreadable %s: %s" % (wid, e), file=sys.stderr)
            continue
        kind, size, scale = classify(bp, cat)
        types = collections.Counter()
        colours = collections.Counter()
        joints = collections.Counter()
        fams = collections.Counter()
        mins, maxs = [10 ** 9] * 3, [-10 ** 9] * 3
        main = max(bp["grids"], key=lambda g: len(g["blocks"]))
        for g in bp["grids"]:
            for t, st, m, f, u, col in g["blocks"]:
                key = "%s/%s" % (t, st)
                usage[key] += 1
                types[t] += 1
                if col is not None:
                    colours[col] += 1
                if t in SUBGRID_JOINTS:
                    joints[SUBGRID_JOINTS[t]] += 1
                e = cat.get(key)
                if e is None:
                    unknown[key] += 1
                else:
                    fams[e["family"]] += 1
                    fam_use[e["family"]] += 1
                    for th in e["themes"]:
                        theme_use[th] += 1
                    pose_use[(key, f, u)] += 1
            if g is main:
                for t, st, m, f, u, col in g["blocks"]:
                    mins = [min(a, b) for a, b in zip(mins, m)]
                    maxs = [max(a, b) for a, b in zip(maxs, m)]
        n = sum(len(g["blocks"]) for g in bp["grids"])
        rows.append({"id": wid, "name": bp["name"], "author": bp["author"], "class": kind, "grid": size, "scale": scale, "blocks": n,
                     "grids": len(bp["grids"]), "small_grids": sum(1 for g in bp["grids"] if g["size"] == "Small"),
                     "dims": [b - a + 1 for a, b in zip(mins, maxs)], "joints": dict(joints),
                     "palette": [[hsv_to_hex(c), k] for c, k in colours.most_common(6)],
                     "families": dict(fams.most_common(8)),
                     "modded_blocks": sum(1 for g in bp["grids"] for b in g["blocks"] if "%s/%s" % (b[0], b[1]) not in cat)})
    out = {"blueprints": rows, "block_usage": usage.most_common(), "families": fam_use.most_common(),
           "themes": theme_use.most_common(), "unknown_blocks": unknown.most_common(),
           "poses": [[k[0], k[1], k[2], v] for k, v in pose_use.most_common()]}
    os.makedirs(os.path.join(ROOT, "research", "corpus"), exist_ok=True)
    json.dump(out, open(os.path.join(ROOT, "research", "corpus", "survey.json"), "w", encoding="utf-8"), indent=0)
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "list":
        for wid, path in blueprints():
            print(wid, path)
    elif cmd == "survey":
        out = survey()
        for r in sorted(out["blueprints"], key=lambda r: (r["class"], r["grid"], r["blocks"])):
            print("%-11s %-40.40s %-16s %-10s %-6s %6d blocks %2d grids (%d small) dims %s joints %s modded %d" % (
                r["id"], r["name"], r["class"], r["grid"], r["scale"], r["blocks"], r["grids"], r["small_grids"],
                "x".join(map(str, r["dims"])), r["joints"], r["modded_blocks"]))
