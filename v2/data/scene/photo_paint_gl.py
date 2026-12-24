"""The state model's own photos seen by the map's camera, cleaned into paint (spec: v2/docs/specs/photo-paint.md).

Run by photopaint.py in v1's environment (moderngl and OpenCV): python photo_paint_gl.py <spec.json>. It writes
  paint.png   the paint (RGB) of every surface of the buildings, seen in the art camera's pixels
  body.png    each surface's own plain colour, the same pixels
  depth.npy   how far the surface painted lies (m, float32; inf where there is no building)

1. Haze. The photos were taken from the air: their blacks are lifted and blue. Each channel is stretched from the
   haze's level to the brightest render's (`lo`, `hi`), and the colour the haze washed out is brought back (`sat`).
2. The photo's own light. A building's faces were lit differently when the plane passed. Each plane's body colour (the
   most common of the pixels the map sees) is brought to the building's best lit plane of its kind, by a gain within bounds, so
   the map's own sun does the lighting.
3. Trees and cars in front of a wall. Green on a wall is not the wall: it takes the wall's body colour.
4. Clean surfaces (shapes). A plane is one flat colour, its body's. What differs enough and is large enough to be a
   thing (a rooflight, a glass or a zinc part, a terrace, a stone ground floor) is one flat shape on it, its outline
   drawn straight, its colour its own median. Stains, specks and the photo's grain are gone (the owner, 23 Dec 2026, of
   the smoothed photo: "too much like a photo").
   Walls keep none: their windows are drawn (drawn.py), and a photo's own beside them read as grey patches.
"""
import json
import math
import sys
from pathlib import Path

import cv2
import moderngl
import numpy as np

VS = """#version 410
in vec3 p; in vec2 uv; in vec3 gain; in vec3 body; in float wall; in float plane;
uniform vec4 frame; uniform vec2 dr; uniform vec4 ax;
out vec2 vuv; out vec3 vg; out vec3 vb; out float vd; out float vw; flat out float vp;
void main(){
  float u = p.x*ax.x + p.y*ax.y, f = p.x*ax.z + p.y*ax.w;
  float sy = f*0.5 + p.z*0.8660254037844386, d = f*0.8660254037844386 - p.z*0.5;
  gl_Position = vec4((u-frame.x)/(frame.z-frame.x)*2.-1., (sy-frame.y)/(frame.w-frame.y)*2.-1., (d-dr.x)/(dr.y-dr.x)*2.-1., 1.);
  vuv = uv; vg = gain; vb = body; vd = d; vw = wall; vp = plane;
}"""
FS = """#version 410
in vec2 vuv; in vec3 vg; in vec3 vb; in float vd; in float vw; flat in float vp;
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
  b = vec4(vb, vw > .5 ? 1. : .5); z = vec4(vd, vp + 1., 0., 1.);
}"""


def seen_round(draw, T, mpp, nrm):
    """The pixels of the four views, one after another: (colours, surface numbers, wall or not). `nrm`, the surfaces'
    normals, are turned outward in place: a wall is seen from the side it faces, and the model does not say which. A building's colours
    are the same from every side, and its sunny side tells the colour of the one in shade."""
    r = math.sqrt(0.5)
    out, facing = [], np.zeros(len(nrm))
    for ax in ((r, r, -r, r), (-r, r, -r, -r), (-r, -r, r, -r), (r, -r, r, r)):
        u = T[..., 0] * ax[0] + T[..., 1] * ax[1]
        sy = (T[..., 0] * ax[2] + T[..., 1] * ax[3]) * 0.5 + T[..., 2] * math.cos(math.radians(30))
        W, H = int((u.max() - u.min()) / mpp) + 2, int((sy.max() - sy.min()) / mpp) + 2
        c, _, k, w = draw(ax, (u.min(), sy.min(), u.min() + W * mpp, sy.min() + H * mpp), W, H, 2)
        on = k > 0
        out.append((c[on], k[on], w[on]))
        facing -= np.bincount(k[on] - 1, minlength=len(nrm)) * (nrm[:, 0] * ax[2] + nrm[:, 1] * ax[3])
    nrm[(facing < 0) & (np.abs(nrm[:, 2]) < 0.3)] *= -1
    nrm[(nrm[:, 2] < 0) & (np.abs(nrm[:, 2]) >= 0.3)] *= -1
    return [np.concatenate(x) for x in zip(*out)]


def body_colours(col, planes, walls, plane, bld, upright, nrm, p):
    """Rule 2, from the pixels the map's camera sees: {surface: (its plain colour, the gain that gives it)}. A
    surface's own colour is its most common one, a lit pixel counting for more than a dark one."""
    flat = planes.ravel()
    o = np.argsort(flat, kind="stable")
    o = o[np.searchsorted(flat[o], 1):]
    ks, start = np.unique(flat[o], return_index=True)
    px = col.reshape(-1, 3)
    own = {}
    for k, g in zip(ks, np.split(o, start[1:])):
        if len(g) < p["body_min_px"]:
            continue
        c = px[g[:: max(1, len(g) // 20000)]].astype(np.float32) / 255
        if walls.ravel()[g[0]]:
            leaf = (c[:, 1] > c[:, 0] * 1.03) & (c[:, 1] > c[:, 2] * 1.2)
            leaf |= (c.mean(1) < 0.4) & (c[:, 1] > c[:, 0] * 0.93) & (c[:, 1] > c[:, 2] * 1.2)      # leaves in shade: olive
            if (~leaf).sum() <= 0.15 * len(c):
                continue                                 # a photo of the tree before it: the wall takes its building's colour
            c = c[~leaf]
        q = np.floor(c * 16).astype(int)
        w = 0.35 + c.mean(1)
        code = q[:, 0] * 289 + q[:, 1] * 17 + q[:, 2]
        h = np.bincount(code, weights=w)
        m = np.argmax(h)
        near = np.abs(c - (np.array([m // 289, m // 17 % 17, m % 17]) + 0.5) / 16).max(1) < 0.075
        v = np.median(c[near], axis=0) if near.any() else np.median(c, axis=0)
        if v.mean() > p["body_least"][0 if walls.ravel()[g[0]] else 1]:                   # darker is a gap no light reached, not a colour
            own[int(k) - 1] = v
    size = np.bincount(flat, minlength=int(plane.max()) + 2)[1:]            # what is seen of each, px
    first = np.unique(plane, return_index=True)[1]
    out, of_b, raised = {}, {}, {}
    for i in first:
        of_b.setdefault((int(bld[i]), bool(upright[i])), []).append(int(plane[i]))
    # the photos were taken on a sunny morning: which surfaces stood in their own shade, and what that took from them,
    # per channel (over all buildings: the lit side's colour over the shaded one's)
    up = np.zeros(len(nrm), bool)
    up[plane[upright]] = True
    dim = nrm @ np.asarray(p["photo_sun"]) < np.where(up, p["photo_shade_wall"], p["photo_shade"])
    took = {}
    for (_, wall), g in of_b.items():
        a, b = ([k for k in g if k in own and size[k] >= p["ref_min_px"] and dim[k] == t] for t in (False, True))
        if a and b:
            took.setdefault(wall, []).append(np.median([own[k] for k in a], axis=0) / np.median([own[k] for k in b], axis=0))
    took = {w: np.maximum(np.median(x, axis=0), 1) for w, x in took.items() if len(x) >= 5}
    for (_, wall), g in of_b.items():
        big = sorted((k for k in g if k in own and size[k] >= p["ref_min_px"] and not dim[k]), key=lambda k: -own[k].mean())
        if not big:                                      # no sunny side: the shaded ones, given back what the shade took
            for k in (k for k in g if k in own and dim[k]):
                own[k] = np.clip(own[k] * took.get(wall, 1), 0, 0.92)
                own[k][2] = min(own[k][2], own[k][0] * (0.92 if wall else 1.08))
                own[k][1] = min(own[k][1], own[k][0] * (0.98 if wall else 1.08))
                raised[k] = took.get(wall, np.ones(3))
            big = sorted((k for k in g if k in own and size[k] >= p["ref_min_px"]), key=lambda k: -own[k].mean())
        if not big:
            big = sorted((k for k in g if k in own), key=lambda k: -size[k])[:1]
        # the lit colour: the brighter surfaces that hold a quarter of what is seen of the building
        tot, acc, ref = sum(size[k] for k in big) or 1.0, 0.0, []
        for k in big:
            ref.append(k)
            acc += size[k]
            if acc > 0.25 * tot:
                break
        rf = np.average([own[k] for k in ref], axis=0, weights=[size[k] for k in ref]) if ref else \
            np.array(p["no_photo_wall"] if wall else p["no_photo_roof"])
        # a dark wall is dark, not shaded, when two walls towards different sides of the sun are: one alone may stand in
        # a neighbour's shade, or the valley's
        sun = [k for k in g if wall and k in own and size[k] >= p["dark_wall_px"] and not dim[k] and own[k].mean() < p["dark_wall"]]
        dark = {a for a in sun for b in sun if nrm[a] @ nrm[b] < 0.7 and np.abs(own[a] - own[b]).max() < 0.12}
        if wall and ref and rf.mean() < p["dark_wall"] and not dark:
            rf = rf * max(1.0, min(float(np.mean(took.get(wall, 1))), p["shade_lift_to"] / max(rf.mean(), 0.05)))
            rf = np.minimum(rf, rf[0] * np.array([1, 0.98, 0.92]))      # the sky's blue and the trees' green, lifted with it
        hi = p["wall_gain"] if wall else p["roof_gain"]
        for k in g:
            if k not in own:
                out[k] = (rf, np.ones(3))
                continue
            if k in dark or (dark and dim[k] and own[k].mean() < p["dark_wall"]):
                out[k] = (own[k], np.ones(3))
                continue
            tint = np.abs(own[k] / max(own[k].mean(), 0.05) - rf / max(rf.mean(), 0.05)).max()
            if wall and own[k].mean() < rf.mean() and tint < p["same_tint"]:
                # darker and of the same tint: the same wall in some shade, its own or a neighbour's
                c = 0.85 * rf + 0.15 * own[k] * rf.mean() / max(own[k].mean(), 0.05)
                out[k] = (c, np.clip(c / np.maximum(own[k], 0.05), 0.4, 3.5))
                continue
            if dim[k] and k not in raised and ref:
                # in its own shade: given back what the shade took; unless that is clearly warmer than the sunny side
                # (another material), it is the sunny side's colour
                c = np.clip(own[k] * took.get(wall, 1), 0, 0.95)
                warmer = c[0] / max(c[2], 0.05) - rf[0] / max(rf[2], 0.05)
                t = float(np.clip((warmer - 0.15) / 0.25, 0, 1)) * (1 if size[k] >= p["small_wall_px"] else 0.3)
                even = c * rf.mean() / max(c.mean(), 0.05)
                c = np.clip(rf * (1 - t) + (0.5 * c + 0.5 * even) * t, 0, 1)
                out[k] = (c, np.clip(c / np.maximum(own[k], 0.05), 0.4, 3.5))
                continue
            # a surface in shade is bluer than the lit one; one as warm as it is another material (a sandstone front,
            # a brick one) and stays as it is
            cooler = (rf[0] / max(rf[2], 0.05)) - (own[k][0] / max(own[k][2], 0.05))
            r = np.clip(rf / np.maximum(own[k], 0.05), 1 / hi, hi) ** float(np.clip(cooler / 0.12, 0, 1))
            r = r ** (p["wall_even"] if wall else p["roof_even"])
            c = np.clip(own[k] * r, 0, 1)
            # a small wall (a dormer's front, a box's side) has too few pixels to tell its colour: mostly its building's
            if wall and size[k] < p["small_wall_px"] and np.abs((c - c.mean()) - (rf - rf.mean())).max() < 0.12:
                c = 0.25 * c + 0.75 * rf
                r = c / np.maximum(own[k], 0.05)
            out[k] = (c, r * raised.get(k, 1))
        if wall and ref:
            strays(out, g, size, rf, dark, p)
        if not wall:
            spires(out, g, size, nrm)
    return out


def spires(out, ks, size, nrm):
    """A spire is a few pixels wide on its photo, which is mostly what stood behind it: a steep part of a roof that
    came out paler or browner than the house's other roofs takes their colour. A dark or a green one stays as seen."""
    steep = [k for k in ks if abs(nrm[k][2]) < 0.3]
    rest = [k for k in ks if abs(nrm[k][2]) >= 0.3]
    if not steep or not rest:
        return
    o = sorted(rest, key=lambda k: np.mean(out[k][0]))
    ref = np.asarray(out[o[np.searchsorted(np.cumsum([size[k] for k in o]), 0.5 * sum(size[k] for k in o))]][0])
    for k in steep:
        c = np.asarray(out[k][0])
        if c.mean() > ref.mean() + 0.06 or c[0] - c[2] > ref[0] - ref[2] + 0.06:
            out[k] = (0.9 * ref, np.clip(0.9 * ref / np.maximum(c / np.maximum(out[k][1], 1e-3), 0.05), 0.3, 3.5))


def strays(out, ks, size, rf, dark, p):
    """A light house's wall that came out dark, or blue or green on a house that is neither, is a photo of something else (a neighbour's shade, a tree, the
    sky in a pane): it takes the house's colour, `rf`. Not where such walls are most of the house, nor brick and
    sandstone, light and warm; nor a house dark towards two sides of the sun (`dark`)."""
    odd = []
    for k in ks:
        c = np.asarray(out[k][0])
        drab = c.mean() < p["stray_dark"] and rf.mean() > c.mean() + 0.15
        cold = max(c[1], c[2]) > c[0] * 1.01 and max(c[1:]) / max(c[0], 0.05) - max(rf[1:]) / max(rf[0], 0.05) > 0.07 and max(rf[1:]) <= rf[0] * 1.03
        if k not in dark and (drab or cold) and not (c[0] >= 0.5 and c[0] - c[2] > 0.25):
            odd.append(k)
    if sum(size[k] for k in odd) <= p["stray_most"] * sum(size[k] for k in ks):
        for k in odd:
            out[k] = (rf, np.clip(rf / np.maximum(np.asarray(out[k][0]) / np.maximum(out[k][1], 1e-3), 0.05), 0.4, 3.5))


def by_direction(body, nrm, size, upright_planes, p):
    """How light the painted walls are by the way they face, eight directions: [[walls, median lightness], ...]. The
    paint holds no light of its own, so the way a wall faces must not show in it (photopaint.even)."""
    k = np.array([k for k in body if upright_planes[k] and size[k] >= p["ref_min_px"]], int)
    if not len(k):
        return [[0, 0.0]] * 8
    way = ((np.degrees(np.arctan2(nrm[k, 0], nrm[k, 1])) + 22.5) % 360 // 45).astype(int)
    light = np.array([np.mean(body[i][0]) for i in k])
    return [[int((way == w).sum()), round(float(np.median(light[way == w])), 3) if (way == w).any() else 0.0] for w in range(8)]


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
    m = np.isin(bld, np.unique(bld[m])) & (kind != 0)    # whole buildings: their surfaces are the same from every side
    T, tex, kind, bld = T[m].astype(np.float64), tex[m], kind[m], bld[m]
    n = np.cross(T[:, 1, :3] - T[:, 0, :3], T[:, 2, :3] - T[:, 0, :3])
    area = np.linalg.norm(n, axis=1) / 2
    n = n / np.maximum(2 * area, 1e-9)[:, None]
    upright = kind == 2                                  # the model says which: a spire's side is a roof, however steep
    texs = v1.Textures(ctx, names)

    plane = planes_of(T[..., :3], n, area, bld, upright)
    axes_ = plane_axes(T[..., :3], n, area, plane, ax, mpp)
    gain, flat = np.ones((len(T), 3)), np.zeros((len(T), 3))
    o = np.lexsort((plane, tex))
    T, tex, gain, flat, upright, plane = T[o], tex[o], gain[o], flat[o], upright[o], plane[o]
    vert = np.concatenate([T, np.repeat(gain[:, None], 3, 1), np.repeat(flat[:, None], 3, 1),
                           np.repeat(upright[:, None, None].astype(float), 3, 1),
                           np.repeat(plane[:, None, None].astype(float), 3, 1)], axis=2).astype("f4")
    prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
    prog["dr"].value = (-30000, 30000)
    for a, b in (("lo", tuple(p["lo"])), ("hi", tuple(p["hi"])), ("sat", p["sat"]), ("cool", p["cool"]), ("gam", p["gamma"])):
        prog[a].value = b
    vao = ctx.vertex_array(prog, [(ctx.buffer(vert.tobytes()), "3f 2f 3f 3f 1f 1f", "p", "uv", "gain", "body", "wall", "plane")])
    cut = np.r_[0, np.flatnonzero(tex[1:] != tex[:-1]) + 1, len(tex)]

    def draw(ax, fr, W, H, ss):
        """The photos seen by a camera: (paint, depth, surface numbers from 1, wall or not), (H, W)."""
        mpp = (fr[2] - fr[0]) / W
        prog["ax"].value = tuple(ax)
        bu = T[..., 0] * ax[0] + T[..., 1] * ax[1]
        bs = (T[..., 0] * ax[2] + T[..., 1] * ax[3]) * 0.5 + T[..., 2] * math.cos(math.radians(30))
        paint = np.zeros((H, W, 3), np.uint8)
        depth, planes = np.full((H, W), np.inf, np.float32), np.zeros((H, W), np.int32)
        walls = np.zeros((H, W), bool)
        B, pad = 1024, 32                                    # blocks, each with a margin, so no seam shows between them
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
                bd, pl, z, on = bd[mid::ss, mid::ss], z[mid::ss, mid::ss, 1], z[mid::ss, mid::ss, 0], hit[mid::ss, mid::ss, 0] > 0
                y2, x2 = min(B, H - by), min(B, W - bx)
                sl = (slice(pad, pad + y2), slice(pad, pad + x2))
                paint[by:by + y2, bx:bx + x2] = np.clip(col, 0, 255)[sl]
                planes[by:by + y2, bx:bx + x2] = np.where(on, np.round(pl), 0)[sl]
                walls[by:by + y2, bx:bx + x2] = (on & (bd[..., 3] > 200))[sl]
                depth[by:by + y2, bx:bx + x2] = np.where(on, z, np.inf)[sl]
        fb.release()
        for a in att:
            a.release()
        return paint, depth, planes, walls

    paint, depth, planes, walls = draw(ax, fr, W, H, ss)
    nrm = np.zeros((int(plane.max()) + 1, 3))
    np.add.at(nrm, plane, (n * area[:, None])[o])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-9)[:, None]
    seen4 = seen_round(draw, T, mpp * 2, nrm)
    body = body_colours(*seen4, plane, bld[o], upright, nrm, p)
    ups = np.zeros(len(nrm), bool)
    ups[plane[upright]] = True
    ways = by_direction(body, nrm, np.bincount(seen4[1].ravel(), minlength=len(nrm) + 1)[1:], ups, p)
    n = int(plane.max()) + 1
    B_, G_ = np.zeros((n + 1, 3), np.float32), np.ones((n + 1, 3), np.float32)
    for k, (c, r) in body.items():
        B_[k + 1], G_[k + 1] = np.asarray(c) * 255, r
    bodyim = B_[planes]
    seen = planes > 0
    paint = np.clip(paint * G_[planes], 0, 255)
    paint = brush(paint, np.concatenate([bodyim, np.where(walls, 255, 0)[..., None]], axis=2), seen, p)
    clean, kept = shapes(paint, bodyim[..., :3], planes, walls, axes_, p)
    tone = np.where(walls[..., None], np.array(p["wall_tone"], np.float32), np.array(p["roof_tone"], np.float32))
    for name, im in (("paint", clean), ("body", bodyim[..., :3])):
        cv2.imwrite(str(out / f"{name}.png"), np.clip(im * tone, 0, 255).astype(np.uint8)[:, :, ::-1])
    np.save(out / "depth.npy", depth)
    print(json.dumps({"planes": len(body), "buildings": len(np.unique(bld)), "triangles": len(T), "shapes": kept, "walls_by_direction": ways}))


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
    return cv2.pyrMeanShiftFiltering(x, 4, p["patch_tone"], maxLevel=0)


def planes_of(P, n, area, bld, upright):
    """A number for every triangle: the flat surface it is part of. Measured from its building's own middle (a national
    coordinate times a rounded normal parts the triangles of one wall); the greatest triangle left starts a surface.
    A roof and a wall are never one: a spire's side is nearly in line with the tower wall under it."""
    out = np.full(len(P), -1)
    k = 0
    for b in np.unique(bld):
        g = np.flatnonzero(bld == b)
        c = P[g].reshape(-1, 3).mean(0)
        q = P[g].mean(1) - c
        left = np.ones(len(g), bool)
        for i in np.argsort(-area[g]):
            if not left[i]:
                continue
            m = left & (upright[g] == upright[g[i]]) & (n[g] @ n[g[i]] > 0.985) & (np.abs((q - q[i]) @ n[g[i]]) < 0.25)
            m[i] = True
            out[g[m]] = k
            left[m] = False
            k += 1
    return out


def plane_axes(P, n, area, plane, ax, mpp):
    """{surface: (2, 2)}: its level direction and the one up its slope, as they lie in the picture (px a metre)."""
    out = {}
    first = np.unique(plane, return_index=True)[1]
    big = {}
    for i in np.argsort(area):
        big[plane[i]] = i
    for i in first:
        k = plane[i]
        i = big[k]
        h = np.array([-n[i][1], n[i][0], 0.0])
        if np.linalg.norm(h) < 0.12:                    # a flat roof has no slope: its longest edge gives the direction
            e = P[i][[1, 2, 0]] - P[i]
            h = e[np.argmax(np.linalg.norm(e, axis=1))] * [1, 1, 0]
        h = h / max(np.linalg.norm(h), 1e-9)
        g = np.cross(n[i], h)
        out[int(k)] = np.array([[v[0] * ax[0] + v[1] * ax[1], -((v[0] * ax[2] + v[1] * ax[3]) * 0.5 + v[2] * 0.8660254)]
                                for v in (h, g)]) / mpp
    return out


def shapes(col, body, planes, walls, axes_, p):
    """Rule 4 on the whole picture: (clean, how many shapes)."""
    c, b = col.astype(np.float32), body.astype(np.float32)
    on = planes > 0
    l, lb = c.mean(-1), b.mean(-1)
    hue = np.abs((c - l[..., None]) - (b - lb[..., None])).max(-1)
    k = p["shape_roof"]
    kinds = ((l < lb - k), (l > lb + k), (hue > p["shape_hue"]) & (np.abs(l - lb) <= k))
    # a plane's edge parts the shapes of two planes
    edge = np.zeros_like(on)
    edge[:, 1:] |= planes[:, 1:] != planes[:, :-1]
    edge[1:] |= planes[1:] != planes[:-1]
    clean, kept = b.copy(), 0
    o = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (p["shape_open"], p["shape_open"]))
    roof = on & ~edge & ~walls
    for m0 in kinds:
        m = (m0 & roof).astype(np.uint8)
        m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_OPEN, o), cv2.MORPH_CLOSE, o)
        n, lab, st, _ = cv2.connectedComponentsWithStats((m & roof).astype(np.uint8), connectivity=4)
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if a < p["shape_min_px"]:
                continue
            x0, y0 = max(x - 6, 0), max(y - 6, 0)
            sl = (slice(y0, y + h + 6), slice(x0, x + w + 6))
            me = lab[sl] == i
            pid = np.bincount(planes[sl][me]).argmax()
            A = axes_[int(pid) - 1]
            yy, xx = np.nonzero(me)
            pts = np.column_stack([xx, yy]).astype(float)
            poly = None
            if abs(np.linalg.det(A)) > 1.0:
                q = pts @ np.linalg.inv(A)               # metres along the surface's level and up its slope
                lo, hi = np.percentile(q, [4, 96], axis=0)
                ext = (hi - lo) / 0.92
                fill = a / max(ext[0] * ext[1] * abs(np.linalg.det(A)), 1)
                if fill > p["shape_fill"]:
                    mid = (lo + hi) / 2
                    e = ext * min(1.0, math.sqrt(fill)) / 2
                    poly = [np.array([(mid + e * np.array(t)) @ A for t in ((-1, -1), (1, -1), (1, 1), (-1, 1))]).round()
                            .astype(np.int32).reshape(-1, 1, 2)]
            if poly is None:
                hull = cv2.convexHull(np.column_stack([xx, yy]).astype(np.int32))
                if a < p["shape_odd_px"] or a < 0.86 * max(cv2.contourArea(hull), 1):
                    continue                             # a stain, or the picture of a spire that stood in front
                cs, _ = cv2.findContours(me.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
                poly = [cv2.approxPolyDP(r, p["shape_straight"], True) for r in cs if len(r) > 8]
                poly = [r for r in poly if len(r) >= 3]
            if not poly:
                continue
            f = np.zeros(me.shape, np.uint8)
            cv2.fillPoly(f, poly, 1)
            f = (f > 0) & (planes[sl] == pid)
            # never darker than half its surface: deeper is a gap in the photo, and reads as a hole
            clean[sl][f] = np.maximum(np.median(c[sl][me], axis=0), 0.5 * np.median(b[sl][me], axis=0))
            kept += 1
    return clean, kept


if __name__ == "__main__":
    main()
