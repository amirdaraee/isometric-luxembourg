"""Read-only V2 zoom-zero building coverage audit (specs/away.md)."""

from pathlib import Path
import numpy as np
from PIL import Image
import json, sys
from v2.layers.common import CLASS, BUILDING_CLASSES, unpack_bin


def main():
    root = Path(sys.argv[1])
    targets = json.loads((root / "index.json").read_text())["tiles"]["0"]
    out = {}
    bad = []
    for i, t in enumerate(targets):
        if i % 500 == 0:
            print(i, flush=True)
        a = unpack_bin((root / "0" / (t + ".i.bin")).read_bytes(), (512, 512), np.uint32)
        g = unpack_bin((root / "0" / (t + ".g.bin")).read_bytes(), (512, 512, 4), np.uint8)
        active = (a & 255) != 0
        visible = (g[:, :, 0] != 255) | (g[:, :, 1] != 255)
        if not np.array_equal(active, visible):
            bad.append(t)
        rgb = np.array(Image.open(root / "0" / (t + ".c.webp")).convert("RGB"))[active]
        data = a[active]
        ids = data >> 8
        cls = data & 255
        for b in np.unique(ids):
            m = ids == b
            x = cls[m]
            rec = out.setdefault(int(b), np.zeros(22, dtype=np.int64))
            rec[0] += 1
            rec[1] += m.sum()
            for j, key in enumerate(BUILDING_CLASSES):
                rec[2 + j] += (x == CLASS[key]).sum()
            for j, key in enumerate(["building", "roof", "window"]):
                pix = rgb[m][x == CLASS[key]]
                rec[10 + j * 3 : 13 + j * 3] += pix.sum(0, dtype=np.int64)
            rec[19] += np.sum((rgb[m] < 3).all(1))
            rec[20] += np.sum((rgb[m] > 252).all(1))
            rec[21] = max(rec[21], int(m.sum()))
    print("complete", len(out), len(bad))
    Path(sys.argv[2]).write_text(
        json.dumps(
            dict(
                stage=root.parent.name,
                tiles=len(targets),
                bad=bad,
                classes=BUILDING_CLASSES,
                counts={k: v.tolist() for k, v in out.items()},
            )
        )
    )


if __name__ == "__main__":
    main()
