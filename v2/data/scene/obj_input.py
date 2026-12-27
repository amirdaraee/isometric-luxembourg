"""Private OBJ input for the standard V2 stages (specs/obj.md)."""
import json
from pathlib import Path
import zipfile

import numpy as np
from PIL import Image
from scipy import ndimage as nd
import shapely as sh
from shapely.geometry import mapping, shape

from v2.config import data_root, v2_data, REPO
from v2.data.geo import area_polygon
from v2.data.scene.grid import Grid
from v2.data.scene.buildings import BATI, triangulate
from v2.config.camera import camera


def canopy(poly, stems, heights, rgb, origin):
    """Require surveyed stems, dark pixels and an irregular surface at one metre."""
    count = int(sh.contains_xy(poly, *stems.T).sum())
    if not count:
        return False
    a, b, c, d = (np.array(poly.bounds) - np.tile(origin, 2)) * 4
    j, i = np.mgrid[max(4, int(b)):min(len(heights)-4, int(d)), max(4, int(a)):min(heights.shape[1]-4, int(c))]
    keep = sh.contains_xy(poly.buffer(-1), origin[0]+(i+.5)/4, origin[1]+(j+.5)/4)
    j, i = j[keep], i[keep]
    if not len(j) or np.median(rgb[j, i, 0]) >= (90 if count == 1 else 125):
        return False
    twice = 2 * heights[j, i]
    dx = heights[j, i-4] + heights[j, i+4] - twice
    dy = heights[j-4, i] + heights[j+4, i] - twice
    return np.mean(np.hypot(dx, dy) < .25) < .24


def prepare(folder):
    """Measure exposed pavement, then extract roof contours and outward wall frames."""
    from v2.bakeoff.obj.scene import polygons
    fetch = v2_data() / "square/fetch_lidar"
    grid = Grid.load(fetch / json.loads((fetch / "current.json").read_text())["folder"] / "lidar.npz")
    with np.load(folder / "plan.npz") as plan:
        z, rgb = plan["height"], plan["rgb"]
        origin = plan["en"] - len(z) / 8
    j, i = np.indices(z.shape)
    land = grid.sample(origin[0] + (i + .5) / 4, origin[1] + (j + .5) / 4)
    valid = np.isfinite(land) & (z > 0)
    hist, edges = np.histogram((land - z)[valid], np.arange(-25, 25, .1))
    if not hist.any():
        raise ValueError("No matching ground")
    dz = float(edges[hist.argmax()] + .05)
    z = z + dz
    r, g, b = rgb.transpose(2, 0, 1)
    green = (g > r * 1.05) & (g > b * 1.14)
    high = valid & (z > land + 4.5) & (nd.uniform_filter(green.astype('f4'), 9) < .35)
    mask = nd.binary_opening(nd.binary_closing(high, iterations=4), iterations=6)
    mask = ~nd.binary_opening(~mask, iterations=5)
    heights = nd.median_filter(z, size=5)
    np.save(folder / "surface.npy", heights)
    lip = Grid(nd.maximum_filter(heights, size=13), *origin, .25)
    area = area_polygon("square")
    if area.intersects(area_polygon("test")):
        raise ValueError("This pilot must be outside the approved area")
    trees = v2_data() / "_shared/fetch_trees"
    with np.load(trees / json.loads((trees / "current.json").read_text())["folder"] / "trees.npz") as survey:
        stems = np.c_[survey["e"], survey["n"]]
    stems = stems[sh.contains_xy(area.buffer(100), *stems.T)]
    walls, houses = [], []
    for poly in polygons(mask, origin):
        if not area.contains(poly.representative_point()):
            continue
        if not sh.box(*origin, *(origin + len(z)/4)).contains_properly(poly):
            raise ValueError("Increase sample radius")
        if canopy(poly, stems, heights, rgb, origin):
            continue
        base = float(np.nanmedian(grid.sample(*np.asarray(poly.exterior.coords).T)))
        house = dict(poly=mapping(poly), base=base, walls=[])
        for ring in [poly.exterior, *poly.interiors]:
            xy = np.asarray(ring.coords)
            h = np.maximum(base + 3, lip.sample(*xy.T))
            for a, b, h0, h1 in zip(xy, xy[1:], h, h[1:]):
                length = float(np.linalg.norm(b-a))
                x, y = (b-a) / length
                house["walls"].append(len(walls))
                walls.append(dict(base=[[*a, base], [*b, base]], normal=[y, -x], length=length,
                                  height=float(max(h0, h1)-base), top=[float(h0), float(h1)], dz=dz))
        houses.append(house)
    if not houses:
        raise ValueError("No buildings found")
    (folder / "walls.json").write_text(json.dumps(walls, allow_nan=False))
    (folder / "geometry.json").write_text(json.dumps(dict(origin=origin.tolist(), houses=houses), allow_nan=False))
    print(len(houses), "outlines,", len(walls), "walls, datum correction", round(dz, 2))


def roof_triangles(poly, top, base, edges):
    """Keep the measured changes in roof height, including ridge and spire peaks."""
    from scipy.spatial import Delaunay
    a, b, c, d = poly.bounds
    x, y = np.meshgrid(np.arange(a, c, 1.5), np.arange(b, d, 1.5))
    interior = poly.buffer(-.8)
    inside = sh.contains_xy(interior, x, y)
    xy = np.vstack((list(edges), np.c_[x[inside], y[inside]]))
    heights = np.maximum(base + 3, top.sample(*xy.T))
    heights[:len(edges)] = list(edges.values())
    # Add the largest residuals first. A plane needs no internal edges.
    from scipy.interpolate import LinearNDInterpolator
    chosen = np.arange(len(xy)) < len(edges)
    while not chosen.all():
        estimate = LinearNDInterpolator(xy[chosen], heights[chosen])(xy)
        error = np.abs(heights - estimate)
        error[chosen] = 0
        if not np.isfinite(error).all():
            raise ValueError("Roof samples outside the footprint hull")
        if error.max() <= .65:
            break
        chosen[error >= max(.65, error.max() * .85)] = True
    xy, heights = xy[chosen], heights[chosen]
    tris = Delaunay(xy).simplices
    ok = sh.covered_by(sh.polygons(xy[tris]), poly)
    pieces = sh.polygons(xy[tris[ok]])
    rest = poly.difference(sh.union_all(pieces))
    for tri in np.c_[xy, heights][tris[ok]]:
        yield tri
    for part in sh.get_parts(sh.constrained_delaunay_triangles(rest)):
        pts = np.asarray(sh.orient_polygons(part).exterior.coords)[:3]
        yield np.c_[pts, [edges.get(tuple(p), max(base + 3, float(top.sample(*p[None].T)[0]))) for p in pts]]


def export(folder):
    """Emit V2's native geometry, wall photos and photo-paint triangles in an isolated data root."""
    if (data_root() != REPO / "data" or not (data_root() / "PRIVATE_OBJ_PILOT").is_file()
            or folder.resolve() != REPO / "sample"):
        raise ValueError("Use an isolated pilot workspace")
    geometry = json.loads((folder / "geometry.json").read_text())
    walls = json.loads((folder / "walls.json").read_text())
    origin = np.array(geometry["origin"])
    top = Grid(np.load(folder / "surface.npy"), *origin, .25)
    with np.load(folder / "plan.npz") as plan:
        Image.fromarray(plan["rgb"][::-1]).save(folder / "roof.png")
    archive = data_root() / "raw" / BATI
    paint = data_root() / "work/buildings.npz"
    if archive.exists() or paint.exists() or paint.is_symlink() or archive.is_symlink():
        raise FileExistsError("Use a fresh input directory")
    from v2.data.scene.buildings import BLDG, GML
    from v2.data.scene.wallphotos import APP
    xml = [f'<root xmlns:b="{BLDG[1:-1]}" xmlns:g="{GML[1:-1]}" xmlns:a="{APP[1:-1]}">']
    textures, names, tris, tex, kinds, owners = [], ["roof.png"], [], [], [], []
    offset = np.r_[camera()["origin_en"], 0]

    def surface(kind, rings, texture=None, uv=None):
        tag = ["GroundSurface", "RoofSurface", "WallSurface"][kind]
        sid = f"{bid}-s{len(xml)-start}"
        xml.append(f'<b:{tag} g:id="{sid}"><g:Polygon>')
        for i, ring in enumerate(rings):
            side = "interior" if i else "exterior"
            coords = " ".join("%.5f" % n for n in ring[:, [1, 0, 2]].flat)
            xml.append(f'<g:{side}><g:LinearRing g:id="{sid}-{i}"><g:posList>{coords}</g:posList></g:LinearRing></g:{side}>')
        xml.append(f'</g:Polygon></b:{tag}>')
        if texture is None:
            return
        if kind == 2:
            coords = " ".join("%.7f" % n for n in uv.flat)
            textures.append(f'<a:ParameterizedTexture><a:imageURI>{names[texture]}</a:imageURI>'
                            f'<a:textureCoordinates ring="#{sid}-0">{coords}</a:textureCoordinates></a:ParameterizedTexture>')
        xyz, idx = triangulate(rings)
        for tri in np.c_[xyz - offset, uv[:-1]][idx.reshape(-1, 3)]:
            tris.append(tri)
            tex.append(texture)
            kinds.append(kind)
            owners.append(bi)

    for bi, house in enumerate(geometry["houses"]):
        poly, base = shape(house["poly"]), house["base"]
        bid = f"obj-{round(poly.centroid.x*100)}-{round(poly.centroid.y*100)}"
        start = len(xml)
        xml.append(f'<b:Building g:id="{bid}">')
        surface(0, [np.c_[r.coords, np.full(len(r.coords), base)] for r in [poly.exterior, *poly.interiors]])
        edges = {}
        for wi in house["walls"]:
            wall = walls[wi]
            a, b = wall["base"]
            h, k = wall["top"]
            edges[tuple(a[:2])] = h
            ring = np.array([a, b, [*b[:2], k], [*a[:2], h], a])
            uv = np.c_[[0, 1, 1, 0, 0], (ring[:, 2]-base)/wall["height"]]
            names.append(f"wall{wi}.png")
            surface(2, [ring], len(names)-1, uv)
        for tri in roof_triangles(poly, top, base, edges):
            ring = np.vstack([tri, tri[0]])
            surface(1, [ring], 0, (ring[:, :2]-origin)/(.25*len(top.z)))
        xml.append('</b:Building>')
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as out:
        for name in names:
            out.write(folder / name, name)
        out.writestr("private-obj.gml", "".join(xml + textures + ["</root>"]))
    with paint.open("xb") as f:
        np.savez(f, tris=np.array(tris, 'f4'), tri_tex=tex, tri_kind=kinds, tri_bld=owners,
                 textures=names)
    print(len(tris), "paint triangles,", len(names), "texture sheets")


if __name__ == "__main__":
    import sys
    {"prepare": prepare, "export": export}[sys.argv[1]](Path("sample"))
