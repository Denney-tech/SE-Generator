"""The data formats: classes, roles and sub-classes, and the knob schema (generator/data/*.json).

Everything here is data, extensible without code: a new role, sub-class or knob is a new entry.

  classes.json  {class id: {label, grids: [Large, Small], static, sub_classes: {id: {label, blocks: [lo, hi],
                 crew: [lo, hi], emphasis: {role: weight}}}, rules: {...}}}
  roles.json    {"_baseline": {tell: [a, b per 1000 blocks]} (basic kit, not role evidence),
                 role id: {label, carries, zones: [...], modules: [...], tells: {block family or key: weight},
                 adjust: {knob: value}, sub_classes: [...]}}
  knobs.json    {stage id: {label, knobs: [{id, label, type, default, range | choices, help}]}}
"""
import json
import os

from . import paths

FILES = ("classes", "roles", "knobs")


def load():
    out = {}
    for f in FILES:
        p = os.path.join(paths.DATA, f + ".json")
        out[f] = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return out
