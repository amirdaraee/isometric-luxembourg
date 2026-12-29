"""Keep V2 window colours stable in private scene subsets, specs/layer-05-buildings.md."""
from copy import copy
import numpy as np


def counts(art, walls):
    """Read both counters through the original opening builder, including shutter reservations."""
    if not walls:
        return 0, 0
    probe = copy(art)
    # A final field exposes the next ordinary tone even if the previous church
    # reserved unused house tones. This probe mesh is never sent to the renderer.
    end = dict(length=1, building=art.scene.buildings[0]["id"], base=[[0, 0, 0], [1, 0, 0]],
               normal=[0, 1], drawn=[dict(kind="field", r=[0., 0., 1., 1.])])
    probe.walls = [*walls, end]
    tones = probe.openings_mesh()["tone"]
    return int(tones[-1]), max(0, -int(tones.min()))


def city_order(art, walls, selected):
    """Stream the source in its original order with city styles and lightweight building records."""
    pos, neg = 0, 0
    pending = []
    for wall in walls:
        if wall["building"] in selected or len(pending) >= 500:
            a, b = counts(art, pending)
            pos += a
            neg += b
            pending.clear()
        if wall["building"] in selected:
            yield wall["wall"], pos, neg
        if "drawn" in wall:
            pos += len(wall["drawn"])
        else:
            pending.append(wall)


def opening_indices(walls):
    """Capture before the pilot filters openings. Keep references to avoid object ID reuse."""
    return {id(x): (x, i) for w in walls for i, x in enumerate(w.get("drawn", []))}


def restore(renderer, order, indices):
    """Restore the original positive and negative tone numbers on a new pilot mesh once."""
    pos, neg = [], []
    for wall, (name, p, q) in zip(renderer.art_a.walls, order, strict=True):
        if wall["wall"] != name:
            raise ValueError("Source wall order mismatch")
        if "drawn" in wall:
            for x in wall["drawn"]:
                if id(x) not in indices:
                    raise ValueError("No original colour for new opening")
                pos.append(p + indices[id(x)][1])
            continue
        a, b = counts(renderer.art_a, [wall])
        pos.extend(range(p, p+a))
        neg.extend(range(-q-1, -q-b-1, -1))
    tones = renderer.building_meshes[1]["tone"]
    regular = tones >= 0
    if regular.any():
        tones[regular] = np.asarray(pos)[tones[regular]]
    if not regular.all():
        tones[~regular] = np.asarray(neg)[-tones[~regular]-1]
