"""The C# port's statistics against the Python's (plan.md, "The C# port").

  python research/tools/port_stats_compare.py DIR SOURCE...      DIR: what `SEGenerator analyse --stats --out DIR SOURCE...` wrote

Numbers further apart than TOL are counted by kind, with the worst example of each, to be traced. Run from the repository's root."""
import collections
import json
import math
import os
import sys

sys.path[:0] = [".", os.path.dirname(os.path.abspath(__file__))]
from port_names import file_name  # noqa: E402
from generator.analyze import frame, model as model_mod, stats  # noqa: E402

TOL = 0.005
out = sys.argv[1]
kinds = collections.defaultdict(list)                       # kind -> [(how far apart, source, Python's, C#'s)]
draws = {}                                                  # block -> its idle and most draw: (Python's, C#'s)


def apart(a, b):
    if a is None or b is None or isinstance(a, (str, bool, list)):
        return 0.0 if a == b else math.inf
    return abs(a - b) / max(abs(a), abs(b), 1e-3)


for src in sys.argv[2:]:
    f = os.path.join(out, file_name(src))
    new = json.load(open(f, encoding="utf-8")).get("stats") if os.path.exists(f) else None
    if not new:
        kinds["not read by the C#"].append((math.inf, src, "", ""))
        continue
    m = model_mod.Model(src)
    s = stats.analyse(m, frame.analyse(m))

    def check(kind, a, b):
        d = apart(a, b)
        if d > TOL:
            kinds[kind].append((d, src, a, b))

    def table(kind, a, b):
        for k in sorted(set(a) | set(b)):
            check("%s: %s" % (kind, k), a.get(k, 0), b.get(k, 0))
    check("mass", s["mass"], new["mass"])
    check("inventory", s["inventory_m3"], new["inventory_m3"])
    for a, b in zip(s["loads"], new["loads"]):
        check("load " + a["case"], a["mass"], b["mass"])
    for d in stats.DIRS6:
        table("rated thrust", s["thrust"][d], new["rated"][d])
        check("thrust in space", s["thrust_space"].get(d, 0), new["thrust"]["space"].get(d, 0))
        check("thrust in air", s["thrust_air"].get(d, 0), new["thrust"]["air"].get(d, 0))
    check("diagonal", s["diagonal"]["thrust"], new["diagonal"]["thrust"])
    tu = s["turning"]
    check("gyros", tu["gyros"], new["gyros"])
    check("torque", tu["torque"], new["torque"])
    check("torque used", tu["torque_used"], new["torque_used"])
    for k, x in tu["axes"].items():
        check("inertia", x["inertia"], new["inertia"].get(k))
        check("quarter turn, " + k, x["turn90_s"], new["quarter"].get(k))
    if tu["axes"]:                                          # the game turns a grid by its largest inertia about every axis
        check("quarter turn, the slowest", max((x["turn90_s"] for x in tu["axes"].values() if x["turn90_s"] is not None), default=None),
              max((v for v in new["quarter"].values() if v is not None), default=None))
    p, q = s["power"], new["power"]
    table("power from", p["sources"], q["sources"])
    for a, b in (("storage_mwh", "stored"), ("battery_out", "battery_out"), ("battery_in", "battery_in")):
        check(a, p[a], q[b])
    table("idle", p["idle"], q["idle"])
    table("most", {k: v for k, v in p["max"].items() if "thrusters" not in k}, {k: v for k, v in q["most"].items() if "thrusters" not in k})
    for d in stats.DIRS6:
        check("thrusters' draw in space", p["thrust_draw"][d], q["thrust"]["space"].get(d, 0))
    for a, b in zip(p["budget"], q["budgets"]):
        check("budget " + a["name"], a["draw"], b["draw"])
        check("state " + a["name"], a["state"].replace("-", ""), b["state"].lower())
    for g in m.main.blocks:
        st = (g.d or {}).get("stats") or {}
        if g.key in q["each"]:
            idle = float(st.get("RequiredIdlePowerInput") or st.get("StandbyPowerConsumption") or st.get("MinPowerConsumption") or 0)
            most = max(idle, float(st.get("MaxPowerConsumption") or st.get("OperationalPowerConsumption") or st.get("RequiredPowerInput") or 0))
            if apart(idle, q["each"][g.key][0]) > TOL or apart(most, q["each"][g.key][1]) > TOL:
                draws[g.key] = ([idle, most], q["each"][g.key], src)
    j, k = s["jump"], new["jump"]
    check("jump drives", j and j["drives"], k and k["drives"])
    if j and k:
        for a, b in (("one_charge_s", "one"), ("all_charge_s", "all"), ("spare_mw", "spare")):
            check("jump " + a, j[a], k[b])
        for a, b in zip(j["ranges"], k["longest"]):
            check("jump range", a["km"], b / 1000)
    fu = s["fuel"]
    check("gases", sorted(fu["gases"]), sorted(new["fuel"]["gases"]))
    for gas, a in fu["gases"].items():
        b = new["fuel"]["gases"].get(gas)
        if not b:
            continue
        for x, y in (("tanks", "tanks"), ("stored_l", "stored"), ("engine_buffer_l", "buffer"), ("generators_ls", "made"), ("engines_ls", "engines")):
            check("%s %s" % (gas, x), a[x], b[y])
        table(gas + " burnt", a["thrust_ls"], b["thrust"])
        rates = {r["name"]: r for r in b["rates"]}
        check("%s scenarios" % gas, [r["name"] for r in a["scenarios"]], [r["name"] for r in b["rates"]])
        for r in a["scenarios"]:
            if r["name"] in rates:
                check("%s %s" % (gas, r["name"]), r["rate_ls"], rates[r["name"]]["litres"])
                check("%s %s lasts" % (gas, r["name"]), r["tanks_last_s"], rates[r["name"]]["lasts"])
    check("fuel items", sorted(fu["items"]), sorted(new["fuel"]["items"]))
    for i, a in fu["items"].items():
        b = new["fuel"]["items"].get(i) or {}
        for x, y in (("reactors", "reactors"), ("per_hour_kg", "per_hour"), ("held_kg", "held")):
            check("fuel item " + x, a[x], b.get(y))
    c, a = s["combat"], new["arms"]
    table("arms", c["counts"], a["counts"])
    check("arms' range", c["longest_range_m"], a["range"])
    check("arms' room", c["ammo_m3"], a["room"])
    w = (c["damage"] or {}).get("weapons") or {}
    check("weapons", sorted(w), sorted(a["weapons"]))
    for k in set(w) & set(a["weapons"]):
        for x, y in (("count", "count"), ("shot", "shot"), ("burst_dps", "burst"), ("sustained_dps", "sustained"), ("fire_s", "feeds"), ("range_m", "range")):
            check("weapon " + x, w[k][x], a["weapons"][k][y])
    a, b = s["solar"], new["solar"]
    check("solar panels", a and a["panels"], b and b["panels"])
    if a and b:
        for k in ("rated", "best", "average", "overhead"):
            check("solar " + k, a[k + "_mw"], b[k])
    a, b = s["wheels"], new["wheels"]
    check("wheels", a and a["wheels"], b and b["wheels"])
    if a and b:
        table("wheels'mounts", a["mounts"], b["mounts"])
    if a and b and a["wheels"]:
        for x, y, z in (("driving", a["driving"], b["driving"]), ("steering", a["steering"], b["steering"]), ("axles", len(a["axles"]), b["axles"]), ("wheelbase", a["wheelbase_m"], b["wheelbase"]),
                        ("track", a["track_m"], b["track"]), ("steer", a["max_steer_deg"], math.degrees(b["steer"])), ("limit", a["speed"]["limit_m_s"], b["limit"]),
                        ("cap", a["speed"]["configured_m_s"], b["cap"]), ("push", a["drive"]["configured"], b["push"]), ("draw", a["power_mw"]["configured"], b["draw"]),
                        ("most draw", a["power_mw"]["max"], b["most_draw"]), ("bench up", bool(a.get("bench_up")), b["own_up"]), ("skipped", len(a["bench_skipped"]), len(b["skipped"])),
                        ("forward thrust", a["assist"]["forward_n"], b["assist"].get("forward", 0)), ("lift", a["assist"]["lift_n"], b["assist"].get("lift", 0))):
            check("wheels: " + x, y, z)
        for x, y in (("set", "set"), ("max", "most")):
            o, n = (a.get("bench") or {}).get(x), b[y]
            check("bench ran", bool(o), bool(n))
            if o and n:
                for k in ("sag", "load_kg", "bottomed"):
                    check("bench " + k, o[k], n[k])
                check("bench top speed", o["accel"]["top_m_s"], n["accel"]["top"])
                check("bench tipped", o["accel"]["tipped"], n["accel"]["tipped"])
print("%d designs compared" % (len(sys.argv) - 2))
for kind, xs in sorted(kinds.items()):
    xs.sort(key=lambda x: -x[0])
    print("%-34s %4d in %3d   " % (kind, len(xs), len({x[1] for x in xs})) + " | ".join("%s: %s -> %s" % (x[1], *(("%.4g" % v) if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)[:90] for v in x[2:])) for x in xs[:2]))
print("draws (idle, most):")
for k, (a, b, src) in sorted(draws.items()):
    print("    %-60s %s -> %s   %s" % (k, ["%.4g" % v for v in a], ["%.4g" % v for v in b], src))
