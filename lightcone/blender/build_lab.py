"""LIGHTCONE LAB — builds the test facility in Blender and exports it for the engine.

Run with Blender's Python (either `blender -b -P build_lab.py` or the `bpy` module):
    python blender/build_lab.py
Writes blender/lab.blend (the scene, for editing), assets/lab.bin + assets/lab.json (engine data).

Authoring coordinates are the engine's: x east, y up, z south, metres. Blender is z-up, so every
point goes through P(). Surfaces carry an engine material name and an optional paint colour;
all textures are synthesised by the engine, none are stored here.
"""
import bpy, bmesh, json, math, os, struct, sys
import numpy as np
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

COL = {  # linear albedo of paint colours
    'white': (0.74, 0.74, 0.72), 'line': (0.78, 0.78, 0.74), 'amber': (0.82, 0.40, 0.03), 'ochre': (0.40, 0.105, 0.045),
    'dark': (0.055, 0.055, 0.06), 'grey': (0.26, 0.26, 0.27), 'steel': (0.5, 0.5, 0.5), 'blue': (0.06, 0.18, 0.46),
    'lwhite': (0.5, 0.5, 0.47), 'lamber': (0.5, 0.22, 0.02), 'lcool': (0.42, 0.48, 0.55),
}
AVG = {  # mean albedo of each engine material (for bounce light)
    'panel': (0.70, 0.70, 0.68), 'darkpanel': (0.06, 0.06, 0.065), 'labfloor': (0.30, 0.30, 0.29), 'track': (0.5, 0.5, 0.5),
    'glass': (0.03, 0.035, 0.04), 'light': (0.6, 0.6, 0.6), 'labconc': (0.36, 0.355, 0.34),
    'enamel': (0.5, 0.5, 0.5), 'steel': (0.55, 0.56, 0.58), 'rubber': (0.03, 0.03, 0.03), 'hazard': (0.28, 0.22, 0.08),
}
TINTABLE = {'panel', 'track', 'enamel', 'light'}
EMIT = 40.0   # radiance of a 'light' surface = paint colour * EMIT

SOLIDS, MARK, PARTS, PROPS = [], {}, [], []


def P(x, y, z):
    return Vector((x, -z, y))


def split(key):
    m, _, c = key.partition(':')
    return m, (COL[c] if c else None)


def solid(x0, y0, z0, x1, y1, z1, key, collide=True, bake=True, emit=None):
    m, c = split(key)
    alb = c if (c and m in TINTABLE) else AVG[m]
    s = {'kind': 0, 'cx': (x0 + x1) / 2, 'cy': (y0 + y1) / 2, 'cz': (z0 + z1) / 2, 'hx': abs(x1 - x0) / 2, 'hy': abs(y1 - y0) / 2,
         'hz': abs(z1 - z0) / 2, 'c': 1, 's': 0, 'r': 0, 'collide': collide, 'bake': bake, 'albedo': [round(v, 3) for v in alb]}
    if emit:
        s['emit'] = [round(v, 3) for v in emit]
    SOLIDS.append(s)
    return s


def solid_cyl(x, z, y0, y1, r, key, collide=True):
    m, c = split(key)
    alb = c if (c and m in TINTABLE) else AVG[m]
    SOLIDS.append({'kind': 1, 'cx': x, 'cy': (y0 + y1) / 2, 'cz': z, 'hx': r, 'hy': (y1 - y0) / 2, 'hz': r, 'c': 1, 's': 0, 'r': r,
                   'collide': collide, 'bake': False, 'albedo': [round(v, 3) for v in alb]})   # collision only: the mesh sits inside it


class Part:
    """One Blender mesh object, built face by face."""

    def __init__(self, name, prop=False):
        self.name, self.bm, self.keys, self.prop = name, bmesh.new(), [], prop
        (PROPS if prop else PARTS).append(self)

    def slot(self, key):
        if key not in self.keys:
            self.keys.append(key)
        return self.keys.index(key)

    def quad(self, pts, key, n, smooth=False):
        f = self.bm.faces.new([self.bm.verts.new(P(*p)) for p in pts])
        f.material_index = self.slot(key)
        f.smooth = smooth
        f.normal_update()
        if f.normal.dot(P(*n)) < 0:
            f.normal_flip()
        return f

    def box(self, x0, y0, z0, x1, y1, z1, key, skip='', solid_=False, collide=True, keys=None):
        k = lambda s: (keys or {}).get(s, key)
        if 'X' not in skip: self.quad([(x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0)], k('X'), (1, 0, 0))
        if 'x' not in skip: self.quad([(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)], k('x'), (-1, 0, 0))
        if 'Z' not in skip: self.quad([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], k('Z'), (0, 0, 1))
        if 'z' not in skip: self.quad([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], k('z'), (0, 0, -1))
        if 'Y' not in skip: self.quad([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], k('Y'), (0, 1, 0))
        if 'y' not in skip: self.quad([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], k('y'), (0, -1, 0))
        if solid_:
            solid(x0, y0, z0, x1, y1, z1, key, collide=collide)
        return self

    def cyl(self, axis, p, q, a0, a1, r, key, seg=20, caps='both', cap_key=None):
        """axis 'y': centre (x=p, z=q); 'x': (y=p, z=q); 'z': (x=p, y=q). Extent a0..a1 along the axis."""
        def pt(ca, sa, rr, a):
            return (p + ca * rr, a, q + sa * rr) if axis == 'y' else (a, p + ca * rr, q + sa * rr) if axis == 'x' else (p + ca * rr, q + sa * rr, a)
        def nm(ca, sa, al):
            return (ca, al, sa) if axis == 'y' else (al, ca, sa) if axis == 'x' else (ca, sa, al)
        ring = [(math.cos(2 * math.pi * i / seg), math.sin(2 * math.pi * i / seg)) for i in range(seg)]
        slot = self.slot(key)
        lo = [self.bm.verts.new(P(*pt(c, s, r, a0))) for c, s in ring]
        hi = [self.bm.verts.new(P(*pt(c, s, r, a1))) for c, s in ring]
        for i in range(seg):
            j = (i + 1) % seg
            f = self.bm.faces.new([lo[i], lo[j], hi[j], hi[i]])
            f.material_index = slot; f.smooth = True; f.normal_update()
            cm, sm = math.cos(2 * math.pi * (i + 0.5) / seg), math.sin(2 * math.pi * (i + 0.5) / seg)
            if f.normal.dot(P(*nm(cm, sm, 0))) < 0:
                f.normal_flip()
        for end, a, sgn in (('lo', a0, -1), ('hi', a1, 1)):
            if caps == 'both' or caps == end:
                f = self.bm.faces.new([self.bm.verts.new(P(*pt(c, s, r, a))) for c, s in ring])
                f.material_index = self.slot(cap_key or key); f.normal_update()
                if f.normal.dot(P(*nm(0, 0, sgn))) < 0:
                    f.normal_flip()
        return self

    def panels(self, o, u, n, lu, lv, key='panel:white', pitch=1.8, gap=0.012, proud=0.04, cham=0.03, back='rubber'):
        """Grid of chamfered wall panels on the vertical plane through o, spanned by horizontal unit u
        (length lu) and up (length lv), facing n. Panels stand `proud` of the plane with a dark gap between."""
        o, u, n = Vector(o), Vector(u), Vector(n)
        up = Vector((0, 1, 0))
        nu, nv = max(1, round(lu / pitch)), max(1, round(lv / pitch))
        du, dv = lu / nu, lv / nv
        A = lambda a, b, d: tuple(o + u * a + up * b + n * d)
        jw = gap + cham + 0.012                    # dark backing only where it shows: behind the joints
        for i in range(nu + 1):
            a0, a1 = max(0, i * du - jw), min(lu, i * du + jw)
            self.quad([A(a0, 0, 0.003), A(a1, 0, 0.003), A(a1, lv, 0.003), A(a0, lv, 0.003)], back, tuple(n))
        for j in range(nv + 1):
            b0, b1 = max(0, j * dv - jw), min(lv, j * dv + jw)
            self.quad([A(0, b0, 0.004), A(lu, b0, 0.004), A(lu, b1, 0.004), A(0, b1, 0.004)], back, tuple(n))
        for i in range(nu):
            for j in range(nv):
                a0, a1, b0, b1 = i * du + gap, (i + 1) * du - gap, j * dv + gap, (j + 1) * dv - gap
                self.quad([A(a0 + cham, b0 + cham, proud), A(a1 - cham, b0 + cham, proud), A(a1 - cham, b1 - cham, proud), A(a0 + cham, b1 - cham, proud)], key, tuple(n))
                for (p0, p1, q0, q1, sn) in (
                    ((a0, b0), (a1, b0), (a1 - cham, b0 + cham), (a0 + cham, b0 + cham), -up),
                    ((a0, b1), (a1, b1), (a1 - cham, b1 - cham), (a0 + cham, b1 - cham), up),
                    ((a0, b0), (a0, b1), (a0 + cham, b1 - cham), (a0 + cham, b0 + cham), -u),
                    ((a1, b0), (a1, b1), (a1 - cham, b1 - cham), (a1 - cham, b0 + cham), u)):
                    self.quad([A(*p0, 0.006), A(*p1, 0.006), A(*q0, proud), A(*q1, proud)], key, tuple(n + sn))

    def text(self, s, o, u, n, size, key, depth=0.02):
        """Raised lettering (Blender's built-in font) on the plane through o: runs along u, faces n.
        n = (0,1,0) lays it flat on the floor, reading along u."""
        cu = bpy.data.curves.new('txt', 'FONT')
        cu.body, cu.size, cu.extrude, cu.align_x = s, size, depth / 2, 'CENTER'
        ob = bpy.data.objects.new('txt', cu)
        bpy.context.scene.collection.objects.link(ob)
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        bpy.context.scene.collection.objects.unlink(ob)
        u, n = Vector(u).normalized(), Vector(n).normalized()
        v = n.cross(u)                 # glyph "up"
        slot = self.slot(key)
        vs = [self.bm.verts.new(P(*(Vector(o) + u * q.co.x + v * q.co.y + n * (q.co.z + depth / 2)))) for q in me.vertices]
        for poly in me.polygons:
            try:
                f = self.bm.faces.new([vs[i] for i in poly.vertices])
            except ValueError:
                continue
            f.material_index = slot
        bpy.data.meshes.remove(me); bpy.data.curves.remove(cu)

    def bevel(self, offset=0.012):
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-5)
        hard = lambda f: self.keys[f.material_index].split(':')[0] in ('enamel', 'steel', 'glass', 'hazard')     # fittings only
        edges = [e for e in self.bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > 0.6 and all(hard(f) for f in e.link_faces)]
        bmesh.ops.bevel(self.bm, geom=edges, offset=offset, segments=1, affect='EDGES', profile=0.5, material=-1)
        return self


# ------------------------------------------------------------------------------------------ building blocks
H = 7.0      # hall clear height
W = 6.0      # hall half width


def light_panel(p, x0, x1, z0, z1, y, col='lwhite', emit=True):
    p.quad([(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], 'light:' + col, (0, -1, 0))
    t = 0.06
    for (a0, a1, b0, b1) in ((x0 - t, x1 + t, z0 - t, z0), (x0 - t, x1 + t, z1, z1 + t), (x0 - t, x0, z0, z1), (x1, x1 + t, z0, z1)):
        p.box(a0, y - 0.03, b0, a1, y + 0.01, b1, 'steel', skip='Y')
    if emit:
        c = COL[col]
        solid(x0, y, z0, x1, y + 0.05, z1, 'light:' + col, collide=False, emit=[c[0] * EMIT, c[1] * EMIT, c[2] * EMIT])


def cross_wall(name, x, zc, door=True, glass_top=False, h=H, hw=W, dw=1.5, dh=3.2, label=None, face=-1):
    """Wall across a hall at x with a doorway on the centre line. Returns the Part."""
    p = Part(name)
    t = 0.25
    low = 3.72 if glass_top else h
    segs = [(zc - hw, zc - dw), (zc + dw, zc + hw)] if door else [(zc - hw, zc + hw)]
    for (a, b) in segs:
        p.box(x - t, 0, a, x + t, low, b, 'labconc', skip='yxX', solid_=True)
        if low > 3.73:
            for sg2 in (-1, 1):
                p.quad([(x + sg2 * t, 3.72, a), (x + sg2 * t, 3.72, b), (x + sg2 * t, low, b), (x + sg2 * t, low, a)], 'labconc', (sg2, 0, 0))
        for sgn in (-1, 1):
            p.panels((x + sgn * t, 0.12, a if sgn < 0 else b), (0, 0, 1 if sgn < 0 else -1), (sgn, 0, 0), b - a, 3.6)
            p.box(x + sgn * t - (0.03 if sgn < 0 else 0), 0, a, x + sgn * t + (0.03 if sgn > 0 else 0), 0.12, b, 'rubber', skip='y')
    if door:
        p.box(x - t, dh, zc - dw, x + t, low, zc + dw, 'labconc', solid_=True)
        # portal frame
        f = 0.14
        for sgn in (-1, 1):
            z0 = zc + sgn * dw - (f if sgn > 0 else 0)
            p.box(x - t - 0.05, 0, z0, x + t + 0.05, dh, z0 + f, 'enamel:dark')
            p.box(x - t - 0.06, 0.9, z0 - 0.005, x + t + 0.06, 1.5, z0 + f + 0.005, 'hazard')
        p.box(x - t - 0.05, dh - f, zc - dw, x + t + 0.05, dh, zc + dw, 'enamel:dark')
        p.box(x - t - 0.07, dh, zc - dw - 0.1, x + t + 0.07, dh + 0.1, zc + dw + 0.1, 'enamel:amber')
        p.box(x - 0.12, 0, zc - dw, x + 0.12, 0.012, zc + dw, 'steel', skip='y')          # threshold
    if glass_top:
        p.box(x - 0.1, low, zc - hw, x + 0.1, low + 0.16, zc + hw, 'steel')                # transom
        n = 6
        for i in range(n):
            a, b = zc - hw + i * 2 * hw / n, zc - hw + (i + 1) * 2 * hw / n
            p.box(x - 0.03, low + 0.16, a + 0.06, x + 0.03, h, b - 0.06, 'glass', skip='yY')
            p.box(x - 0.07, low + 0.16, a - 0.06, x + 0.07, h, a + 0.06, 'steel', skip='yY')
        p.box(x - 0.07, low + 0.16, zc + hw - 0.06, x + 0.07, h, zc + hw, 'steel', skip='yY')
        solid(x - 0.05, low, zc - hw, x + 0.05, h, zc + hw, 'glass', collide=False)
    if label:
        p.text(label, (x + face * (t + 0.05), dh + 0.42, zc), (0, 0, -face), (face, 0, 0), 0.62, 'enamel:dark', 0.03)
    return p


def lamp_mount(p, x, zc, face, y=4.35):
    """Housing for a signal lamp on a gate wall; the lens itself is drawn by the game."""
    xf = x + face * 0.1
    p.box(min(xf, xf + face * 0.22), y - 0.8, zc - 0.8, max(xf, xf + face * 0.22), y + 0.8, zc + 0.8, 'enamel:dark')
    p.cyl('x', y, zc, min(xf + face * 0.22, xf + face * 0.34), max(xf + face * 0.22, xf + face * 0.34), 0.6, 'steel', seg=28, caps='hi' if face > 0 else 'lo', cap_key='rubber')
    for a in range(4):
        cy, cz = y + 0.68 * math.cos(a * math.pi / 2 + 0.785), zc + 0.68 * math.sin(a * math.pi / 2 + 0.785)
        p.cyl('x', cy, cz, min(xf + face * 0.22, xf + face * 0.25), max(xf + face * 0.22, xf + face * 0.25), 0.035, 'steel', seg=8)
    return [round(xf + face * 0.345, 3), y, zc]


def scan_arch(p, x, zc, hw=2.05):
    p.box(x - 0.16, 0.012, zc - hw, x + 0.16, 0.017, zc + hw, 'hazard', skip='y')
    for sgn in (-1, 1):
        p.box(x - 0.05, 0, zc + sgn * hw - 0.05, x + 0.05, 2.9, zc + sgn * hw + 0.05, 'enamel:amber')
        p.box(x - 0.09, 0, zc + sgn * hw - 0.09, x + 0.09, 0.1, zc + sgn * hw + 0.09, 'rubber')
        p.box(x - 0.07, 1.2, zc + sgn * (hw - 0.08) - 0.03, x + 0.07, 1.5, zc + sgn * (hw - 0.08) + 0.03, 'glass')
    p.box(x - 0.05, 2.9, zc - hw - 0.05, x + 0.05, 3.0, zc + hw + 0.05, 'enamel:amber')
    p.box(x - 0.02, 2.86, zc - hw + 0.2, x + 0.02, 2.9, zc + hw - 0.2, 'light:lamber', skip='Y')


def hall(tag, x0, x1, zc, skylights=True, numerals=True, flip=False):
    """A straight test hall along x: track, panelled walls, ribs and beams, skylights and light panels."""
    sh = Part(tag + '.shell'); fl = Part(tag + '.floor'); wl = Part(tag + '.panels'); cl = Part(tag + '.ceiling'); sv = Part(tag + '.services')
    fl.quad([(x0, 0, zc - W), (x1, 0, zc - W), (x1, 0, zc + W), (x0, 0, zc + W)], 'labfloor', (0, 1, 0))
    fl.box(x0, 0, zc - 1.8, x1, 0.012, zc + 1.8, 'track:ochre', skip='yxX')
    solid(x0, 0, zc - 1.8, x1, 0.012, zc + 1.8, 'track:ochre', collide=False)['albedo'] = [0.33, 0.21, 0.17]   # muted, so the bounce does not stain the ceiling
    for z in (zc - 1.8, zc + 1.72):
        fl.box(x0, 0.012, z, x1, 0.016, z + 0.08, 'track:line', skip='yxX')
    fl.box(x0, 0.012, zc - 0.025, x1, 0.015, zc + 0.025, 'track:line', skip='yxX')
    start = x1 if flip else x0
    d = 0
    while d <= abs(x1 - x0) - 6:
        x = start + (-d if flip else d)
        if d > 0:
            wdt = 0.09 if d % 50 else 0.2
            fl.box(x - wdt / 2, 0.012, zc - 1.72, x + wdt / 2, 0.0165, zc + 1.72, 'track:line', skip='y')
            if numerals and d % 20 == 0:
                fl.text(str(d), (x + (-0.9 if flip else 0.9), 0.0125, zc + (2.75 if flip else -2.75)), (0, 0, -1 if flip else 1), (0, 1, 0), 0.9, 'track:line', 0.006)
        d += 10
    for sgn in (-1, 1):
        z = zc + sgn * W
        zo = z + sgn * 0.4
        solid(x0, 0, min(z, zo), x1, H + 0.5, max(z, zo), 'labconc')
        sh.quad([(x0, 3.72, z), (x1, 3.72, z), (x1, H, z), (x0, H, z)], 'labconc', (0, 0, -sgn))
        wl.panels((x0 if sgn < 0 else x1, 0.12, z), (1 if sgn < 0 else -1, 0, 0), (0, 0, -sgn), x1 - x0, 3.6)
        sk0, sk1 = (z - 0.03, z) if sgn > 0 else (z, z + 0.03)
        wl.box(x0, 0, sk0, x1, 0.12, sk1, 'rubber', skip='y')
        st0, st1 = (z - 0.035, z) if sgn > 0 else (z, z + 0.035)
        sv.box(x0, 3.76, st0, x1, 3.83, st1, 'light:lamber', skip='xXY' + ('Z' if sgn > 0 else 'z'))
        sv.box(x0, 3.83, st0 - (0.02 if sgn > 0 else 0), x1, 3.9, st1 + (0.02 if sgn < 0 else 0), 'steel', skip='xX' + ('Z' if sgn > 0 else 'z'))
    nb = round((x1 - x0) / 12)
    for i in range(nb + 1):
        bx = x0 + i * 12
        if 0 < i < nb:
            for sgn in (-1, 1):
                z = zc + sgn * W
                sh.box(bx - 0.25, 0, min(z, z - sgn * 0.3), bx + 0.25, H, max(z, z - sgn * 0.3), 'labconc', skip='y', solid_=True)
                sv.box(bx - 0.3, 3.74, min(z - sgn * 0.3, z - sgn * 0.34), bx + 0.3, 3.92, max(z - sgn * 0.3, z - sgn * 0.34), 'steel')
            sh.box(bx - 0.25, 6.2, zc - W + 0.3, bx + 0.25, H, zc + W - 0.3, 'labconc', skip='Y', solid_=True, collide=False)
        if i == nb:
            break
        a, b = bx, bx + 12
        for sgn in (-1, 1):   # acoustic band on the upper wall of each bay
            z = zc + sgn * W
            wl.box(a + 0.5, 4.15, min(z, z - sgn * 0.035), b - 0.5, 6.0, max(z, z - sgn * 0.035), 'darkpanel', skip='z' if sgn < 0 else 'Z')
        if skylights and i % 2 == 1:
            ox0, ox1, oz0, oz1 = a + 2.5, b - 2.5, zc - 2.4, zc + 2.4
            for (p0, p1, q0, q1) in ((a, ox0, zc - W, zc + W), (ox1, b, zc - W, zc + W), (ox0, ox1, zc - W, oz0), (ox0, ox1, oz1, zc + W)):
                cl.box(p0, H, q0, p1, H + 0.5, q1, 'labconc', skip='Y', solid_=True, collide=False)
            for (p0, p1, q0, q1) in ((ox0 - 0.2, ox0, oz0 - 0.2, oz1 + 0.2), (ox1, ox1 + 0.2, oz0 - 0.2, oz1 + 0.2), (ox0, ox1, oz0 - 0.2, oz0), (ox0, ox1, oz1, oz1 + 0.2)):
                cl.box(p0, H + 0.5, q0, p1, H + 1.3, q1, 'labconc', skip='y', solid_=True, collide=False)
            for k in range(1, 4):   # glazing bars
                gx = ox0 + k * (ox1 - ox0) / 4
                cl.box(gx - 0.04, H + 0.36, oz0, gx + 0.04, H + 0.5, oz1, 'steel')
        else:
            cl.box(a, H, zc - W, b, H + 0.5, zc + W, 'labconc', skip='Y', solid_=True, collide=False)
            for sgn in (-1, 1):
                light_panel(cl, a + 3.0, b - 3.0, zc + sgn * 2.6 - 0.7, zc + sgn * 2.6 + 0.7, H - 0.012)
    # services along the upper wall
    zs = zc + W - 0.2
    sv.cyl('x', 6.35, zs - 0.1, x0, x1, 0.07, 'enamel:amber', seg=8, caps='none')
    sv.cyl('x', 6.35, zs - 0.34, x0, x1, 0.10, 'steel', seg=8, caps='none')
    sv.box(x0, 6.62, zc - W + 0.12, x1, 6.66, zc - W + 0.62, 'steel', skip='xX')                    # cable tray
    for k in range(3):
        sv.cyl('x', 6.70, zc - W + 0.22 + k * 0.15, x0, x1, 0.035, 'rubber', seg=5, caps='none')
    for i in range(nb * 2):
        bx = x0 + 3 + i * 6
        sv.box(bx - 0.03, 6.15, zs - 0.5, bx + 0.03, 6.22, zs + 0.2, 'steel')
        sv.box(bx - 0.02, 6.56, zc - W, bx + 0.02, 6.62, zc - W + 0.62, 'steel')
    return sh, fl, wl, cl, sv


def room(tag, x0, x1, z0, z1, h=4.2, lights=2, doors=()):
    """Low panelled room (lobby, connectors). doors: (side, pos, half) with side in 'xXzZ' skips that span."""
    p = Part(tag)
    p.quad([(x0, 0, z0), (x1, 0, z0), (x1, 0, z1), (x0, 0, z1)], 'labfloor', (0, 1, 0))
    p.box(x0, h, z0, x1, h + 0.4, z1, 'labconc', skip='Y', solid_=True, collide=False)
    def spans(side, lo, hi):
        cuts = sorted((pos - half, pos + half) for (s, pos, half) in doors if s == side)
        out, cur = [], lo
        for (a, b) in cuts:
            if a > cur: out.append((cur, a))
            cur = b
        if cur < hi: out.append((cur, hi))
        return out
    t = 0.35
    for side in 'xXzZ':
        along_z = side in 'xX'
        lo, hi = (z0, z1) if along_z else (x0, x1)
        for (a, b) in spans(side, lo, hi):
            if along_z:
                xf = x0 if side == 'x' else x1; sg = 1 if side == 'x' else -1
                solid(min(xf, xf - sg * t), 0, a, max(xf, xf - sg * t), h, b, 'labconc')
                p.quad([(xf, 3.72, a), (xf, 3.72, b), (xf, h, b), (xf, h, a)], 'labconc', (sg, 0, 0))
                for e in (a, b):
                    p.quad([(xf, 0, e), (xf - sg * t, 0, e), (xf - sg * t, h, e), (xf, h, e)], 'labconc', (0, 0, 1 if e == a else -1))
                p.panels((xf, 0.12, a if sg > 0 else b), (0, 0, 1 if sg > 0 else -1), (sg, 0, 0), b - a, 3.6)
                p.box(min(xf, xf + sg * 0.03), 0, a, max(xf, xf + sg * 0.03), 0.12, b, 'rubber', skip='y')
            else:
                zf = z0 if side == 'z' else z1; sg = 1 if side == 'z' else -1
                solid(a, 0, min(zf, zf - sg * t), b, h, max(zf, zf - sg * t), 'labconc')
                p.quad([(a, 3.72, zf), (b, 3.72, zf), (b, h, zf), (a, h, zf)], 'labconc', (0, 0, sg))
                p.panels((b if sg > 0 else a, 0.12, zf), (-1 if sg > 0 else 1, 0, 0), (0, 0, sg), b - a, 3.6)
                p.box(a, 0, min(zf, zf + sg * 0.03), b, 0.12, max(zf, zf + sg * 0.03), 'rubber', skip='y')
    lx, lz = (x1 - x0), (z1 - z0)
    for i in range(lights):
        if lz > lx:
            c = z0 + (i + 0.5) * lz / lights
            light_panel(p, (x0 + x1) / 2 - 0.6, (x0 + x1) / 2 + 0.6, c - 1.6, c + 1.6, h - 0.012)
        else:
            c = x0 + (i + 0.5) * lx / lights
            light_panel(p, c - 1.6, c + 1.6, (z0 + z1) / 2 - 0.6, (z0 + z1) / 2 + 0.6, h - 0.012)
    return p


def pedestal(p, x, z, kind):
    col = 'amber' if kind == 'disp' else 'blue'
    p.cyl('y', x, z, 0, 0.10, 0.46, 'rubber', seg=24)
    p.cyl('y', x, z, 0.10, 0.16, 0.38, 'steel', seg=24)
    p.cyl('y', x, z, 0.16, 0.98, 0.15, 'enamel:white', seg=16, caps='none')
    p.cyl('y', x, z, 0.50, 0.62, 0.17, 'enamel:' + col, seg=16)
    p.cyl('y', x, z, 0.98, 1.06, 0.30, 'steel', seg=24)
    p.cyl('y', x, z, 1.06, 1.10, 0.26, 'enamel:dark' if kind == 'recv' else 'enamel:white', seg=24)
    if kind == 'recv':
        p.cyl('y', x, z, 1.10, 1.30, 0.13, 'enamel:dark', seg=16, caps='none')
        p.cyl('y', x, z, 1.30, 1.33, 0.16, 'steel', seg=16)
    solid_cyl(x, z, 0, 1.1, 0.34, 'enamel:white')


def bench(p, x, z, along_x=True, l=2.4):
    a, b = (l / 2, 0.24) if along_x else (0.24, l / 2)
    p.box(x - a, 0.42, z - b, x + a, 0.48, z + b, 'enamel:white', solid_=False)
    for s in (-1, 1):
        if along_x: p.box(x + s * (a - 0.2) - 0.03, 0, z - b + 0.04, x + s * (a - 0.2) + 0.03, 0.42, z + b - 0.04, 'steel')
        else: p.box(x - a + 0.04, 0, z + s * (b - 0.2) - 0.03, x + a - 0.04, 0.42, z + s * (b - 0.2) + 0.03, 'steel')
    solid(x - a, 0, z - b, x + a, 0.48, z + b, 'enamel:white', bake=False)


def booth(p, x, zc, side):
    """Observation booth let into the upper wall."""
    z = zc + side * W
    zi = z - side * 0.5
    p.box(x - 2.4, 4.3, min(z, zi), x + 2.4, 6.0, max(z, zi), 'enamel:dark', skip='z' if side < 0 else 'Z', solid_=True, collide=False)
    zg = zi - side * 0.02
    p.box(x - 2.2, 4.5, min(zi, zg), x + 2.2, 5.8, max(zi, zg), 'glass')
    for k in range(-1, 2):
        p.box(x + k * 1.45 - 0.04, 4.5, min(zg, zg - side * 0.03), x + k * 1.45 + 0.04, 5.8, max(zg, zg - side * 0.03), 'steel')
    p.box(x - 2.5, 4.22, min(z, zi - side * 0.06), x + 2.5, 4.3, max(z, zi - side * 0.06), 'steel')
    p.box(x - 2.5, 6.0, min(z, zi - side * 0.06), x + 2.5, 6.08, max(z, zi - side * 0.06), 'steel')
    p.box(x - 1.0, 5.86, min(zi, zi - side * 0.03), x + 1.0, 5.94, max(zi, zi - side * 0.03), 'light:lcool')


# ------------------------------------------------------------------------------------------ the facility
def build():
    doors, lamps, scans, peds, clocks, probes = [], [], [], [], [], []

    # ---- lobby
    lb = room('lobby', -18, -0.25, -7, 7, h=4.2, lights=3, doors=[('X', 0, 1.5)])
    lb.text('LIGHTCONE LAB', (-17.95, 2.55, 0), (0, 0, -1), (1, 0, 0), 1.05, 'enamel:amber', 0.06)
    lb.text('c = 20 m/s', (-17.95, 1.75, 0), (0, 0, -1), (1, 0, 0), 0.5, 'enamel:dark', 0.04)
    bench(lb, -12, -6.4); bench(lb, -6, -6.4); bench(lb, -12, 6.4); bench(lb, -6, 6.4)
    lb.box(-16.8, 0, -1.6, -15.6, 1.05, 1.6, 'enamel:white', solid_=True)                # desk
    lb.box(-16.85, 1.05, -1.65, -15.55, 1.09, 1.65, 'enamel:dark')
    lb.box(-16.2, 1.09, -0.5, -16.1, 1.5, 0.5, 'glass')
    lb.bevel(0.008)
    probes.append({'pos': [-9, 2.2, 0.3], 'min': [-18, 0, -7], 'max': [0, 4.2, 7]})

    # ---- hall 01: colour locks
    hall('h1', 0, 144, 0)
    w0 = cross_wall('h1.entry', 0, 0, label='01', face=-1)
    doors.append({'id': 'h1in', 'x': 0, 'z': 0})
    gates = Part('h1.gates')
    for i, gx in enumerate((36, 72, 108)):
        cross_wall('h1.gate%d' % (i + 1), gx, 0, glass_top=True)
        doors.append({'id': 'g1' + 'abc'[i], 'x': gx, 'z': 0})
        lamps.append({'id': 'l1' + 'abc'[i], 'pos': lamp_mount(gates, gx - 0.25, 0, -1), 'face': -1})
        scan_arch(gates, gx - 12, 0)
        scans.append({'id': 's1' + 'abc'[i], 'x': gx - 12, 'z': 0})
    lamps.append({'id': 'l1d', 'pos': lamp_mount(gates, 108.25, 0, 1), 'face': 1})
    scan_arch(gates, 132, 0)
    scans.append({'id': 's1d', 'x': 132, 'z': 0})
    cross_wall('h1.exit', 144, 0, face=-1)
    doors.append({'id': 'g1d', 'x': 144, 'z': 0})
    gates.bevel(0.01)
    bt = Part('h1.booth'); booth(bt, 54, 0, 1); booth(bt, 90, 0, -1)
    for i, cx in enumerate((18, 54, 90, 126)):
        probes.append({'pos': [cx + 0.3, 2.4, 0.4], 'min': [(0, 36, 72, 108)[i], 0, -6], 'max': [(36, 72, 108, 144)[i], 7, 6]})

    # ---- connector A
    room('linkA', 144.25, 151, -3.2, 23.2, h=4.2, lights=3, doors=[('x', 0, 1.5), ('x', 20, 1.5)])
    probes.append({'pos': [147.6, 2.2, 10.2], 'min': [144.25, 0, -3.2], 'max': [151, 4.2, 23.2]})

    # ---- hall 02: perishable sample
    hall('h2', -36, 144, 20, flip=True)
    cross_wall('h2.entry', 144, 20, label='02', face=1)
    doors.append({'id': 'h2in', 'x': 144, 'z': 20})
    cross_wall('h2.exit', -36, 20, face=1)
    doors.append({'id': 'h2out', 'x': -36, 'z': 20})
    pd = Part('h2.stations')
    for (pid, kind, px) in (('dA', 'disp', 134), ('rA', 'recv', 94), ('dB', 'disp', 128), ('rB', 'recv', -22), ('dC', 'disp', -26), ('rC', 'recv', -30)):
        pz = 20 + (2.7 if pid[1] != 'B' else -2.7)
        pedestal(pd, px, pz, kind)
        peds.append({'id': pid, 'kind': kind, 'x': px, 'z': pz})
        pd.box(px - 0.6, 0.0005, pz - 0.6, px + 0.6, 0.004, pz + 0.6, 'hazard', skip='y')
    # countdown board above the last receiver
    pd.box(-35.74, 3.5, 17.6, -35.6, 4.7, 22.4, 'enamel:dark')
    clocks.append({'id': 'cC', 'x': -35.58, 'y': 4.1, 'z': 20, 'nx': 1, 'nz': 0, 'w': 4.4, 'h': 0.95})
    bt = Part('h2.booth'); booth(bt, 60, 20, -1)
    for i in range(5):
        a = 144 - i * 36
        probes.append({'pos': [a - 18.3, 2.4, 20.4], 'min': [a - 36, 0, 14], 'max': [a, 7, 26]})

    # ---- connector B
    room('linkB', -43, -36.25, 16.8, 43.2, h=4.2, lights=3, doors=[('X', 20, 1.5), ('X', 40, 1.5)])
    probes.append({'pos': [-39.6, 2.2, 30.2], 'min': [-43, 0, 16.8], 'max': [-36.25, 4.2, 43.2]})

    # ---- hall 03: the ruler and the shed
    hall('h3', -36, 144, 40)
    cross_wall('h3.entry', -36, 40, label='03', face=-1)
    doors.append({'id': 'h3in', 'x': -36, 'z': 40})
    cross_wall('h3.exit', 144, 40, face=-1)
    doors.append({'id': 'h3out', 'x': 144, 'z': 40})
    rg = Part('h3.rig')
    LZ = 42.6                                                    # beam lane centre
    rg.box(-30, 0.0005, LZ - 0.62, 140, 0.004, LZ - 0.56, 'track:line', skip='yxX')
    rg.box(-30, 0.0005, LZ + 0.56, 140, 0.004, LZ + 0.62, 'track:line', skip='yxX')
    rg.box(-30, 0, LZ - 0.05, 140, 0.05, LZ + 0.05, 'steel', skip='y')                         # guide rail
    for cx in (-26.5, -19.5):                                                                 # beam cradles
        rg.box(cx - 0.12, 0, LZ - 0.45, cx + 0.12, 0.78, LZ + 0.45, 'enamel:white', keys={'Y': 'rubber'})
        rg.box(cx - 0.14, 0.78, LZ - 0.45, cx + 0.14, 0.92, LZ - 0.3, 'enamel:amber')
        rg.box(cx - 0.14, 0.78, LZ + 0.3, cx + 0.14, 0.92, LZ + 0.45, 'enamel:amber')
    rg.box(-23.9, 0.012, 38.3, -22.1, 0.017, 41.7, 'hazard', skip='y')                          # pick-up mat on the track
    # shed: 6 m housing over the beam lane
    S0, S1 = 61.0, 67.0
    for sx in (S0, S1):
        for sz in (LZ - 0.75, LZ + 0.75):
            rg.box(sx - 0.09, 0, sz - 0.09, sx + 0.09, 2.3, sz + 0.09, 'enamel:dark')
        rg.box(sx - 0.12, 2.0, LZ - 0.84, sx + 0.12, 3.9, LZ + 0.84, 'enamel:amber', keys={'x': 'hazard', 'X': 'hazard'})   # shutter housing
    rg.box(S0, 2.22, LZ - 0.84, S1, 2.3, LZ + 0.84, 'enamel:white')
    rg.box(S0 + 0.09, 0.2, LZ + 0.72, S1 - 0.09, 2.22, LZ + 0.76, 'glass')
    for k in range(1, 4):
        gx = S0 + k * (S1 - S0) / 4
        rg.box(gx - 0.04, 0, LZ + 0.70, gx + 0.04, 2.22, LZ + 0.80, 'steel')
    rg.box(S0, 0.0005, LZ - 0.84, S1, 0.005, LZ + 0.84, 'hazard', skip='y')
    rg.text('6 m', ((S0 + S1) / 2, 2.6, LZ - 0.86), (1, 0, 0), (0, 0, -1), 0.5, 'enamel:dark', 0.03)
    solid(S0, 2.0, LZ - 0.84, S1, 2.3, LZ + 0.84, 'enamel:white', collide=False)
    solid(S0, 0, LZ + 0.70, S1, 2.3, LZ + 0.8, 'glass')
    # caliper: two sensor heads 5 m apart
    for cx in (107.5, 112.5):
        rg.box(cx - 0.1, 0, LZ + 0.95, cx + 0.1, 2.1, LZ + 1.15, 'enamel:dark')
        rg.box(cx - 0.07, 1.9, LZ - 0.2, cx + 0.07, 2.04, LZ + 0.95, 'enamel:amber')
        rg.cyl('y', cx, LZ, 1.55, 1.9, 0.09, 'steel', seg=12)
        rg.box(cx - 0.04, 0.0005, LZ - 0.62, cx + 0.04, 0.006, LZ + 0.62, 'hazard', skip='y')
        solid_cyl(cx, LZ + 1.05, 0, 2.1, 0.12, 'enamel:dark')
    rg.text('5 m', (110, 2.3, LZ + 1.0), (1, 0, 0), (0, 0, -1), 0.45, 'enamel:dark', 0.03)
    rg.bevel(0.008)
    bt = Part('h3.booth'); booth(bt, 30, 40, 1)
    for i in range(5):
        a = -36 + i * 36
        probes.append({'pos': [a + 18.3, 2.4, 39.6], 'min': [a, 0, 34], 'max': [a + 36, 7, 46]})

    # ---- exit room
    ex = room('exit', 144.25, 152, 35, 45, h=4.2, lights=1, doors=[('x', 40, 1.5)])
    ex.text('TEST COMPLETE', (151.95, 2.5, 40), (0, 0, 1), (-1, 0, 0), 0.5, 'enamel:amber', 0.05)
    probes.append({'pos': [148.2, 2.2, 40.2], 'min': [144.25, 0, 35], 'max': [152, 4.2, 45]})

    # ---- props (local coordinates, origin as noted)
    d = Part('doorleaf', prop=True)       # origin: bottom centre, slides along z; 1.5 wide, 3.06 high
    d.box(-0.04, 0.02, -0.75, 0.04, 3.06, 0.75, 'panel:white')
    d.box(-0.05, 1.0, -0.75, 0.05, 1.22, 0.75, 'enamel:amber')
    d.box(-0.045, 1.7, -0.5, 0.045, 2.5, 0.5, 'glass')
    d.box(-0.05, 0.02, -0.75, 0.05, 0.2, 0.75, 'rubber')
    d.bevel(0.006)
    cn = Part('canister', prop=True)      # origin: centre, axis y
    cn.cyl('y', 0, 0, -0.10, 0.10, 0.055, 'light:lwhite', seg=14, caps='none')
    cn.cyl('y', 0, 0, -0.15, -0.10, 0.068, 'steel', seg=14); cn.cyl('y', 0, 0, 0.10, 0.15, 0.068, 'steel', seg=14)
    cn.cyl('y', 0, 0, 0.15, 0.19, 0.03, 'enamel:amber', seg=10)
    for a in range(3):
        cn.cyl('y', 0.066 * math.cos(a * 2.094), 0.066 * math.sin(a * 2.094), -0.10, 0.10, 0.008, 'steel', seg=6, caps='none')
    rgp = Part('ring', prop=True)         # indicator ring: origin centre, axis y
    rgp.cyl('y', 0, 0, -0.025, 0.025, 0.285, 'light:lwhite', seg=28, caps='none')
    bm = Part('beam', prop=True)          # ruler beam: 10 m along x, origin at mid-length on the axis
    for i in range(10):
        bm.box(-5 + i, -0.07, -0.07, -4 + i, 0.07, 0.07, 'enamel:amber' if i % 2 == 0 else 'enamel:white', skip='xX')
        bm.box(-5 + i - 0.012, -0.085, -0.085, -5 + i + 0.012, 0.085, 0.085, 'enamel:dark')
    bm.box(4.988, -0.085, -0.085, 5.012, 0.085, 0.085, 'enamel:dark')
    for s in (-1, 1):
        bm.box(min(s * 5, s * 5.1), -0.1, -0.1, max(s * 5, s * 5.1), 0.1, 0.1, 'rubber')
    for cx in (-3, 3):                    # trolleys down to the rail
        bm.box(cx - 0.1, -0.95, -0.05, cx + 0.1, -0.07, 0.05, 'steel')
        bm.box(cx - 0.22, -1.0, -0.12, cx + 0.22, -0.92, 0.12, 'enamel:dark')
    stp = Part('shutter', prop=True)      # shed shutter blade: origin bottom centre, lies in the yz plane
    stp.box(-0.03, 0, -0.72, 0.03, 1.9, 0.72, 'enamel:dark')
    for k in range(4):
        stp.box(-0.035, 0.12 + k * 0.45, -0.72, 0.035, 0.3 + k * 0.45, 0.72, 'hazard')

    MARK.update({
        'spawn': {'x': -13, 'y': 0, 'z': 0, 'yaw': -math.pi / 2},
        'bounds': {'x0': -43.5, 'x1': 152.5, 'z0': -7.5, 'z1': 46.5},
        'doors': doors, 'lamps': lamps, 'scans': scans, 'pedestals': peds, 'clocks': clocks, 'probes': probes,
        'beam': {'x': -23, 'y': 1.0, 'z': LZ, 'pick': [-24.5, -21.5]},
        'shed': {'x0': S0, 'x1': S1, 'z': LZ}, 'caliper': {'x0': 107.5, 'x1': 112.5, 'z': LZ},
        'halls': [{'id': 1, 'x0': 0, 'x1': 144, 'z': 0}, {'id': 2, 'x0': -36, 'x1': 144, 'z': 20}, {'id': 3, 'x0': -36, 'x1': 144, 'z': 40}],
        'shadowBox': {'x0': -45, 'x1': 154, 'y0': -0.5, 'y1': 9, 'z0': -9, 'z1': 48},
    })


# ------------------------------------------------------------------------------------------ Blender scene + export
def material(key):
    if key in bpy.data.materials:
        return bpy.data.materials[key]
    m, c = split(key)
    mat = bpy.data.materials.new(key)
    col = c if (c and m in TINTABLE) else AVG[m]
    mat.diffuse_color = (*[v ** (1 / 2.2) for v in col], 1)
    mat.use_nodes = True
    bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf:
        bsdf.inputs['Base Color'].default_value = (*col, 1)
        bsdf.inputs['Roughness'].default_value = {'glass': 0.05, 'labfloor': 0.25, 'panel': 0.3, 'steel': 0.35}.get(m, 0.6)
        bsdf.inputs['Metallic'].default_value = 1.0 if m == 'steel' else 0.0
        if m == 'light':
            bsdf.inputs['Emission Color'].default_value = (*col, 1)
            bsdf.inputs['Emission Strength'].default_value = 12
    mat['engine_material'] = m
    return mat


def finish_parts():
    scene = bpy.context.scene
    cols = {}
    for name in ('level', 'props', 'collision'):
        c = bpy.data.collections.new(name); scene.collection.children.link(c); cols[name] = c
    for i, part in enumerate(PARTS + PROPS):
        me = bpy.data.meshes.new(part.name)
        part.bm.normal_update()
        part.bm.to_mesh(me)
        for k in part.keys:
            me.materials.append(material(k))
        ob = bpy.data.objects.new(part.name, me)
        if part.prop:
            ob.location = (-30 - 3 * PROPS.index(part), 12, 0)     # parked beside the facility
        cols['props' if part.prop else 'level'].objects.link(ob)
        part.obj = ob
    for i, s in enumerate(SOLIDS):                                   # wire boxes, for inspection
        me = bpy.data.meshes.new('col')
        b = bmesh.new(); bmesh.ops.create_cube(b, size=2); b.to_mesh(me); b.free()
        ob = bpy.data.objects.new('col.%04d' % i, me)
        ob.location = P(s['cx'], s['cy'], s['cz']); ob.scale = (s['hx'], s['hz'], s['hy']); ob.display_type = 'WIRE'
        cols['collision'].objects.link(ob)
    cols['collision'].hide_viewport = True; cols['collision'].hide_render = True
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sun.data.energy = 4
    sun.rotation_euler = (math.radians(28), 0, math.radians(35)); scene.collection.objects.link(sun)
    cam = bpy.data.objects.new('camera', bpy.data.cameras.new('camera')); cam.location = P(-14, 1.65, 0)
    cam.rotation_euler = (math.radians(90), 0, math.radians(-90)); scene.collection.objects.link(cam); scene.camera = cam


def export():
    mats, chunks, meta_props = [], [], {}
    def mat_id(name):
        if name not in mats: mats.append(name)
        return mats.index(name)
    def dump(parts):
        pos, nrm, mt, tint, idx, seen = [], [], [], [], [], {}
        for part in parts:
            bm = part.bm.copy()
            bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
            bm.normal_update()
            info = []
            for k in part.keys:
                m, c = split(k)
                info.append((mat_id(m), tuple(int(round(min(1, max(0, v)) * 255)) for v in (c if c else (0.5, 0.5, 0.5)))))
            for f in bm.faces:
                mi, tc = info[f.material_index]
                fv = list(f.verts)
                # quads are written as two consecutive triangles sharing a diagonal (the loader relies on it)
                if len(fv) == 4:
                    c = [x.co for x in fv]
                    ok = (c[1] - c[0]).cross(c[2] - c[0]).dot(f.normal) > 0 and (c[2] - c[0]).cross(c[3] - c[0]).dot(f.normal) > 0
                    fv = [fv[0], fv[1], fv[2], fv[0], fv[2], fv[3]] if ok else [fv[1], fv[2], fv[3], fv[1], fv[3], fv[0]]   # concave: other diagonal
                for v in fv:
                    b = v.co; n = v.normal if f.smooth else f.normal
                    p = (round(b.x, 4), round(b.z, 4), round(-b.y, 4))
                    q = (int(round(n.x * 127)), int(round(n.z * 127)), int(round(-n.y * 127)))
                    key = (p, q, mi, tc)
                    i = seen.get(key)
                    if i is None:
                        i = seen[key] = len(pos); pos.append(p); nrm.append(q); mt.append(mi); tint.append(tc)
                    idx.append(i)
            bm.free()
        nv = len(pos)
        a = np.zeros((nv, 4), np.int8); a[:, :3] = np.array(nrm, np.int8).reshape(-1, 3)
        b = np.zeros((nv, 4), np.uint8); b[:, :3] = np.array(tint, np.uint8).reshape(-1, 3); b[:, 3] = np.array(mt, np.uint8)
        return nv, len(idx), np.array(pos, '<f4').tobytes() + a.tobytes() + b.tobytes() + np.array(idx, '<u4').tobytes()
    off = 0
    nv, ni, blob = dump(PARTS); chunks.append(blob)
    level = {'nv': nv, 'ni': ni, 'offset': off}; off += len(blob)
    for part in PROPS:
        nv, ni, blob = dump([part]); chunks.append(blob)
        meta_props[part.name] = {'nv': nv, 'ni': ni, 'offset': off}; off += len(blob)
    os.makedirs(os.path.join(ROOT, 'assets'), exist_ok=True)
    with open(os.path.join(ROOT, 'assets', 'lab.bin'), 'wb') as f:
        for c in chunks: f.write(c)
    meta = {'materials': mats, 'level': level, 'props': meta_props, 'solids': SOLIDS, 'info': MARK, 'emit': EMIT}
    with open(os.path.join(ROOT, 'assets', 'lab.json'), 'w') as f:
        json.dump(meta, f, separators=(',', ':'))
    print('exported: %d verts, %d tris, %d solids, %d bytes' % (level['nv'], level['ni'] // 3, len(SOLIDS), off))


if __name__ == '__main__':
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build()
    finish_parts()
    export()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, 'blender', 'lab.blend'), compress=True)
    print('saved blender/lab.blend')
