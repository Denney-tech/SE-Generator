"""Parses a Space Engineers ship blueprint (bp.sbc) into a normalised model for comparison and
survey. Entity IDs are replaced by stable keys, so two blueprints of the same ship compare
equal even though the game gives every block and grid a fresh ID:

  block key  (grid label, min cell)      e.g. ("main", (0, 1, 4))
  grid label "main" for the first grid; a sub-grid is labelled by the block its top part hangs
             from, e.g. "top@main(2, 1, -2)"

  python bpdump.py <bp.sbc> [--json out.json]

Model (plain dicts and lists):
  meta   {subtype, display, dlc[], environment, workshop, owner_steam, points}
  grids  [{label, name, size, header{tag: text}, pose{pos, fwd, up} (sub-grids relative to the
           main grid), blocks[], groups[(name, [cells])], conveyor_lines[], oxygen_rooms[]}]
  block  {key, type, subtype, min, fwd, up, color, eid, fields{tag: canonical xml text}}
"""

import json
import re
import sys
import xml.etree.ElementTree as ET

import numpy as np

XSI = "{http://www.w3.org/2001/XMLSchema-instance}"
TYPE = XSI + "type"
ID_RE = re.compile(r"(?<![\d.])(\d{15,19})(?![\d.])")
# fields read into the block record itself rather than into `fields`
CORE = {"SubtypeName", "EntityId", "Min", "BlockOrientation", "ColorMaskHSV"}


def _text(e):
    """Canonical text of an element: its XML with insignificant whitespace removed."""
    s = ET.tostring(e, encoding="unicode")
    s = re.sub(r'\s+xmlns:xsi="[^"]*"', "", s)
    s = re.sub(r">\s+<", "><", s).strip()
    return s


def _vec(e):
    return np.array([float(e.get(k)) for k in ("x", "y", "z")])


def load(path):
    root = ET.parse(path).getroot()
    sb = root.find(".//ShipBlueprint")
    meta = {"subtype": sb.find("Id").get("Subtype"), "display": sb.findtext("DisplayName"),
            "dlc": [d.text for d in sb.findall("DLC")], "environment": sb.findtext("EnvironmentType"),
            "workshop": sb.findtext("WorkshopId"), "owner_steam": sb.findtext("OwnerSteamId"),
            "points": sb.findtext("Points")}
    raw = list(sb.find("CubeGrids"))
    ids = {}                       # entity id -> key text
    tops = {}                      # grid index -> entity id of the block its top part hangs from
    grids = []
    for gi, g in enumerate(raw):
        ids[g.findtext("EntityId")] = "grid#%d" % gi
        for b in g.find("CubeBlocks"):
            if b.findtext("SubtypeName") and b.get(TYPE, "").endswith(("PistonTop", "MotorRotor", "MotorAdvancedRotor")):
                parent = b.findtext("ParentEntityId")
                if parent:
                    tops[gi] = parent
    # blocks by entity id, per grid, so sub-grid labels can name their parent's cell
    cell_of = {}
    for gi, g in enumerate(raw):
        for b in g.find("CubeBlocks"):
            m = b.find("Min")
            mn = tuple(int(m.get(k)) for k in "xyz") if m is not None else (0, 0, 0)
            cell_of[b.findtext("EntityId")] = (gi, mn)
    labels = {0: "main"}

    def label(gi):
        if gi in labels:
            return labels[gi]
        par = tops.get(gi)
        labels[gi] = "grid#%d" % gi        # until named: two grids whose joints each hold the other end the loop here
        if par is not None and par in cell_of:
            pg, mn = cell_of[par]
            labels[gi] = "top@%s%s" % (label(pg), str(mn).replace(" ", ""))
        return labels[gi]
    for gi in range(len(raw)):
        label(gi)
    for eid, (gi, mn) in cell_of.items():
        if eid:
            ids[eid] = "@%s%s" % (labels[gi], str(mn).replace(" ", ""))
    for gi in range(len(raw)):
        ids[raw[gi].findtext("EntityId")] = "@grid:%s" % labels[gi]

    def norm(s):
        return ID_RE.sub(lambda m: ids.get(m.group(1), "#id"), s)

    # main-grid frame for sub-grid poses
    def pose(g):
        po = g.find("PositionAndOrientation")
        return _vec(po.find("Position")), _vec(po.find("Forward")), _vec(po.find("Up"))
    p0, f0, u0 = pose(raw[0])
    R0 = np.column_stack([np.cross(f0, u0), u0, -f0])       # columns: main grid's local x, y, z in world

    for gi, g in enumerate(raw):
        p, fw, up = pose(g)
        rel = {"pos": [round(float(v), 3) for v in R0.T @ (p - p0)],
               "fwd": [round(float(v), 4) for v in R0.T @ fw], "up": [round(float(v), 4) for v in R0.T @ up]}
        header = {}
        for c in g:
            if c.tag in ("CubeBlocks", "BlockGroups", "ConveyorLines", "OxygenRooms", "EntityId",
                         "PositionAndOrientation", "DisplayName", "GridSizeEnum"):
                continue
            header[c.tag] = norm(_text(c))
        blocks = []
        for b in g.find("CubeBlocks"):
            m = b.find("Min")
            mn = tuple(int(m.get(k)) for k in "xyz") if m is not None else (0, 0, 0)
            o = b.find("BlockOrientation")
            col = b.find("ColorMaskHSV")
            rec = {"key": [labels[gi], list(mn)], "type": b.get(TYPE, "").replace("MyObjectBuilder_", ""),
                   "subtype": b.findtext("SubtypeName") or "", "min": list(mn),
                   "fwd": o.get("Forward") if o is not None else "Forward", "up": o.get("Up") if o is not None else "Up",
                   "color": [float(col.get(k)) for k in "xyz"] if col is not None else None,
                   "eid": b.findtext("EntityId"), "fields": {}}
            for c in b:
                if c.tag in CORE:
                    continue
                t = c.tag
                n = 2
                while t in rec["fields"]:            # repeated tags keep their order
                    t = "%s#%d" % (c.tag, n)
                    n += 1
                rec["fields"][t] = norm(_text(c))
            blocks.append(rec)
        groups = []
        bg = g.find("BlockGroups")
        if bg is not None:
            for grp in bg:
                cells = [[int(v.findtext(k)) for k in "XYZ"] for v in grp.find("Blocks")]
                groups.append([grp.findtext("Name"), cells])
        cl = g.find("ConveyorLines")
        orr = g.find("OxygenRooms")
        grids.append({"label": labels[gi], "name": g.findtext("DisplayName"), "size": g.findtext("GridSizeEnum"),
                      "header": header, "pose": rel, "blocks": blocks, "groups": groups,
                      "conveyor_lines": [norm(_text(c)) for c in cl] if cl is not None else None,
                      "oxygen_rooms": [norm(_text(c)) for c in orr] if orr is not None else None})
    return {"meta": meta, "grids": grids}


def main():
    a = sys.argv[1:]
    m = load(a[0])
    if "--json" in a:
        with open(a[a.index("--json") + 1], "w", encoding="utf-8") as fh:
            json.dump(m, fh, indent=1)
    print("%s: %d grids" % (m["meta"]["subtype"], len(m["grids"])))
    for g in m["grids"]:
        print("  %-28s %-6s %4d blocks, %d groups, pose %s" % (g["label"], g["size"], len(g["blocks"]), len(g["groups"]), g["pose"]["pos"]))


if __name__ == "__main__":
    main()
