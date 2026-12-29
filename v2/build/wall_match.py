"""One-to-one evidence matching for the private architecture audit, specs/away.md."""
from collections import Counter


def key(row):
    # A source ID can cover multiple wall segments. Both exports round metres to mm.
    return row["building"], row["wall"], round(row["L"] if "L" in row else row["length"], 3)


def matches(sources, facades):
    """Reject ambiguous keys on either side, even if a duplicate is a party wall."""
    counts = Counter(key(w) for w, _ in sources)
    unique = {key(w): (w, value) for w, value in sources if counts[key(w)] == 1}
    found = {}
    for wall in facades:
        k = key(wall)
        if k not in unique:
            continue
        found[k] = wall if k not in found else None
    for k, wall in found.items():
        if wall is None:
            continue
        source, value = unique[k]
        # Height from a rectified photo is rounded to a whole pixel.
        if "ppm" in source:
            tolerance = .0011 + 1 / source["ppm"]
        else:
            from v2.data.scene.front_reader import PPM
            tolerance = .0056 + 1 / PPM
        if abs(source["H"] - wall["height"]) <= tolerance:
            yield wall, value
