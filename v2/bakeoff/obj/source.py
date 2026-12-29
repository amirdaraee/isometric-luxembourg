"""Private textured OBJ experiment (specs/obj.md). Run with pipeline's Python."""

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np


def chunks(stream):
    marker = b"\nusemtl "
    pos, tail = 0, b""
    while True:
        block = stream.read(16_000_000)
        data = tail + block
        start = 0
        while (end := data.find(marker, start + 1)) >= 0:
            if data.startswith(marker, start):
                yield pos + start, data[start:end]
            start = end
        pos += start
        tail = data[start:]
        if not block:
            if tail.startswith(marker):
                yield pos, tail
            break


def index(path, dest):
    """One linear pass. Each material in this export is a small self-contained mesh."""
    tmp = dest.with_suffix(".partial")
    with path.open("rb") as f, tmp.open("w") as out:
        print(path.stat().st_size, path.stat().st_mtime_ns, file=out)
        for start, data in chunks(f):
            v = data.find(b"\nv ")
            if v < 0 or b"\nf " not in data:
                continue
            x, y, z = map(float, data[v + 3 : data.index(b"\n", v + 3)].split())
            print(
                start,
                len(data),
                math.degrees(math.atan2(y, x)),
                math.degrees(math.atan2(z, math.hypot(x, y))),
                file=out,
            )
    tmp.replace(dest)


def parts(path, dest, lon, lat, radius):
    with dest.open() as idx, path.open("rb") as f:
        if idx.readline().split() != [str(path.stat().st_size), str(path.stat().st_mtime_ns)]:
            raise ValueError("Reindex changed OBJ")
        for line in idx:
            start, size, x, y = line.split()
            if math.hypot((float(x) - lon) * 72200, (float(y) - lat) * 111200) <= radius:
                f.seek(int(start))
                yield f.read(int(size))


def mesh(data):
    """The exporter pairs each position with a UV at the same global index."""
    name = data.split(b"\n", 2)[1].split()[1].decode()

    def values(tag, n):
        raw = data.split(tag, 1)[1].split(b"\n#", 1)[0].replace(tag, b" ")
        return np.fromstring(raw, sep=" ").reshape(-1, n)

    xyz = values(b"\nv ", 3)
    uv = values(b"\nvt ", 2)
    raw = data.split(b"\n# faces\n")[1].replace(b"f ", b" ").replace(b"/", b" ")
    indices = np.fromstring(raw, sep=" ", dtype=np.int64).reshape(-1, 3)
    if not np.array_equal(indices[:, 0], indices[:, 1]) or len(uv) != len(xyz):
        raise ValueError(f"{name}: position and UV indices differ")
    faces = indices[:, 0].reshape(-1, 3) - indices[:, 0].min()
    if faces.max() >= len(xyz):
        raise ValueError(f"{name}: cross-material face")
    return name, xyz, uv, faces


def sample(root, dest, out, lon, lat, radius, *, grid=None, collect=None):
    import moderngl as gl
    import pyproj
    from PIL import Image

    T = pyproj.Transformer.from_crs(4326, 2169, always_xy=True)
    e, n = T.transform(lon, lat)
    with (root / "texture-map.csv").open() as f:
        paths = {Path(r["original_texture"]).stem: root / r["organized_texture"] for r in csv.DictReader(f)}
    ctx = gl.create_standalone_context(require=410)
    shader = ctx.program(
        vertex_shader="""#version 410
    in vec3 p; in vec2 uv; out vec2 t; out float height;
    uniform vec2 axis,org,wh; uniform float z; uniform bool plan;
    void main(){
      t=uv; height=p.z; vec2 q=p.xy-org;
      gl_Position=plan ? vec4(q/wh,-p.z/512.,1.):
        vec4(vec2(dot(q,axis),p.z-z)*2./wh-1.,dot(q,vec2(-axis.y,axis.x))/2.5,1.);
    }""",
        fragment_shader="""#version 410
    uniform sampler2D tex; in vec2 t; in float height; out vec4 col;
    void main(){col=vec4(texture(tex,t).rgb,height);}""",
    )
    ctx.enable(gl.DEPTH_TEST)
    if grid is not None:
        e, n = grid
    side = radius * (4 if grid is not None else 8)
    fb = ctx.simple_framebuffer((side, side), components=4, dtype="f4")
    fb.use()
    fb.clear()
    shader["plan"].value = True
    shader["wh"].value = (radius, radius)
    objects = []
    for data in parts(root / "model.obj", dest, lon, lat, radius * 1.42 + 55):
        name, P, U, F = mesh(data)
        x, y, z = P.T
        east, north = T.transform(np.degrees(np.arctan2(y, x)), np.degrees(np.arctan2(z, np.hypot(x, y))))
        V = np.c_[east - e, north - n, np.linalg.norm(P, axis=1) - 6371010]
        lo, hi = V.min(0), V.max(0)
        if (lo[:2] > radius).any() or (hi[:2] < -radius).any():
            continue
        with Image.open(paths[name]) as src:
            im = src.convert("RGB").transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        tex = ctx.texture(im.size, 3, im.tobytes())
        tex.use()
        buf = ctx.buffer(np.c_[V, U][F].astype("f4"))
        vao = ctx.simple_vertex_array(shader, buf, "p", "uv")
        vao.render()
        if grid is not None:
            vao.release()
            buf.release()
            tex.release()
        else:
            objects.append((lo, hi, tex, buf, vao))
    img = np.frombuffer(fb.read(components=4, dtype="f4"), "f4").reshape(side, side, 4)
    if grid is not None:
        ctx.release()
        return img
    if collect is None and np.mean(img[:, :, 3] == 0) > 0.01:
        raise ValueError(f"Incomplete mesh coverage: {np.mean(img[:, :, 3] == 0)} missing")
    if collect is None:
        np.savez(out / "plan.npz", en=[e, n], rgb=(img[:, :, :3] * 255).astype("u1"), height=img[:, :, 3])
    print(len(objects), "materials", flush=True)
    if not (out / "walls.json").exists():
        return
    shader["plan"].value = False
    for i, w in enumerate(json.loads((out / "walls.json").read_text())):
        a, b = np.array(w["base"]) - [e, n, 0]
        W, H = round(w["length"] * 16), round(w["height"] * 16)
        if W < 23 or H < 40:
            continue
        f = ctx.simple_framebuffer((W, H))
        f.use()
        f.clear()
        shader["org"].value = tuple(a[:2])
        shader["axis"].value = (-w["normal"][1], w["normal"][0])
        shader["wh"].value = (W / 16, H / 16)
        shader["z"].value = a[2] - w["dz"]
        for lo, hi, tex, buf, vao in objects:
            if (
                lo[0] > max(a[0], b[0]) + 3
                or hi[0] < min(a[0], b[0]) - 3
                or lo[1] > max(a[1], b[1]) + 3
                or hi[1] < min(a[1], b[1]) - 3
            ):
                continue
            tex.use()
            vao.render()
        im = Image.frombytes("RGB", f.size, f.read()).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        f.release()
        if collect is None:
            im.save(out / f"wall{i}.png")
        else:
            collect(i, im)


if __name__ == "__main__" and sys.argv[1] == "index":
    index(Path(sys.argv[2]) / "model.obj", Path(sys.argv[3]))

if __name__ == "__main__" and sys.argv[1] == "sample":
    sample(*map(Path, sys.argv[2:5]), *map(float, sys.argv[5:7]), int(sys.argv[7]))
