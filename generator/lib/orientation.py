"""Block orientation profiles: for every block of the game (large and small grid), what each of its
six faces is for, so a rule turns a block the right way the first time.

Worked out of what the game says of each block (blockdefs.py, which keeps the profiles). Per face
(Front = the block's Forward, the game's local -z; Back, Left, Right, Top, Bottom):
  mount       share of the face the block mounts by (open < 0.6)
  sealed      whether the face holds air (the definition's pressurised faces)
  ports       conveyor ports on the face
  use         interaction detectors on the face (the model's detector_* dummies: terminal, cockpit,
              inventory, button panel, door, ladder ...): where a character uses the block from
  geometry    share of the face's area the model's surface covers within 10 % of the face
Per block:
  use_faces   the faces a character uses it from (by its detectors; the strongest signal)
  flame       a thruster's flame face (its thruster_flame dummies; it pushes the opposite way)
  seat        where a seat or bed puts the character (the 'character' dummy, per unit of half-size)
  body        the face the model leans toward (its surface centroid), for blocks that fill part of
              their cell (the bar counter's body runs along its Front)
  flags       where the signals disagree (a face its mount points leave open that no detector uses
              while another face carries the detectors, ...): the cases a rule has to decide
The owner's review (2026-09-28) found the bar counter served from its Back and the desk's chair on
its Left; both agree with this data (the bar counter has no detectors: served from its free side).
"""

import re

import numpy as np

FACES = {"Front": (2, -1), "Back": (2, 1), "Left": (0, -1), "Right": (0, 1), "Top": (1, 1), "Bottom": (1, -1)}
USE_KINDS = ("terminal", "cockpit", "inventory", "panel_button", "textpanel", "door", "ladder", "cryopod",
             "respawn", "shiptool", "block", "jukebox", "vendingmachine", "wardrobe", "backpack", "collector",
             "connector", "maintenance")


def detector_kind(name):
    n = name.lower()
    if not (n.startswith("detector") or n.startswith("dummy detector")):
        return None
    n = re.sub(r"^(dummy )?detector_", "", n)
    n = re.sub(r"[_\s.]*\d+\.?$", "", n)
    return n


def nearest_face(p, half):
    """The face a point (model frame, metres) lies nearest to, relative to the block's half-size."""
    r = np.array(p, float) / np.maximum(half, 1e-6)
    ax = int(np.argmax(np.abs(r)))
    sign = 1 if r[ax] >= 0 else -1
    for f, (a, sg) in FACES.items():
        if a == ax and sg == sign:
            return f, float(abs(r[ax]))
    return None, 0.0


def profile(key, d, mesh, mount):
    cell = 0.5 if d.get("cube_size") == "Small" else 2.5
    half = np.array(d["size"], float) * cell / 2.0
    off = np.array(d.get("model_offset", [0, 0, 0]), float)
    faces = {f: {"mount": mount.get(f), "sealed": False, "ports": 0, "use": [], "geometry": 0.0} for f in FACES}
    for c in (d.get("pressurized") or {}).values():
        for local in c.get("always", []):
            f = {"Forward": "Front", "Backward": "Back", "Up": "Top", "Down": "Bottom"}.get(local, local)
            if f in faces:
                faces[f]["sealed"] = True
    for p in d.get("conveyor_ports") or []:
        f = {"Forward": "Front", "Backward": "Back", "Up": "Top", "Down": "Bottom"}.get(p["dir"], p["dir"])
        if f in faces:
            faces[f]["ports"] += 1
    flame, seat, dets = [], None, []
    for du in d.get("dummies") or []:
        n, pos = du.get("name", ""), np.array(du.get("pos", [0, 0, 0]), float)
        if n.lower().startswith("thruster_flame"):
            flame.append(nearest_face(pos, half)[0])
        elif n.lower() == "character":
            seat = [round(float(v), 2) for v in pos / np.maximum(half, 1e-6)]
        kind = detector_kind(n)
        if kind and any(kind.startswith(u) for u in USE_KINDS):
            f, depth = nearest_face(pos, half)
            if f and depth >= 0.7:                  # on a face: used from beside that face
                faces[f]["use"].append(kind)
                dets.append((f, kind))
            elif f:                                 # deep in the cell: used from the block's own free space
                dets.append(("inside", kind))
    body = None
    if mesh and mesh.get("tris"):
        t = np.array(mesh["tris"], float).reshape(-1, 3, 3)
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        cen = (a + b + c) / 3.0 + off
        for f, (ax, sg) in FACES.items():
            near = np.abs(cen[:, ax] - sg * half[ax]) < 0.1 * 2 * half[ax]
            face_area = np.prod([2 * half[i] for i in range(3) if i != ax])
            faces[f]["geometry"] = round(min(1.0, float(area[near].sum() / max(face_area, 1e-9)) / 2.0), 2)
        if area.sum() > 0:
            centroid = (cen * area[:, None]).sum(0) / area.sum()
            f, lean = nearest_face(centroid, half)
            body = f if lean > 0.25 else None
    use_faces = sorted({f for f, k in dets if f != "inside"}, key=list(FACES).index)
    inside = sorted({k for f, k in dets if f == "inside"})
    flags = []
    open_ = [f for f in ("Front", "Back", "Left", "Right") if (faces[f]["mount"] is not None and faces[f]["mount"] < 0.6)]
    if use_faces and open_ and not set(use_faces) & set(open_):
        flags.append("used from %s but its mount points leave %s open" % ("/".join(use_faces), "/".join(open_)))
    elif use_faces and open_ and set(open_) - set(use_faces) - {"Top", "Bottom"} and len(open_) < 4:
        flags.append("mount points leave %s open; its detectors are on %s" % ("/".join(open_), "/".join(use_faces)))
    if body and body in use_faces:
        flags.append("its body leans to its use face %s" % body)
    if inside and not use_faces:
        flags.append("used from inside its own cell (%s): stand in its free space" % "/".join(inside))
    return {"grid": d.get("cube_size", "Large"), "size": d["size"], "faces": faces, "use_faces": use_faces,
            "use_inside": inside,
            "flame": max(set(flame), key=flame.count) if flame else None, "seat": seat, "body": body, "flags": flags}


def profiles(defs, meshes, mount):
    """{block: its profile} of every block (blockdefs.orientation keeps them)."""
    return {k: profile(k, d, meshes.get(k), mount(k)) for k, d in sorted(defs.items())}
