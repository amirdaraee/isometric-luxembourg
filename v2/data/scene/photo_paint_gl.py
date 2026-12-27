"""The state model's own photos seen by the map's camera, cleaned into paint (spec: v2/docs/specs/photo-paint.md).

Run by photopaint.py in v1's environment (moderngl and OpenCV): python photo_paint_gl.py <spec.json>. It writes
  tiles/<x>_<y>.npz   squares of BLOCK pixels of the art camera's picture (x, y: which square), only those with a building:
      body   each surface's own plain colour (RGB)
      depth  how far that surface lies (m, float32; inf where there is no building)

The city's picture is 12 billion pixels, so nothing is held whole: the buildings' photos are looked at a group of
neighbours at a time (`groups_of`), everything standing in the frame drawn with them; what is read of each surface (its
colour, its size, the side it faces) is kept, the colours are settled over all buildings at once, and the picture is
drawn square by square.

1. Haze. The photos were taken from the air: their blacks are lifted and blue. Each channel is stretched from the
   haze's level to the brightest render's (`lo`, `hi`), and the colour the haze washed out is brought back (`sat`).
2. The photo's own light. A building's faces were lit differently when the plane passed. Each plane's body colour (the
   most common of the pixels the map sees) is brought to the building's best lit plane of its kind, by a gain within bounds, so
   the map's own sun does the lighting.
3. Trees and cars in front of a wall. Green on a wall is not the wall: it takes the wall's body colour.
4. Clean surfaces (settle). A plane is one flat colour, a building's roof one colour a material. Until 24 Dec 2026 what
   differed on a roof and was large enough was kept as a flat shape: most were stains, shade and chimneys.
5. The art's colours (art_colour): each is drawn towards the nearest of a palette chosen for the city.
"""
import json
import math
import sys
from pathlib import Path

import cv2
import moderngl
import numpy as np

BLOCK = 1024                     # the squares' side, px; photopaint.Paint reads them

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


VIEWS = tuple(tuple(math.sqrt(0.5) * k for k in v) for v in ((1, 1, -1, 1), (-1, 1, -1, -1), (-1, -1, 1, -1), (1, -1, 1, 1)))


def look_round(draw, T, mine, mpp, nrm, facing):
    """The pixels of the four views of the surfaces `mine` (a flag for each), whose triangles are T, one view after another: (colours, surface numbers,
    wall or not). What stands before them is drawn too and left out. `facing` gathers which side each surface is seen
    from. A building's colours are the same from every side, and its sunny side tells the colour of the one in shade.
    The frames lie on one grid of pixels, so a building looks the same whichever group it is in."""
    out = []
    for ax in VIEWS:
        u = T[..., 0] * ax[0] + T[..., 1] * ax[1]
        sy = (T[..., 0] * ax[2] + T[..., 1] * ax[3]) * 0.5 + T[..., 2] * math.cos(math.radians(30))
        u0, s0 = math.floor(u.min() / mpp) * mpp, math.floor(sy.min() / mpp) * mpp
        W, H = int((u.max() - u0) / mpp) + 2, int((sy.max() - s0) / mpp) + 2
        c, _, k, w = draw(ax, (u0, s0, u0 + W * mpp, s0 + H * mpp), W, H, 2)
        on = k > 0
        on[on] = mine[k[on] - 1]
        out.append((c[on], k[on], w[on]))
        facing -= np.bincount(k[on] - 1, minlength=len(nrm)) * (nrm[:, 0] * ax[2] + nrm[:, 1] * ax[3])
    return [np.concatenate(x) for x in zip(*out)]


def outward(nrm, facing):
    """The surfaces' normals turned outward, in place: a wall is seen from the side it faces, and the model does not say which."""
    nrm[(facing < 0) & (np.abs(nrm[:, 2]) < 0.3)] *= -1
    nrm[(nrm[:, 2] < 0) & (np.abs(nrm[:, 2]) >= 0.3)] *= -1


def groups_of(at, bld, side):
    """The buildings in groups of neighbours, squares of `side` m by the middle of each: a list of lists of triangle numbers."""
    b, inv = np.unique(bld, return_inverse=True)
    n = np.maximum(np.bincount(inv), 1)
    cell = np.floor(np.column_stack([np.bincount(inv, at[:, k]) / n for k in (0, 1)]) / side).astype(np.int64)
    _, g = np.unique(cell, axis=0, return_inverse=True)
    g = g.ravel()[inv]
    o = np.argsort(g, kind="stable")
    return np.split(o, np.flatnonzero(np.diff(g[o])) + 1)


def body_colours(col, planes, walls, plane, bld, upright, nrm, p, leaves=None):
    """Rule 2, from the pixels the map's camera sees: {surface: (its plain colour, the gain that gives it)}. A
    surface's own colour is its most common one, a lit pixel counting for more than a dark one. `leaves`, a dict, is given
    how much of each wall's photo is leaves."""
    own, size = own_colours(col, planes, walls, len(nrm), p, leaves)
    return bodies(own, size, plane, bld, upright, nrm, p)


def own_colours(col, planes, walls, n, p, leaves=None):
    """({surface: its most common colour}, how many pixels are seen of each of the n surfaces)."""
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
            if leaves is not None:
                leaves[int(k) - 1] = float(leaf.mean())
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
    return own, np.bincount(flat, minlength=n + 1)[1:]


def bodies(own, size, plane, bld, upright, nrm, p):
    """The surfaces' plain colours from what was read of them, over all buildings (body_colours). Changes `own`."""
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
            took.setdefault(wall, []).append(np.median([own[k] for k in a], axis=0) /
                                             np.maximum(np.median([own[k] for k in b], axis=0), 0.05))      # deep shade may hold no blue at all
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
    wrong = sorted({int(bld[i]) for i in first if int(plane[i]) in out and not np.isfinite(out[int(plane[i])][0]).all()})
    if wrong:
        raise RuntimeError(f"no colour could be worked out for {len(wrong)} buildings of the photo model: {wrong[:10]}")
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
    v1.BATI_ZIP = Path(spec["texture_archive"])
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
    first = cut[:-1]

    def draw(ax, fr, W, H, ss):
        """The photos seen by a camera: (paint, depth, surface numbers from 1, wall or not), (H, W)."""
        mpp = (fr[2] - fr[0]) / W
        prog["ax"].value = tuple(ax)
        bu = T[..., 0] * ax[0] + T[..., 1] * ax[1]
        bs = (T[..., 0] * ax[2] + T[..., 1] * ax[3]) * 0.5 + T[..., 2] * math.cos(math.radians(30))
        lim = [f.reduceat(g(v, 1), first) for v in (bu, bs) for f, g in ((np.maximum, np.max), (np.minimum, np.min))]   # each photo sheet's reach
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
                see = np.flatnonzero((lim[0] > f[0]) & (lim[1] < f[2]) & (lim[2] > f[1]) & (lim[3] < f[3]))
                if not len(see):
                    continue
                fb.use()
                ctx.clear(0, 0, 0, 0)
                for a, b in zip(cut[see], cut[see + 1]):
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

    n_s = int(plane.max()) + 1
    nrm = np.zeros((n_s, 3))
    np.add.at(nrm, plane, (n * area[:, None])[o])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-9)[:, None]
    bld = bld[o]
    own, size, leaves, facing = {}, np.zeros(n_s, np.int64), {}, np.zeros(n_s)
    for g in groups_of(T[..., :2].mean(1), bld, p["group_m"]):
        mine = np.zeros(n_s, bool)
        mine[plane[g]] = True
        a, b = own_colours(*look_round(draw, T[g], mine, mpp * 2, nrm, facing), n_s, p, leaves)
        own |= a
        size += b
        while len(texs.lru) > p["sheets_kept"]:
            texs.lru.popitem(last=False)[1].release()
    outward(nrm, facing)
    body = bodies(own, size, plane, bld, upright, nrm, p)
    ups = np.zeros(n_s, bool)
    ups[plane[upright]] = True
    groups = {}
    for i in np.unique(plane, return_index=True)[1]:
        groups.setdefault((int(bld[i]), bool(upright[i])), []).append(int(plane[i]))
    ways = by_direction(body, nrm, size, ups, p)
    settle(body, size, groups, (np.array(p["wall_tone"]), np.array(p["roof_tone"])), p["settle"], nrm, leaves)
    B_ = np.zeros((n_s + 1, 3), np.float32)
    for k, (c, _) in body.items():
        B_[k + 1] = np.asarray(c) * 255
    B_[1:] *= np.where(ups[:, None], np.array(p["wall_tone"], np.float32), np.array(p["roof_tone"], np.float32))
    B_ = np.clip(np.round(B_), 0, 255).astype(np.uint8)
    (out / "tiles").mkdir()
    big, made = BLOCK * 8, 0
    for by in range(0, H, big):                              # a stretch of squares at a time
        for bx in range(0, W, big):
            w, h = min(big, W - bx), min(big, H - by)
            _, depth, planes, _ = draw(ax, (fr[0] + bx * mpp, fr[3] - (by + h) * mpp, fr[0] + (bx + w) * mpp, fr[3] - by * mpp), w, h, ss)
            for y in range(0, h, BLOCK):
                for x in range(0, w, BLOCK):
                    d_, k_ = depth[y:y + BLOCK, x:x + BLOCK], planes[y:y + BLOCK, x:x + BLOCK]
                    if (k_ > 0).any():
                        np.savez_compressed(out / "tiles" / f"{(bx + x) // BLOCK}_{(by + y) // BLOCK}.npz", body=B_[k_], depth=d_)
                        made += 1
            while len(texs.lru) > p["sheets_kept"]:
                texs.lru.popitem(last=False)[1].release()
    many = [len({tuple(np.round(body[k][0], 3)) for k in ks if k in body}) for (_, wall), ks in groups.items() if not wall]
    print(json.dumps({"planes": len(body), "buildings": len(np.unique(bld)), "triangles": len(T),
                      "tiles": made, "roof_colours": np.bincount(many).tolist(), "walls_by_direction": ways}))


def planes_of(P, n, area, bld, upright):
    """A number for every triangle: the flat surface it is part of. Measured from its building's own middle (a national
    coordinate times a rounded normal parts the triangles of one wall); the greatest triangle left starts a surface.
    A roof and a wall are never one: a spire's side is nearly in line with the tower wall under it."""
    out = np.full(len(P), -1)
    k = 0
    by = np.argsort(bld, kind="stable")
    for g in np.split(by, np.flatnonzero(np.diff(bld[by])) + 1):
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


def material(c, share, p):
    """What a roof's colour says it is made of: "tile" (red or orange), "copper" (green), "sand" (a paved or gravelled
    terrace) or "grey" (slate, zinc, glass, felt). A
    faint warm or green cast is a stain or moss in the photo unless most of the roof has it."""
    r, g, b = c
    most = share > p["cast_share"]
    if r - g > p["tile"][int(most)] and r - b > p["tile"][int(most)]:      # sand and gravel are as yellow as red: not tile
        return "tile"
    if most and r - b > p["sand"]:
        return "sand"
    if g - r > (p["copper"][1] if most else p["copper"][0]) and g >= b:
        return "copper"
    return "grey"


def leafy(ks, col, size, leaves, p):
    """The walls of a house that came out far yellower than its largest one, with next to no blue (params leafy) and
    whose photo is partly leaves: the sun on a tree before the wall, not paint. An orange or red wall has as little green as blue and is none; nor is a
    large front, nor one when such walls are most of the house (a yellow house)."""
    if not ks:
        return []
    q, c0 = p["leafy"], col[ks[0]]
    odd = [k for k in ks[1:] if leaves.get(k, 0) > q["leaves"] and (c := col[k])[1] - c[2] - (c[0] - c[1]) > q["yellow"] and np.ptp(c) - np.ptp(c0) > q["fuller"] and size[k] < q["most_px"]]
    return odd if sum(size[k] for k in odd) <= q["share"] * sum(size[k] for k in ks) else []


def one_roof_in_two_lights(a, b, nrm, p):
    """Whether two greys (their surfaces a and b) are the slopes of one roof, the one in the sun and the other in shade:
    pitched alike, and none of the one faces the way one of the other does."""
    A, B = nrm[a], nrm[b]
    if min(A[:, 2].max(), B[:, 2].max()) > p["pitched"] or max(A[:, 2].max(), B[:, 2].max()) > p["pitched"]:
        return False
    return bool(abs(A[0, 2] - B[0, 2]) < p["same_pitch"] and (A @ B.T).max() < p["same_way"])


def settle(body, size, groups, tone, p, nrm=None, leaves=None):
    """Rule 5: one colour a material. In place on {surface: (colour, gain)}: a building's walls that are nearly one
    colour are one colour, and its roofs are one colour a material (`material`; two greys only where both are large and
    far apart, a slate roof with a zinc one). Then the art's colours (`art_colour`). `groups`: {(building, wall?):
    surfaces}. The owner, 24 Dec 2026: "the patch of colours in the roof should not happen, roofs are mostly single colour"."""
    for (_, wall), ks in groups.items():
        ks = sorted((k for k in ks if k in body), key=lambda k: -size[k])
        tot = max(sum(size[k] for k in ks), 1)
        col = {k: np.clip(np.asarray(body[k][0], float), 0, 1) for k in ks}
        kinds = {}
        if wall:
            for k in leafy(ks, col, size, leaves or {}, p):
                col[k] = col[ks[0]]
            kinds["wall"] = ks
        else:
            warm = {m: sum(size[k] for k in ks if material(col[k], 1, p) == m) / tot for m in ("tile", "copper", "sand")}
            for k in ks:
                m = material(col[k], 0, p)
                if m == "grey" and (n := material(col[k], 1, p)) != "grey" and warm[n] > p["cast_share"]:
                    m = n
                kinds.setdefault(m, []).append(k)
        for m, g in kinds.items():
            left = list(g)
            made = []                                        # (its surfaces, its colour), the largest first
            while left:
                c0 = col[left[0]]
                near = [k for k in left if np.abs(col[k] - c0).max() < p["one_wall" if wall else "one_roof"]]
                made.append((near, np.average([col[k] for k in near], axis=0, weights=[size[k] + 1 for k in near])))
                left = [k for k in left if k not in near]
            if m == "grey" and nrm is not None:
                big = lambda g: [k for k in g if size[k] >= p["light_px"]] or g[:1]
                for i in range(len(made) - 1, 0, -1):
                    if one_roof_in_two_lights(big(made[0][0]), big(made[i][0]), nrm, p):
                        (a, ca), (b, cb) = made[0], made.pop(i)
                        wa, wb = sum(size[k] for k in a), sum(size[k] for k in b)
                        made[0] = (a + b, (ca * wa + cb * wb) / max(wa + wb, 1))
            first = made[0]
            for near, c in made:
                px = sum(size[k] for k in near)
                # shade and stains darken: a large part much paler than the roof is a thing of its own (a glass roof)
                pale = px > p["pale_px"] and c.mean() - first[1].mean() > p["pale"]
                small = px < p["second_share"] * tot and not pale
                if not wall and near is not first[0] and small:
                    c = first[1]                             # a patch: the roof's own colour
                blue = not wall or c[2] - c[0] > p["art"]["blue_from"]      # as the photo has it: the tone below is a cool one
                c = c * tone[0 if wall else 1]
                c = grey_roof(c, p["art"]) if m == "grey" else art_colour(c, p["art"]["walls" if wall else m], p["art"], blue)
                for k in near:
                    body[k] = (c / tone[0 if wall else 1], body[k][1])


def grey_roof(c, p):
    """A slate, zinc or glass roof: its hue on the photo is the sky's and the haze's (r - b of the sample's roofs: -0.04
    to 0.11, slate or not), so how light it is says which it is, on one ramp from dark slate to pale glass."""
    c, R = np.asarray(c, float), np.asarray(p["greys"], float) / 255
    L = np.asarray(p["greys_at"], float)                     # how light each is on the photo; the art has them darker
    l = float(np.clip(c.mean(), L[0], L[-1]))
    s = np.array([np.interp(l, L, R[:, i]) for i in range(3)])
    return np.clip(s + p["own_grey"] * ((c - c.mean()) - (s - s.mean())), 0, 1)


def art_colour(c, swatches, p, blue=True):
    """A photo's colour as the art has it: drawn towards the nearest of a few colours chosen for the city (params
    photo_paint.settle.art: its creams, ochres, roses, sandstone; its slates, zinc, copper, tile), the more so the nearer its own
    hue is; how light it is stays mostly its own. So a yellow house is that yellow's best self, and a street holds together.
    `blue`: whether the photo's own colour is blue; a wall whose is not is never the palette's blue."""
    c, S = np.asarray(c, float), np.asarray(swatches, float) / 255
    r = p["render"]
    if not blue:
        S = S[S[:, 2] - S[:, 0] < 0.1]
        if c[2] > c[0] and c[1] - max(c[0], c[2]) < 0.02:                      # the haze's blue and the tone's, on a grey or white wall
            c = np.full(3, c.mean())
        if np.ptp(c) < 0.1 and c.mean() > 0.38:                                # and a mid grey is light stone, not anthracite
            S = S[S.mean(1) > c.mean() - 0.12]
    if len(S) > 2 and c.mean() > r["least"] and np.ptp(c) < r["most"] and c[2] - c[0] < r["blue"]:
        # pale and next to no colour: white render under the photo's haze, or cream the more colour it has; not grey stone
        k = (np.ptp(c) / r["most"]) ** 2
        S = ((1 - k) * S[0] + k * S[1])[None]
    # what the air between took from it: a coloured house gets it back in full, stone and white render stay pale
    c = c.mean() + np.interp(np.ptp(c), p["fuller_from"], p["fuller"]) * (c - c.mean())
    l, L = c.mean(), S.mean(1)
    if c[1] - c[0] < p["green_from"]:                       # a yellow house is no green one: lime is nobody's colour here
        green = (S[:, 1] > S[:, 0]) & (S[:, 1] > S[:, 2])
        S = S if green.all() else S[~green]
        L = S.mean(1)
        c = np.array([max(c[0], c[1] + 0.02 * (np.ptp(c) > 0.1)), c[1], c[2]]) if c[2] < c[1] else c
    d = np.hypot(p["light_weight"] * (L - l), np.linalg.norm((S - L[:, None]) - (c - l), axis=1))
    s = S[int(np.argmin(d))]
    hue = (1 - p["pull"]) * (c - l) + p["pull"] * (s - s.mean())
    light = (1 - p["pull_light"]) * l + p["pull_light"] * s.mean()
    return np.clip(light + hue, 0, 1)


if __name__ == "__main__":
    main()
