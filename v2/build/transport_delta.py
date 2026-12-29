"""Private redraw planning for two solved transport graphs, specs/away.md."""

import json
from pathlib import Path
import sys

from shapely.geometry import LineString, Point

from v2.layers.common import tile_range


def affected(before, after):
    """Compare by position as well as identity. The rendered edge ID contains the row number."""
    rows = []
    tiles = set()
    for i in range(max(len(before), len(after))):
        old = before[i] if i < len(before) else None
        new = after[i] if i < len(after) else None
        if old == new:
            continue
        row_tiles = set()
        for e in (old, new):
            if not e:
                continue
            en = e["en"]
            geom = Point(en[0]) if all(p == en[0] for p in en) else LineString(en)
            z = e["z"] + e["ground"]
            x, y, X, Y = tile_range(geom, min(z) - 2, max(z) + 4, e["width"]/2 + 12)
            row_tiles.update(f"{a}_{b}" for a in range(x, X+1) for b in range(y, Y+1))
        rows.append(dict(row=i, old=old and old["id"], new=new and new["id"], tiles=sorted(row_tiles)))
        tiles.update(row_tiles)
    return dict(edges=rows, tiles=sorted(tiles))


if __name__ == "__main__":
    a, b = [json.loads(Path(p).read_text())["edges"] for p in sys.argv[1:]]
    print(json.dumps(affected(a, b)))
