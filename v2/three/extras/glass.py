"""The buildings of glass (spec: v2/docs/specs/extras.md rule 12): for the viewer, which draws their walls itself."""
import json
from pathlib import Path

FILE = Path(__file__).parents[2] / "data" / "structures" / "glass.json"
FLOOR = 3.7                                    # an office's storey, near enough: the wall's height is shared out in whole ones
TONES = ("dark", "blue", "green", "bronze", "silver")


def glass(J):
    """Rows of [building's number, its middle E, N, its foot z, a storey (m), tone, sides]."""
    known = json.loads(FILE.read_text()).get(J.scene_area, {})
    rows = []
    for i, b in enumerate(J.buildings):
        if b["id"] in known and i not in J.gone:
            t, sides = known[b["id"]]
            h = max(b["eave_z"] - b["ground_z"], 3.0)
            rows.append([i, *(round(v, 1) for v in b["centre"]), round(b["ground_z"], 2), round(h / max(1, round(h / FLOOR)), 3), TONES.index(t), sides])
    J.said["glass"] = {"buildings": len(rows)}
    return rows
