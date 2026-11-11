"""DLC variants first (the owner, 2026-11-10: prefer a block's DLC variant over the base game's unless it won't fit,
or a mod block is meant; the owner owns every DLC).

SWAP          base-game key -> DLC key for blocks that take the same cells and stand the same way: the two models
              were measured to sit on the same face of the cell (a light panel on the ceiling where the small light
              hung, a four-button panel where the button panel was), so the swap keeps the pose. Applied to every
              grid of a blueprint after it's furnished (apply), so no placer can slip a base-game block back in.
KEEP          base-game keys with no DLC variant that fits, and why (the survey's DLC audit skips them).
door_for      the door a room takes by its kind's theme (the owner's cards, 2026-11-10).
"""
SWAP = {
    "BatteryBlock/LargeBlockBatteryBlock": "BatteryBlock/LargeBlockBatteryBlockWarfare2",
    "TimerBlock/TimerBlockLarge": "TimerBlock/TimerBlockReskinLarge",
    "SensorBlock/LargeBlockSensor": "SensorBlock/LargeBlockSensorReskin",
    "Refinery/LargeRefinery": "Refinery/LargeRefineryIndustrial",
    "Reactor/LargeBlockLargeGenerator": "Reactor/LargeBlockLargeGeneratorWarfare2",
    "ExtendedPistonBase/LargePistonBase": "ExtendedPistonBase/LargePistonBaseReskin",
    "PistonTop/LargePistonTop": "PistonTop/LargePistonTopReskin",
    "InteriorLight/SmallLight": "InteriorLight/LargeLightPanel",          # both on the Backward face
    "ButtonPanel/ButtonPanelLarge": "ButtonPanel/LargeSciFiButtonPanel",   # both on the Forward face, low
    "Cockpit/PassengerSeatLarge": "Cockpit/LargeBlockCouch",              # both against Backward
    "Cockpit/OpenCockpitLarge": "Cockpit/LargeBlockStandingCockpit",      # the Helm, Forward side
    "Door/": "Door/LargeBlockCentredDoor",                                # where no theme picks another
}
KEEP = {
    "EventControllerBlock/EventControllerLarge": "no DLC variant",
    "Ladder2/LadderShaft": "the truss ladder is scaffolding, not a match",
    "TextPanel/LargeTextPanel": "the inset LCD fills its cell: it takes a wall cell, not a wall face",
    "CargoContainer/LargeBlockSmallContainer": "no DLC variant",
    "CargoContainer/LargeBlockLargeContainer": "the industrial one is placed beside it as its own key",
    "Gyro/LargeBlockGyro": "no DLC variant (the AQD gyros are the mod's)",
}
# base-game keys whose DLC replacement differs in size: the placers use the DLC key directly
RESIZED = {
    "Assembler/LargeAssembler": "Assembler/LargeAssemblerIndustrial",
    "OxygenTank/": "OxygenTank/LargeBlockOxygenTankLab",
    "OxygenGenerator/": "OxygenGenerator/LargeBlockOxygenGeneratorLab",
    "OxygenTank/LargeHydrogenTankSmall": "OxygenTank/LargeHydrogenTankSmallLab",
    "JumpDrive/LargeJumpDrive": "JumpDrive/LargeJumpDriveReskin",
    "OxygenFarm/LargeBlockOxygenFarm": "OxygenFarm/LargeBlockOxygenFarmReskin",
    "FunctionalBlock/LargeBlockAlgaeFarm": "FunctionalBlock/LargeBlockAlgaeFarmReskin",
}

# doors by the room's theme (the owner, 2026-11-10)
CENTRED = "Door/LargeBlockCentredDoor"
CENTRED_GLASS = "Door/LargeBlockCentredDoorGlass"
LAB = "Door/LargeBlockLabDoor"
OFFSET = "Door/LargeBlockOffsetDoor"
NARROW = "Door/LargeBlockNarrowDoor"
ANGLED = ("Door/LargeBlockAngledDoorA", "Door/LargeBlockAngledDoorB")
GATE = "Door/LargeBlockGate"                      # Frostbite, 5 x 2: the industrial rule's wide gate
THEME = {
    # medical and science
    "clinic": LAB,
    # industrial: a wide gate where it fits, the offset door elsewhere
    "refinery hall": OFFSET, "power bank": OFFSET, "battery bank": OFFSET, "workshop": OFFSET,
    "life support": OFFSET, "cargo bay": OFFSET, "cargo vault": OFFSET, "hangar crew": OFFSET,
    "engineering": OFFSET,
    # commerce: angled shop fronts, glass offices
    "store": ANGLED, "restaurant": ANGLED, "galley": ANGLED,
    "lounge": CENTRED_GLASS, "city office": CENTRED_GLASS, "customs": CENTRED_GLASS,
    "administration": CENTRED_GLASS,
    # the farm: glass
    "farm": CENTRED_GLASS,
    # secure: centred, the narrow door where it opens onto a corridor passage
    "security office": CENTRED, "bridge": CENTRED, "comms": CENTRED,
    # homes: the studio with the Signal corridor set, the rest centred, luxury glass
    "studio": NARROW, "apartment": CENTRED, "family home": CENTRED, "luxury home": CENTRED_GLASS,
    "restroom": CENTRED,
}
INDUSTRIAL = {k for k, v in THEME.items() if v == OFFSET}
SECURE = {"security office", "bridge", "comms"}


def door_for(kind, seed=0, corridor_passage=False):
    """The door key a room of this kind takes (THEME); a secure room opening onto a corridor passage takes the
    Signal narrow door (the owner, 2026-11-10)."""
    if kind in SECURE and corridor_passage:
        return NARROW
    d = THEME.get(kind, CENTRED)
    if isinstance(d, tuple):
        return d[seed % len(d)]
    return d


def apply(bp, report=None):
    """Swap every base-game block that has a same-pose DLC variant (SWAP), in every grid; returns the counts."""
    from .lib import sebp
    done = {}
    for gr in bp.grids:
        for b in gr.blocks:
            new = SWAP.get(b.key)
            if not new or new not in sebp.DEFS:
                continue
            d = sebp.DEFS[new]
            if list(d["size"]) != list(b.d["size"]):
                continue
            done[b.key] = done.get(b.key, 0) + 1
            b.key = new
            b.type, b.subtype = sebp.key_type(new)
            b.d = d
    if report is not None:
        report["dlc_swaps"] = done
    return done


_SLOPE_POSE = {}
SLOPE_SIDE = "CubeBlock/LargeBlockArmorSlope2Base"


def angled_side(door_key, fwd):
    """(fwd, up) of the light armour 2:1 slope base whose slope matches an angled door's (Economy's angled doors
    run from full depth at the bottom to half depth at the top: the owner, 2026-11-10, angled armour beside them),
    the door standing (fwd, "Up"). The best of every pose against the door's profile (its mesh: the deepest point
    at each height), both in the grid's frame."""
    k = (door_key, fwd)
    if k in _SLOPE_POSE:
        return _SLOPE_POSE[k]
    import numpy as np
    from .lib import sebp, walkmodel
    from .sketch import pieces, N
    P = walkmodel.points(door_key)
    side = P[np.abs(P[:, 0]) > 1.0]                                # the jambs: the door's outline
    edges = np.linspace(-1.25, 1.25, N + 1)
    zmax = []
    for j in range(N):
        s = side[(side[:, 1] >= edges[j]) & (side[:, 1] <= edges[j + 1])]
        zmax.append(s[:, 2].max() if len(s) else 1.25)
    R = sebp.basis(fwd, "Up")
    c = (np.arange(N) + 0.5) / N * 2.5 - 1.25
    X, Y, Z = np.meshgrid(c, c, c, indexing="ij")
    W = np.stack([X, Y, Z], -1).reshape(-1, 3)
    L = W @ R                                                      # world -> local (R orthonormal)
    jj = np.clip(((L[:, 1] + 1.25) / 2.5 * N).astype(int), 0, N - 1)
    target = L[:, 2] <= np.array(zmax)[jj]
    ps = pieces("Large")
    best = None
    names = ("Forward", "Backward", "Left", "Right", "Up", "Down")
    for f in names:
        for u in names:
            if abs(np.dot(sebp.DIRS[f], sebp.DIRS[u])) > 0.5:
                continue
            o = ps.occ(SLOPE_SIDE.split("/")[1], f, u)
            if o is None:
                continue
            m = int((o.astype(bool) != target).sum())
            if best is None or m < best[0]:
                best = (m, f, u)
    _SLOPE_POSE[k] = (best[1], best[2])
    return _SLOPE_POSE[k]
