"""The state model's own photos seen by the map's camera, cleaned into paint (spec: v2/docs/specs/photo-paint.md).

Run by photopaint.py in v1's environment (moderngl and OpenCV): python photo_paint_gl.py <spec.json>. It writes
  paint.png   the paint (RGB) of every surface of the buildings, seen in the art camera's pixels
  body.png    each surface's own plain colour, the same pixels
  depth.npy   how far the surface painted lies (m, float32; inf where there is no building)

1. Haze. The photos were taken from the air: their blacks are lifted and blue. Each channel is stretched from the
   haze's level to the brightest render's (`lo`, `hi`), and the colour the haze washed out is brought back (`sat`).
2. The photo's own light. A building's faces were lit differently when the plane passed. Each plane's body colour (the
   lighter half of its pixels) is brought to the building's best lit plane of its kind, by a gain within bounds, so
   the map's own sun does the lighting.
3. Trees and cars in front of a wall. Green on a wall is not the wall: it takes the wall's body colour.
4. Paint. Colours near the body become it (a plain wall is one clean fill), the rest is smoothed inside its edges and
   the edges are sharpened: what is left are a front's windows, mouldings, seams and rooflights as patches of colour.
"""
import json
import math
import sys
from pathlib import Path

import cv2
import moderngl
import numpy as np

VS = """#version 410
in vec3 p; in vec2 uv; in vec3 gain; in vec3 body; in float wall;
uniform vec4 frame; uniform vec2 dr; uniform vec4 ax;
out vec2 vuv; out vec3 vg; out vec3 vb; out float vd; out float vw;
void main(){
  float u = p.x*ax.x + p.y*ax.y, f = p.x*ax.z + p.y*ax.w;
  float sy = f*0.5 + p.z*0.8660254037844386, d = f*0.8660254037844386 - p.z*0.5;
  gl_Position = vec4((u-frame.x)/(frame.z-frame.x)*2.-1., (sy-frame.y)/(frame.w-frame.y)*2.-1., (d-dr.x)/(dr.y-dr.x)*2.-1., 1.);
  vuv = uv; vg = gain; vb = body; vd = d; vw = wall;
}"""
FS = """#version 410
in vec2 vuv; in vec3 vg; in vec3 vb; in float vd; in float vw;
uniform sampler2D t; uniform float tex; uniform vec3 lo; uniform vec3 hi; uniform float sat; uniform float cool; uniform float gam;
layout(location=0) out vec4 c; layout(location=1) out vec4 b; layout(location=2) out vec4 z;
void main(){
  vec3 a = clamp((texture(t, vuv).rgb - lo) / (hi - lo), 0., 1.);
  float l = (a.r+a.g+a.b)/3.;
  // a warm colour gets back what the haze took; a cool one is mostly the sky's, and is held back
  float warm = smoothstep(-.03, .04, a.r - a.b);
  a = pow(clamp(l + (a-l)*mix(cool, sat, warm), 0., 1.), vec3(gam)) * vg;
  // blue shade the photo holds inside a plane (a chimney's, a neighbour's): lifted towards the lit colour
  float dark = 1. - smoothstep(.12, .42, l), blue = smoothstep(1.02, 1.30, a.b/max(a.r, .02));
  a = mix(a, a*vec3(1.75, 1.5, 1.2) + .03, dark*blue*(1.-vw)*.8);
  c = vec4(clamp(mix(vb, a, tex), 0., 1.), 1.);
  b = vec4(vb, vw > .5 ? 1. : .5); z = vec4(vd, 0., 0., 1.);
}"""


def graded(a, p):
    lo, hi = np.array(p["lo"]), np.array(p["hi"])
    a = np.clip((a - lo) / (hi - lo), 0, 1)
    m = a.mean(-1, keepdims=True)
    t = np.clip((a[..., :1] - a[..., 2:] + 0.03) / 0.07, 0, 1)
    t = t * t * (3 - 2 * t)
    return np.clip(m + (a - m) * (p["cool"] + (p["sat"] - p["cool"]) * t), 0, 1) ** p["gamma"]


def main():
    spec = json.loads(Path(sys.argv[1]).read_text())
    p, out = spec["params"], Path(spec["out"])
    sys.path.insert(0, spec["pipeline"])
    import render as v1
    v1.MAX_TEX = 4096
    ctx = moderngl.create_standalone_context()
    ctx.enable(moderngl.DEPTH_TEST)
    x0, y0, x1, y1 = spec["art_px"]
    mpp, sx0, sy1, ax = spec["mpp"], spec["sx0"], spec["sy1"], spec["axes"]
    W, H, ss = x1 - x0, y1 - y0, p["supersample"]
    fr = (sx0 + x0 * mpp, sy1 - y1 * mpp, sx0 + x1 * mpp, sy1 - y0 * mpp)
    d = np.load(spec["buildings"])
    T, tex, kind, bld, names = d["tris"], d["tri_tex"], d["tri_kind"], d["tri_bld"], d["textures"]
    u = T[..., 0] * ax[0] + T[..., 1] * ax[1]
    sy = (T[..., 0] * ax[2] + T[..., 1] * ax[3]) * 0.5 + T[..., 2] * math.cos(math.radians(30))
    m = (u.max(1) > fr[0]) & (u.min(1) < fr[2]) & (sy.max(1) > fr[1]) & (sy.min(1) < fr[3]) & (kind != 0)
    T, tex, kind, bld = T[m].astype(np.float64), tex[m], kind[m], bld[m]
    n = np.cross(T[:, 1, :3] - T[:, 0, :3], T[:, 2, :3] - T[:, 0, :3])
    area = np.linalg.norm(n, axis=1) / 2
    n = n / np.maximum(2 * area, 1e-9)[:, None]
    upright = np.abs(n[:, 2]) < 0.3
    texs = v1.Textures(ctx, names)

    # every triangle's colours at a few places; every plane's body colour
    rng = np.random.default_rng(7)
    r1, r2 = np.sqrt(rng.random(48)), rng.random(48)
    bar = np.column_stack([1 - r1, r1 * (1 - r2), r1 * r2])
    import io
    from PIL import Image
    samples = np.full((len(T), 48, 3), np.nan)
    for ti in np.unique(tex[tex >= 0]):
        im = np.asarray(Image.open(io.BytesIO(texs.zip.read(str(names[ti])))).convert("RGB"))
        g = np.flatnonzero(tex == ti)
        q = np.einsum("sk,tkc->tsc", bar, T[g][:, :, 3:5])
        px = np.clip((np.mod(q[..., 0], 1.0) * im.shape[1]).astype(int), 0, im.shape[1] - 1)
        py = np.clip(((1 - np.mod(q[..., 1], 1.0)) * im.shape[0]).astype(int), 0, im.shape[0] - 1)
        samples[g] = im[py, px] / 255.0
    S = graded(samples, p)
    key = np.column_stack([bld, upright, np.round(n[:, 0] * 8), np.round(n[:, 1] * 8), np.round(np.abs(n[:, 2]) * 8),
                           np.round((n * T[:, 0, :3]).sum(1) * 2)]).astype(np.int64)
    _, plane = np.unique(key, axis=0, return_inverse=True)
    plane = plane.ravel()
    body, size, up = {}, {}, {}
    for k in np.unique(plane):
        g = np.flatnonzero(plane == k)
        size[k], up[k] = area[g].sum(), bool(upright[g[0]])
        w = np.repeat(area[g], 48)
        c = S[g].reshape(-1, 3)
        ok = np.isfinite(c[:, 0])
        green = (c[:, 1] > c[:, 0] * 1.07) & (c[:, 1] > c[:, 2] * 1.2)
        if (ok & ~green).sum() >= 12:
            ok &= ~green
        if not ok.any():
            continue
        c, w = c[ok], w[ok]
        l = c.mean(1)
        o = np.argsort(l)
        cw = np.cumsum(w[o]) / w.sum()
        sel = o[(cw > 0.5) & (cw < 0.93)] if len(o) > 6 else o
        body[k] = np.median(c[sel], axis=0) if len(sel) else np.median(c, axis=0)
    gain = np.ones((len(T), 3))
    flat = np.zeros((len(T), 3))
    of_b = {}
    for k in np.unique(plane):
        of_b.setdefault(int(bld[np.flatnonzero(plane == k)[0]]), []).append(k)
    for ks in of_b.values():
        for wall in (True, False):
            g = [k for k in ks if up[k] == wall]
            big = sorted((k for k in g if k in body and size[k] >= p["ref_min_m2"]), key=lambda k: -body[k].mean())
            if not big:
                big = sorted((k for k in g if k in body), key=lambda k: -size[k])[:1]
            # the lit colour: the brighter planes that hold a fifth of the building's, by area
            tot, acc, ref = sum(size[k] for k in big) or 1.0, 0.0, []
            for k in big:
                ref.append(k); acc += size[k]
                if acc > 0.2 * tot:
                    break
            rf = np.average([body[k] for k in ref], axis=0, weights=[size[k] for k in ref]) if ref else \
                np.array(p["no_photo_wall"] if wall else p["no_photo_roof"])
            hi = p["wall_gain"] if wall else p["roof_gain"]
            for k in g:
                t = plane == k
                if k in body:
                    # a plane in shade is bluer than the lit one; one as warm as it is another material (a sandstone
                    # front, a brick one) and stays as it is
                    cooler = (rf[0] / max(rf[2], 0.05)) - (body[k][0] / max(body[k][2], 0.05))
                    r = np.clip(rf / np.maximum(body[k], 0.05), 1 / hi, hi) ** float(np.clip(cooler / 0.12, 0, 1))
                    r = r ** (p["wall_even"] if wall else p["roof_even"])
                    gain[t], flat[t] = r, np.clip(body[k] * r, 0, 1)
                else:
                    flat[t] = rf
    o = np.lexsort((plane, tex))
    T, tex, gain, flat, upright = T[o], tex[o], gain[o], flat[o], upright[o]
    vert = np.concatenate([T, np.repeat(gain[:, None], 3, 1), np.repeat(flat[:, None], 3, 1),
                           np.repeat(upright[:, None, None].astype(float), 3, 1)], axis=2).astype("f4")
    prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
    prog["dr"].value = (-30000, 30000)
    prog["ax"].value = tuple(ax)
    for a, b in (("lo", tuple(p["lo"])), ("hi", tuple(p["hi"])), ("sat", p["sat"]), ("cool", p["cool"]), ("gam", p["gamma"])):
        prog[a].value = b
    vao = ctx.vertex_array(prog, [(ctx.buffer(vert.tobytes()), "3f 2f 3f 3f 1f", "p", "uv", "gain", "body", "wall")])
    paint, bodyim = np.zeros((H, W, 3), np.uint8), np.zeros((H, W, 4), np.uint8)
    depth = np.full((H, W), np.inf, np.float32)
    B, pad = 1024, 32                                    # blocks, each with a margin, so no seam shows between them
    cut = np.r_[0, np.flatnonzero(tex[1:] != tex[:-1]) + 1, len(tex)]
    bu, bs = u[m][o], sy[m][o]
    S_ = (B + 2 * pad)
    att = [ctx.texture((S_ * ss, S_ * ss), 4), ctx.texture((S_ * ss, S_ * ss), 4), ctx.texture((S_ * ss, S_ * ss), 4, dtype="f4")]
    fb = ctx.framebuffer(att, ctx.depth_renderbuffer((S_ * ss, S_ * ss)))
    for by in range(0, H, B):
        for bx in range(0, W, B):
            f = (fr[0] + (bx - pad) * mpp, fr[3] - (by + B + pad) * mpp, fr[0] + (bx + B + pad) * mpp, fr[3] - (by - pad) * mpp)
            prog["frame"].value = f
            see = (bu.max(1) > f[0]) & (bu.min(1) < f[2]) & (bs.max(1) > f[1]) & (bs.min(1) < f[3])
            fb.use()
            ctx.clear(0, 0, 0, 0)
            for a, b in zip(cut[:-1], cut[1:]):
                if not see[a:b].any():
                    continue
                q = int(tex[a])
                prog["tex"].value = 1.0 if q >= 0 else 0.0
                (texs.get(q) if q >= 0 else texs.colour((200, 200, 200))).use(0)
                vao.render(vertices=int(b - a) * 3, first=int(a) * 3)
            N = S_ * ss
            c = np.frombuffer(att[0].read(), np.uint8).reshape(N, N, 4)[::-1].astype(np.float32)
            bd = np.frombuffer(att[1].read(), np.uint8).reshape(N, N, 4)[::-1]
            z = np.frombuffer(att[2].read(), np.float32).reshape(N, N, 4)[::-1]
            hit = c[..., 3:] / 255.0
            cov = cv2.resize(hit[..., 0], (S_, S_), interpolation=cv2.INTER_AREA)
            col = cv2.resize(c[..., :3] * hit, (S_, S_), interpolation=cv2.INTER_AREA) / np.maximum(cov, 1e-3)[..., None]
            mid = ss // 2
            bd, z, on = bd[mid::ss, mid::ss], z[mid::ss, mid::ss, 0], hit[mid::ss, mid::ss, 0] > 0
            col = brush(col, bd, on, p)
            y2, x2 = min(B, H - by), min(B, W - bx)
            sl = (slice(pad, pad + y2), slice(pad, pad + x2))
            paint[by:by + y2, bx:bx + x2] = col[sl]
            tone = np.where(bd[..., 3:] > 200, np.array(p["wall_tone"]), np.array(p["roof_tone"]))
            bodyim[by:by + y2, bx:bx + x2, :3] = np.clip(bd[..., :3] * tone, 0, 255)[sl]
            depth[by:by + y2, bx:bx + x2] = np.where(on, z, np.inf)[sl]
    cv2.imwrite(str(out / "paint.png"), paint[:, :, ::-1])
    cv2.imwrite(str(out / "body.png"), bodyim[:, :, 2::-1])
    np.save(out / "depth.npy", depth)
    print(json.dumps({"planes": len(body), "buildings": len(of_b), "triangles": len(T)}))


def brush(col, bd, on, p):
    """Rules 3 and 4 on one block: (H, W, 3) 0..255 float -> uint8."""
    b = bd[..., :3].astype(np.float32)
    wall = bd[..., 3] > 200
    c = np.clip(col, 0, 255).astype(np.float32)
    r, g, bl = c[..., 0], c[..., 1], c[..., 2]
    away = np.abs(c - b).max(-1)
    green = (wall & on & (g > r * 1.01) & (g > bl * 1.2) & (away > 14)).astype(np.uint8)
    green = cv2.morphologyEx(green, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    round_ = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))      # noqa: E731
    green = cv2.morphologyEx(green, cv2.MORPH_CLOSE, round_(17))
    _, part, stats, _ = cv2.connectedComponentsWithStats(green)
    green = (green > 0) & (stats[part, cv2.CC_STAT_AREA] >= p["tree_px"])        # a tree, not a green-tinted pane
    green = cv2.dilate(green.astype(np.uint8), round_(9)) * wall
    # a shadow the photo holds on a roof: dark, bluer than the roof, and wider than a rooflight
    l, lb = c.mean(-1), b.mean(-1)
    shade = (~wall & on & (l < lb * 0.72) & (bl > r * 1.12)).astype(np.uint8)
    shade = cv2.morphologyEx(shade, cv2.MORPH_OPEN, round_(p["shadow_px"]))
    # what is left of its blue at the edges, and its slivers: a dark teal no roof has
    teal = (~wall & on & (l < lb * 0.85) & (bl > r * 1.35) & (g > r * 1.25)).astype(np.uint8)
    shade = cv2.dilate(np.maximum(shade, teal), round_(7)) * (~wall)
    c = np.where(shade[..., None] > 0, b, c)
    c = np.where(green[..., None] > 0, b, c)
    x = np.where(on[..., None], c, b).astype(np.uint8)
    for _ in range(p["smooth"]):
        x = cv2.bilateralFilter(x, 7, p["smooth_tone"], 3)
    x = cv2.pyrMeanShiftFiltering(x, 4, p["patch_tone"], maxLevel=0).astype(np.float32)
    far = np.abs(x - b).max(-1)
    lo, hi = np.where(wall, p["wall_plain"][0], p["roof_plain"][0]), np.where(wall, p["wall_plain"][1], p["roof_plain"][1])
    t = np.clip((far - lo) / np.maximum(hi - lo, 1e-3), 0, 1)
    t = np.where(wall, p["wall_keep"], p["roof_keep"]) * (1 - t) + t
    x = b + (x - b) * t[..., None]
    x = x * np.where(wall[..., None], np.array(p["wall_tone"], np.float32), np.array(p["roof_tone"], np.float32))
    x = x + p["sharpen"] * (x - cv2.GaussianBlur(x, (0, 0), 1.5))
    return np.clip(x, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    main()
