"""The extra sample: popular, recently updated Workshop blueprints, downloaded without subscribing.

  python research/tools/sample.py pick [--n 50]     candidates -> research/corpus/sample.json (the pick and why)
  python research/tools/sample.py fetch             download the picks (no subscription) into build/sample/<id>/

Candidates come from Workshop searches through the steam-workshop MCP's worker (~/Projects/Steam-Workshop-MCP):
trending over the past year, most subscribed and recently updated, over all blueprints and per class tag
(ship, base, rover) and grid size, plus text searches for stations. Details (tags, subscriptions, update time, creator) come from
the keyless Web API. A pick is:
  - a blueprint, updated in the last 18 months, not in the subscribed corpus, needing no other Workshop items
    (modded blocks would read as unknown)
  - chosen by subscriptions (at least MIN_SUBS) within quotas per class and grid size (QUOTAS), at most two
    per creator, so the sample varies in source and class
Downloads without a subscription aren't kept updated and Steam may clean them up, so each blueprint is copied
to build/sample/<id>/bp.sbc (git ignores build/). Only the list (titles, tags, counts) is committed: the
blueprints are other creators' work.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
MCP = os.path.join(os.path.expanduser("~"), "Projects", "Steam-Workshop-MCP")
MCP_PY = os.path.join(MCP, ".venv", "Scripts", "python.exe")
WORKSHOP = r"C:\Program Files (x86)\Steam\steamapps\workshop\content\244850"
OUT = os.path.join(ROOT, "build", "sample")
LIST = os.path.join(ROOT, "research", "corpus", "sample.json")
SURVEY = os.path.join(ROOT, "research", "corpus", "survey.json")
RECENT = 18 * 30 * 86400
# (class tag, grid tag): how many of the sample; any grid when None
# The Workshop has no station tag: stations are tagged base (so are some ships), so a station is found by its
# tag or its title (STATION_WORDS)
QUOTAS = [("ship", "large_grid", 12), ("ship", "small_grid", 9), ("station", None, 12),
          ("rover", "large_grid", 5), ("rover", "small_grid", 5), (None, None, 7)]
STATION_WORDS = ("station", "outpost", "platform", "hub", "colony", "shipyard", "refinery", "starbase", "bastion",
                 "habitat", "stronghold", "fortress")
MIN_SUBS = 300                     # popular: fewer current subscribers than this never fills a quota
# not designs (a door mechanism, a single part): left out, with the reason kept in sample.json
NOT_DESIGNS = {"3565984622": "a silo iris door mechanism, not a design"}
MARK = "@@STEAM_WORKER_RESULT@@"


def worker(req, timeout=180):
    p = subprocess.run([MCP_PY, "-m", "steam_workshop_mcp.worker", json.dumps(req)], cwd=MCP, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=timeout)
    for line in p.stdout.splitlines():
        if line.startswith(MARK):
            r = json.loads(line[len(MARK):])
            if not r.get("ok"):
                raise RuntimeError(r.get("error"))
            return r["result"]
    raise RuntimeError("no worker result: " + (p.stderr or p.stdout)[-500:])


def details(ids):
    sys.path.insert(0, MCP)
    from steam_workshop_mcp import webapi
    out = {}
    ids = list(ids)
    for i in range(0, len(ids), 100):
        out.update(webapi.get_details(ids[i:i + 100]))
    return out


def candidates():
    ids = set()
    searches = []
    for tags in (["blueprint"], ["blueprint", "station"], ["blueprint", "base"], ["blueprint", "rover"],
                 ["blueprint", "ship", "large_grid"], ["blueprint", "ship", "small_grid"]):
        for sort, pages in (("trend", 2), ("subscriptions", 1), ("updated", 1)):
            for page in range(1, pages + 1):
                searches.append({"op": "search", "query": "", "tags": tags, "sort": sort, "page": page, "trend_days": 365})
    for q in ("station", "space station", "outpost", "base", "platform", "shipyard", "colony"):
        for sort in ("trend", "subscriptions"):
            searches.append({"op": "search", "query": q, "tags": ["blueprint"], "sort": sort, "page": 1, "trend_days": 365})
    for s in searches:
        try:
            r = worker(s)
        except Exception as e:           # noqa: BLE001 - one failed search is reported, not fatal
            print("search failed %s: %s" % (s, e), file=sys.stderr)
            continue
        ids |= {it["item_id"] for it in r["items"]}
        print("%-40s %-13s p%d: %d items (pool %d)" % (",".join(s["tags"]) + (" '%s'" % s["query"] if s["query"] else ""),
                                                        s["sort"], s["page"], len(r["items"]), len(ids)))
    return ids


def klass(tags, title=""):
    t = (title or "").lower()
    if any(w in t for w in STATION_WORDS) or ("base" in tags and "ship" not in tags and "rover" not in tags):
        return "station"
    for c in ("rover", "ship"):
        if c in tags:
            return c
    return "station" if "base" in tags else None


def pick(n):
    corpus = {b["id"] for b in json.load(open(SURVEY, encoding="utf-8"))["blueprints"]}
    pool = candidates()
    det = details(pool)
    now = time.time()
    ok = []
    for i, d in det.items():
        if "error" in d or d.get("banned") or i in corpus or i in NOT_DESIGNS or "blueprint" not in d["tags"]:
            continue
        if now - (d.get("time_updated") or 0) > RECENT:
            continue
        ok.append(d)
    ok.sort(key=lambda d: -(d.get("subscriptions") or 0))
    # items that need other Workshop items (mods) are left out; ask Steam in batches
    need = {}
    for i in range(0, len(ok), 25):
        batch = [d["item_id"] for d in ok[i:i + 25]]
        try:
            need.update(worker({"op": "dependencies", "item_ids": batch}))      # {id: [required item ids]}
        except Exception as e:           # noqa: BLE001
            print("dependencies failed: %s" % e, file=sys.stderr)
    ok = [d for d in ok if not need.get(d["item_id"])]
    chosen, per_creator = [], {}

    def take(d, why):
        c = d["creator_steam_id"]
        if per_creator.get(c, 0) >= 2 or d in chosen:
            return False
        per_creator[c] = per_creator.get(c, 0) + 1
        chosen.append(d)
        d["why"] = why
        return True

    for cls, grid, q in QUOTAS:
        got = 0
        for d in ok:
            if got >= q:
                break
            if cls and klass(d["tags"], d["title"]) != cls or (d.get("subscriptions") or 0) < MIN_SUBS:
                continue
            if grid and grid not in d["tags"]:
                continue
            if take(d, "%s%s by subscriptions" % (cls or "any class", ", " + grid if grid else "")):
                got += 1
    for d in ok:                                  # top up to n from what's left
        if len(chosen) >= n:
            break
        take(d, "top-up by subscriptions")
    rows = [{"id": d["item_id"], "title": d["title"], "creator": d["creator_steam_id"], "tags": d["tags"],
             "class_tag": klass(d["tags"], d["title"]), "subscriptions": d["subscriptions"], "favorited": d.get("favorited"),
             "updated": time.strftime("%Y-%m-%d", time.gmtime(d["time_updated"])), "file_size": int(d["file_size"] or 0),
             "why": d["why"]} for d in chosen[:n]]
    json.dump({"picked": time.strftime("%Y-%m-%d"), "pool": len(pool), "eligible": len(ok), "left_out": NOT_DESIGNS,
               "blueprints": rows},
              open(LIST, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    for r in rows:
        print("%-11s %-8s %-40.40s %6d subs, updated %s" % (r["id"], r["class_tag"], r["title"], r["subscriptions"], r["updated"]))
    print("%d picked from %d eligible (pool %d)" % (len(rows), len(ok), len(pool)))


def fetch():
    rows = json.load(open(LIST, encoding="utf-8"))["blueprints"]
    for r in rows:
        dest = os.path.join(OUT, r["id"])
        if os.path.exists(os.path.join(dest, "bp.sbc")):
            continue
        try:
            st = worker({"op": "download", "item_ids": [r["id"]], "timeout": 300}, timeout=400)
        except Exception as e:           # noqa: BLE001
            print("%s download failed: %s" % (r["id"], e), file=sys.stderr)
            continue
        src = st.get("install_folder") or os.path.join(WORKSHOP, r["id"])
        os.makedirs(dest, exist_ok=True)
        got = False
        for f in os.listdir(src) if os.path.isdir(src) else []:
            p = os.path.join(src, f)
            if f.lower() == "bp.sbc":
                shutil.copy(p, os.path.join(dest, "bp.sbc"))
                got = True
            elif f.lower() == "thumb.png":
                shutil.copy(p, os.path.join(dest, "thumb.png"))
            elif f.endswith(".bin") and zipfile.is_zipfile(p):
                z = zipfile.ZipFile(p)
                names = [x for x in z.namelist() if x.lower().endswith("bp.sbc")]
                if names:
                    open(os.path.join(dest, "bp.sbc"), "wb").write(z.read(names[0]))
                    got = True
        print("%-11s %s %s" % (r["id"], "ok" if got else "NO bp.sbc in " + str(src), r["title"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["pick", "fetch"])
    ap.add_argument("--n", type=int, default=50)
    a = ap.parse_args()
    pick(a.n) if a.cmd == "pick" else fetch()


if __name__ == "__main__":
    main()
