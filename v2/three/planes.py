"""The settled colour of every wall and roof surface of a painted area (spec: v2/docs/specs/three-viewer.md rule 3).

The photo paint (v2/data/scene/photo_paint_gl.py) works out one colour a surface, seen or not, and then draws them for
one camera. This runs it up to the drawing and keeps the colours with the surfaces' triangles, for a camera that goes
round. It runs in version 1's environment, as the paint does:

    pipeline/.venv/bin/python v2/three/planes.py <spec.json> <out folder>
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "data" / "scene"))


class Settled(Exception):
    pass


def main(spec_in, out):
    import photo_paint_gl as g
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    spec = json.loads(Path(spec_in).read_text())
    spec["out"] = str(out)
    (out / "spec.json").write_text(json.dumps(spec))
    got, planes_of, settle = {}, g.planes_of, g.settle

    def keep_planes(P, n, area, bld, upright):
        r = planes_of(P, n, area, bld, upright)
        got.update(P=P.copy(), plane=r.copy(), upright=upright.copy())
        return r

    def keep_colours(body, size, groups, tone, p, nrm=None, leaves=None):
        settle(body, size, groups, tone, p, nrm, leaves)
        c = np.full((len(nrm), 3), np.nan)
        for k, (v, _) in body.items():
            c[k] = np.asarray(v) * 255
        got["rgb"] = c
        raise Settled

    g.planes_of, g.settle = keep_planes, keep_colours
    sys.argv = ["planes", str(out / "spec.json")]
    try:
        g.main()
    except Settled:
        pass
    p, c = spec["params"], got["rgb"]
    up = np.zeros(len(c), bool)
    up[got["plane"][got["upright"]]] = True
    c = np.clip(np.round(c * np.where(up[:, None], p["wall_tone"], p["roof_tone"])), 0, 255)
    np.savez(out / "planes.npz", P=got["P"], rgb=c[got["plane"]].astype(np.float32))
    print(json.dumps({"triangles": len(got["P"]), "surfaces": len(c), "without": int(np.isnan(c).any(1).sum())}))


if __name__ == "__main__":
    main(*sys.argv[1:3])
