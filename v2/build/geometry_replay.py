"""Reproduce L8.1 from saved z0 layer geometry, specs/layer-08-buffers.md."""

from pathlib import Path
import numpy as np

from v2.checks.layer_checks import load, release_tiles
from v2.layers.common import COLOUR_LAYERS, read_tile
from v2.config import params


def geometry(rel: Path, name: str):
    """Require every declared geometry channel. Never interpret a missing file as an empty tile."""
    layers = {}
    for layer in COLOUR_LAYERS:
        if name not in release_tiles(rel, layer):
            continue
        data = load(rel, layer, name)
        required = {"depth", "oct", "k"}
        if layer in ("transport", "buildings", "structures", "trees"):
            required.add("ids")
        if not required <= data.keys():
            raise ValueError(f"Incomplete geometry: {layer}/{name}")
        layers[layer] = data
    return layers


class ImportedBuildings:
    """Supply approved geometry to the standard buffer job before its depth test."""

    def __init__(self, renderer, release):
        self.renderer = renderer
        self.release = release

    @property
    def hf(self):
        return self.renderer.hf

    def layer(self, layer, tile):
        from v2.layers.render import empty
        if layer != "buildings":
            return self.renderer.layer(layer, tile)
        saved = load(self.release, layer, tile.name)
        if saved is None or not {"depth", "normal", "ids", "k"} <= saved.keys():
            raise ValueError(f"Incomplete imported geometry: {tile.name}")
        result = empty(tile)
        for key in ("depth", "normal", "ids", "k"):
            tile.crop(getattr(result, key))[:] = saved[key]
        return result


class ImportedBuffers:
    """Use only on the list of verified imports with already remapped city IDs."""

    def __init__(self, release, approved):
        self.release = release
        self.approved = frozenset(approved)

    def __call__(self, renderer, tile):
        from v2.layers.stages import _BuffersJob
        if tile.name in self.approved:
            renderer = ImportedBuildings(renderer, self.release)
        return _BuffersJob()(renderer, tile)


def mismatch(layers, buffer):
    bad = 0
    for i, layer in enumerate(COLOUR_LAYERS, 1):
        if layer not in layers:
            continue
        a = layers[layer]
        mask = (buffer["k"] == i) & np.isfinite(a["depth"])
        if layer == "relief":
            mask &= a["k"] == 3
        diff = np.abs(buffer["depth"][mask] - a["depth"][mask])
        bad += int((diff > params()["g1"]["align_cm"] / 100 + 1e-6).sum())
    return bad


def compare(rel, name, folder, dmin):
    layers = geometry(rel, name)
    old = load(rel, "buffers", name)
    new = read_tile(folder, name, dmin)
    return dict(tile=name, before=mismatch(layers, old), after=mismatch(layers, new),
                changed_layer=int((old["k"] != new["k"]).sum()),
                changed_id=int((old["ids"] != new["ids"]).sum()))


def rebuild(ctx, approved, dest, workers):
    """Rebuild the imported tiles as a separate validation artifact. No published file is touched."""
    import json
    from v2.layers.common import Tile
    from v2.layers.tiles import run_tiles
    rel = ctx.dep("release")
    values = release_tiles(rel, "buildings")
    if not approved or any(n not in values or values[n] != d for n, d in approved.items()):
        raise ValueError("Unmatched building import")
    tiles = [Tile(*map(int, n.split("_"))) for n in sorted(approved)]
    folder = dest/"0"
    dest.mkdir(parents=True, exist_ok=False)
    idx = run_tiles(ctx.dep("scene"), ctx.dep("fetch_osm_ground")/"ground.json",
                    ctx.dep("fetch_osm_transport")/"transport.json", tiles, ImportedBuffers(rel, approved),
                    folder, workers=workers)
    if set(idx) != set(approved):
        raise ValueError("Missing geometry output")
    rows = [compare(rel, name, folder, idx[name]) for name in sorted(idx)]
    (dest/"index.json").write_text(json.dumps(dict(tiles={"0": idx}, comparisons=rows)))
    return {k: sum(row[k] for row in rows) for k in ("before", "after", "changed_layer", "changed_id")}
