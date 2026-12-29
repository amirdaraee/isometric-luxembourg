"""Find exposed upper storeys missing from the original opening layout, specs/obj.md."""
import csv
from pathlib import Path


def upper_gap(wall):
    from shapely.geometry import Polygon, box

    if wall.get("party") or wall.get("dormer") or wall["length"] < 10:
        return None
    openings = [d["r"] for d in wall.get("drawn", ()) if d["kind"] in ("window", "band")]
    if not openings or not wall.get("outline"):
        return None
    head = max(r[3] for r in openings)
    gap = max(p[1] for p in wall["outline"]) - head
    if gap < max(7, 2 * (wall.get("floor_m") or 3.5)):
        return None
    face = Polygon(wall["outline"])
    if not face.is_valid:
        return None
    area = face.intersection(box(0, head, wall["length"], head + gap)).area
    if area >= 100 and area >= .2 * face.area:
        return dict(head=round(head, 2), gap=round(gap, 2), blank_m2=round(area, 1))


def run(root):
    from v2.build.building_review import items
    from v2.build.city_inputs import current

    with (root/"inventory.csv").open() as f:
        inventory = {r["id"]: r for r in csv.DictReader(f)}
    rows = []
    for wall in items(current("scene_facades")/"facades.json", "walls.item"):
        result = upper_gap(wall)
        if result is None:
            continue
        row = inventory[wall["building"]]
        rows.append(dict(id=wall["building"], wall=wall["wall"], length=wall["length"],
                         tile=row["tile"], protected=row["protected"], **result))
    rows.sort(key=lambda r: (r["protected"] == "True", -r["blank_m2"]))
    with (root/"upper-walls.partial").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames="id wall length tile protected head gap blank_m2".split())
        writer.writeheader()
        writer.writerows(rows)
    (root/"upper-walls.partial").replace(root/"upper-walls.csv")
    print(len(rows), "segments in", len({r["id"] for r in rows}), "buildings")


if __name__ == "__main__":
    import sys
    run(Path(sys.argv[1]))
