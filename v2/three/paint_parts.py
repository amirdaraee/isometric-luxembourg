"""A city's paint, read in parts and settled as one (paints.py; spec: v2/docs/specs/three-viewer.md rule 15). It runs in version
1's environment, as planes.py does:

    paint_parts.py read <spec.json> <out folder>       the photos' colour of every surface of the buildings given
    paint_parts.py settle <folder> <parts> <spec.json>   all the parts' surfaces to their final colours: planes.npz

What a surface shows on its photo is read group by group (photo_paint_gl.groups_of), so whole groups can be read apart.
What shade took from it is a median over all the buildings, so the colours are settled over the whole city at once."""
import json
import pickle
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data" / "scene"))


class Read(Exception):
    pass


def read(spec_in, out):
    import photo_paint_gl as g
    out, got = Path(out), {}
    spec = json.loads(Path(spec_in).read_text()) | {"out": str(out)}
    (out / "spec.json").write_text(json.dumps(spec))
    planes_of, own_colours = g.planes_of, g.own_colours

    def keep_planes(P, n, area, bld, upright):
        r = planes_of(P, n, area, bld, upright)
        got.update(P=P.copy(), P_plane=r.copy())
        return r

    def keep_leaves(col, planes, walls, n, p, leaves=None):
        got["leaves"] = leaves
        return own_colours(col, planes, walls, n, p, leaves)

    def keep_read(own, size, plane, bld, upright, nrm, p):
        got.update(own=own, size=size, plane=plane, bld=bld, upright=upright, nrm=nrm)
        raise Read

    g.planes_of, g.own_colours, g.bodies = keep_planes, keep_leaves, keep_read
    sys.argv = ["read", str(out / "spec.json")]
    try:
        g.main()
    except Read:
        pass
    part = out / "read.part"
    part.write_bytes(pickle.dumps(got))
    part.rename(out / "read.pkl")


def joined(parts):
    """Several parts' surfaces under one numbering."""
    at, out = 0, {"own": {}, "leaves": {}}
    rows = {k: [] for k in ("P", "P_plane", "size", "plane", "bld", "upright", "nrm")}
    for q in parts:
        for k in ("own", "leaves"):
            out[k].update({i + at: v for i, v in (q.get(k) or {}).items()})
        for k in rows:
            rows[k].append(q[k] + at if k in ("P_plane", "plane") else q[k])
        at += len(q["nrm"])
    return out | {k: np.concatenate(v) for k, v in rows.items()}


def settle(folder, count, spec_in):
    import photo_paint_gl as g
    p, folder = json.loads(Path(spec_in).read_text())["params"], Path(folder)
    d = joined([pickle.loads((folder / f"part-{k:02d}" / "read.pkl").read_bytes()) for k in range(int(count))])
    plane, bld, upright, nrm, size = (d[k] for k in ("plane", "bld", "upright", "nrm", "size"))
    body = g.bodies(d["own"], size, plane, bld, upright, nrm, p)
    # from here as photo_paint_gl.main and planes.main
    ups = np.zeros(len(nrm), bool)
    ups[plane[upright]] = True
    groups = {}
    for i in np.unique(plane, return_index=True)[1]:
        groups.setdefault((int(bld[i]), bool(upright[i])), []).append(int(plane[i]))
    g.settle(body, size, groups, (np.array(p["wall_tone"]), np.array(p["roof_tone"])), p["settle"], nrm, d["leaves"])
    c = np.full((len(nrm), 3), np.nan)
    for k, (v, _) in body.items():
        c[k] = np.asarray(v) * 255
    c = np.clip(np.round(c * np.where(ups[:, None], p["wall_tone"], p["roof_tone"])), 0, 255)
    np.savez(folder / "planes.part.npz", P=d["P"], rgb=c[d["P_plane"]].astype(np.float32))
    (folder / "planes.part.npz").rename(folder / "planes.npz")
    print(json.dumps({"triangles": len(d["P"]), "surfaces": len(c), "without": int(np.isnan(c).any(1).sum())}))


if __name__ == "__main__":
    {"read": read, "settle": settle}[sys.argv[1]](*sys.argv[2:])
