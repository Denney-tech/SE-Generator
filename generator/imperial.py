"""Imperial (GFA Imperial Construction, 3440043209) wall columns: the poses the interior samples settled with the owner
(2026-11-11), shared by the warehouse's inner skin and its stairwells.

  column(style, room, key_side=+1)   (key, fwd, up) for a column whose finished face looks along `room` (x, z)
  corner(normals)                    (key, fwd, up) for a wall cell with two outward faces (a corner)

Rules (research/interior-surfaces.md, the se-interior-surfaces memory):
  - tall rooms take the Imperial walls, never mixed with vanilla wall blocks;
  - a column is one block and one orientation top to bottom;
  - Interior Wall and Interior Wall 2 weigh the same; each has two faces (w1a its lit strip, w1b its plain back, w2a
    and w2b Interior Wall 2's two faces); a column turns only with intent (a door's frame, an aisle's end, an axis),
    never in an alternating pattern;
  - the twins (Mirror) mirror about a wall's middle, so opposite walls and the four quadrants match;
  - the half walls only beside a transition or another half wall (no column style uses them).
"""
from .interior_samples import face_pose, NZ, Z, X, Y, _v, _defs
from .lib import sebp

GW, GWM = "CubeBlock/GFA_LG_IMP_InteriorWall", "CubeBlock/GFA_LG_IMP_InteriorWall_Mirror"
GW2, GW2M = "CubeBlock/GFA_LG_IMP_InteriorWall2", "CubeBlock/GFA_LG_IMP_InteriorWall2_Mirror"
STYLES = {"w1a": ((GW, GWM), NZ), "w1b": ((GW, GWM), Z), "w2a": ((GW2, GW2M), Z), "w2b": ((GW2, GW2M), NZ)}
PLAIN_SIDE = {GW: X, GWM: (-1, 0, 0), GW2: (-1, 0, 0), GW2M: X}
KEYS = (GW, GWM, GW2, GW2M)


def column(style, room, key_side=1):
    """A column in `style` with its finished face toward `room` ((x, z) unit); key_side picks the twin (+1 the
    block, -1 its Mirror): the side of the wall's middle the column stands on."""
    keys, face = STYLES[style]
    f, u = face_pose(face, (room[0], 0, room[1]))
    key = keys[0] if key_side >= 0 else keys[1]
    _defs(key)
    return key, f, u


def corner(normals):
    """A corner cell (two outward faces): Interior Wall's plain back to the first, the twin whose plain side shows
    on the second."""
    n0, n1 = normals[0], normals[1]
    f, u = face_pose(Z, (n0[0], 0, n0[1]))
    R = sebp.basis(f, u)
    for key in (GW, GWM):
        if _v(R.T, (n1[0], 0, n1[1])) == PLAIN_SIDE[key]:
            _defs(key)
            return key, f, u
    _defs(GW)
    return GW, f, u
