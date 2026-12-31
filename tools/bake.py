"""Blender: renders each page of the specimen table straight from above, twice.
  blender -b -t 6 --python tools/bake.py -- <layout.json> <wood.png> <out dir> [page ...]
<page>_a.png: slides lit, keys off.   <page>_b.png: slides dark, keys lit.   MIT, (c) 2026 GreasyCratez."""
import json
import math
import random
import sys

import bmesh
import bpy

args = sys.argv[sys.argv.index("--") + 1:]
LAYOUT, WOOD, OUT = args[0], args[1], args[2]
ONLY = args[3:]
L = json.load(open(LAYOUT))
W, H = 1280, 628


def lin(c):
    return tuple(((v / 255) / 12.92 if v / 255 <= .04045 else (((v / 255) + .055) / 1.055) ** 2.4) for v in c[:3]) + (1.0,)


def P(px, py):
    return (px - W / 2) / 100.0, (H / 2 - py) / 100.0


MATS = {}


def mat(name, color, metal=0.0, rough=.5, emit=None, strength=0.0, coat=0.0, bump=0.0, scale=60.0):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(color)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = .08
    if emit is not None:
        b.inputs["Emission Color"].default_value = lin(emit)
        b.inputs["Emission Strength"].default_value = strength
    if bump:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        no = nt.nodes.new("ShaderNodeTexNoise")
        no.inputs["Scale"].default_value = scale
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        bp.inputs["Distance"].default_value = .02
        nt.links.new(tc.outputs["Object"], no.inputs["Vector"])
        nt.links.new(no.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    MATS[name] = m
    return m


def link(me, name, m, bevel=0.0, seg=2, smooth=False):
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    me.materials.append(m)
    if bevel:
        md = o.modifiers.new("b", "BEVEL")
        md.width = bevel
        md.segments = seg
        md.limit_method = "ANGLE"
        md.angle_limit = math.radians(40)
    if smooth:
        for f in me.polygons:
            f.use_smooth = True
    return o


def prism(pts, z0, z1, m, bevel=0.0, seg=2, name="p"):
    bm = bmesh.new()
    a = [bm.verts.new((x, y, z0)) for x, y in pts]
    b = [bm.verts.new((x, y, z1)) for x, y in pts]
    bm.faces.new(b)
    bm.faces.new(a[::-1])
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(me, name, m, bevel, seg)


def rbox(x, y, w, h, r, z0, z1, m, bevel=.02, seg=2):
    """a rounded rectangle given in page pixels, standing from z0 to z1"""
    pts = []
    r = min(r, w / 2 - .5, h / 2 - .5)
    for cx, cy, a0 in ((x + w - r, y + r, 0), (x + r, y + r, 90), (x + r, y + h - r, 180), (x + w - r, y + h - r, 270)):
        for i in range(6):
            t = math.radians(a0 + 18 * i)
            pts.append(P(cx + r * math.cos(t), cy - r * math.sin(t)))
    return prism(pts, z0, z1, m, bevel, seg)


def disc(px, py, r, z0, z1, m, n=72, bevel=.012, teeth=0.0):
    cx, cy = P(px, py)
    pts = []
    for i in range(n):
        a = math.tau * i / n
        rr = (r - (teeth if i % 2 else 0)) / 100.0
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return prism(pts, z0, z1, m, bevel, 1)


def torus(px, py, major, minor, z, m, squash=1.0):
    cx, cy = P(px, py)
    bpy.ops.mesh.primitive_torus_add(major_radius=major / 100, minor_radius=minor / 100, major_segments=128, minor_segments=20, location=(cx, cy, z))
    o = bpy.context.object
    o.scale.z = squash
    o.data.materials.append(m)
    for f in o.data.polygons:
        f.use_smooth = True
    return o


def screw(px, py, z):
    disc(px, py, 8.5, z, z + .012, mat("csink", (16, 20, 26), .7, .35), bevel=.005)
    disc(px, py, 6.5, z, z + .035, mat("screw", (52, 58, 66), .9, .3), bevel=.012)
    a = random.uniform(0, math.pi)
    for k in (0, math.pi / 2):
        cx, cy = P(px, py)
        dx, dy = math.cos(a + k) * .045, math.sin(a + k) * .045
        ex, ey = -math.sin(a + k) * .009, math.cos(a + k) * .009
        prism([(cx + dx + ex, cy + dy + ey), (cx - dx + ex, cy - dy + ey), (cx - dx - ex, cy - dy - ey), (cx + dx - ex, cy + dy - ey)],
              z + .03, z + .036, mat("slot", (6, 8, 10), .3, .5))


def knob(px, py, d):
    r = d / 2.0
    h = d / 100.0 * .36
    z = TOP
    torus(px, py, r + 3.5, 1.6, z + .02, mat("collar", (200, 222, 240), 0, .3, (170, 214, 255), .55))
    disc(px, py, r + 1.2, z, z + .05, mat("kfoot", (60, 66, 74), .9, .35))
    disc(px, py, r, z + .04, z + h, mat("steel", (188, 192, 198), 1.0, .30), n=int(d * 1.1) // 2 * 2, bevel=.018, teeth=r * .075)
    disc(px, py, r * .80, z + h - .01, z + h + .045, mat("steeltop", (214, 217, 222), .92, .27, bump=.05, scale=220), bevel=.04)


def lens(cx, cy, r):
    z = TOP
    disc(cx, cy, r + 3, z, z + .03, mat("lensbed", (16, 20, 26), .5, .4), n=128)
    disc(cx, cy, r, z + .02, z + .11, mat("lensknurl", (190, 194, 198), 1.0, .33), n=300, teeth=4.0, bevel=.015)
    torus(cx, cy, r - 12, 8, z + .11, mat("bezel", (196, 200, 205), 1.0, .17), .7)
    disc(cx, cy, r - 19, z + .02, z + .12, mat("stage", (1, 2, 4), 0, 1.0), n=128, bevel=.006)
    MATS["stage"].node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = .06
    torus(cx, cy, r - 22, 1.6, z + .125, mat("rimlight", (90, 140, 200), 0, .4, (110, 170, 255), 1.5))


def build(name, lit):
    global TOP
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MATS.clear()
    random.seed(7)
    s = bpy.context.scene
    page = L[name]
    # desk
    me = bpy.data.meshes.new("desk")
    x, y = 6.6, 3.4
    me.from_pydata([(-x, -y, -.02), (x, -y, -.02), (x, y, -.02), (-x, y, -.02)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = c
    m = mat("wood", (110, 76, 50), 0, .42)
    tex = m.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(WOOD)
    m.node_tree.links.new(tex.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    link(me, "desk", m)
    # the slab: bead-blasted graphite-blue aluminium with a machined chamfer
    px, py, pw, ph = L["plate"]
    TOP = .26
    rbox(px, py, pw, ph, 16, .0, TOP, mat("alu", (44, 64, 98), .72, .36, bump=.11, scale=95), bevel=.055, seg=1)
    for sx in (px + 14, px + pw - 14):
        for sy in (py + 14, py + ph - 14):
            screw(sx, sy, TOP)
    for p in page["panels"]:
        if p["kind"] == "head":                              # ink only
            continue
        x, y, w, h = p["x"], p["y"], p["w"], p["h"]
        if p["kind"] == "nameplate":
            rbox(x, y, w, h, 6, TOP, TOP + .045, mat("plate", (178, 184, 190), .7, .45, bump=.04, scale=200), bevel=.012)
            for sx in (x + 11, x + w - 11):
                for sy in (y + 11, y + h - 11):
                    disc(sx, sy, 4.2, TOP + .04, TOP + .07, mat("rivet", (170, 176, 182), 1.0, .25), bevel=.015)
        elif p["kind"] == "groove":
            rbox(x, y, w, h, 12, TOP - .01, TOP + .006, mat("groove", (28, 42, 64), .6, .5), bevel=.004)
        else:
            rbox(x, y, w, h, 1, TOP, TOP + .012, mat("rule", (150, 160, 172), .8, .35), bevel=.003)
    for k in page["knobs"]:
        knob(k["cx"], k["cy"], k["d"])
    for w in page["windows"]:
        x, y, ww, wh = w["cx"] - w["w"] / 2, w["cy"] - w["h"] / 2, w["w"], w["h"]
        rbox(x - 2.5, y - 2.5, ww + 5, wh + 5, 8, TOP, TOP + .022, mat("frame", (150, 158, 168), .9, .3), bevel=.008)
        rbox(x, y, ww, wh, 6, TOP + .01, TOP + .028, mat("pane", (5, 7, 11), 0, .5), bevel=.004)
    if "lens" in page:
        lens(*page["lens"])
    for sl in page["slides"]:
        x, y, w, h, c = sl["x"], sl["y"], sl["w"], sl["h"], L["colours"][sl["lane"]]
        rbox(x - 4, y - 4, w + 8, h + 8, 8, TOP, TOP + .02, mat("bed", (14, 18, 24), .5, .45), bevel=.006)
        if not lit:
            m = mat("slide%d" % sl["lane"], tuple(int(v * .45) for v in c), 0, .18, c, .72, coat=.35)
        else:
            m = mat("slided%d" % sl["lane"], tuple(int(v * .12 + 66) for v in c), 0, .12, coat=.8)
        rbox(x, y, w, h, 6, TOP + .02, TOP + .085, m, bevel=.016)
        rbox(x + 7, y + 14, w - 14, h - 28, 3, TOP + .085, TOP + .092, mat("paper", (232, 228, 214) if not lit else (196, 194, 184), 0, .85, (238, 234, 220), .06 if not lit else .0), bevel=.002)
    for k in page["keys"]:
        x, y, w, h = k["cx"] - k["w"] / 2, k["cy"] - k["h"] / 2, k["w"], k["h"]
        rbox(x - 2, y - 2, w + 4, h + 4, 10, TOP, TOP + .02, mat("well", (10, 13, 18), .4, .45), bevel=.006)
        if "step" in k:
            m = mat("steplit", (255, 244, 224), 0, .25, (255, 236, 206), .75, coat=.5) if lit else mat("stepoff", (86, 98, 114), 0, .2, coat=.7)
        elif "lane" in k:
            c = L["colours"][k["lane"]]
            m = mat("keylit%d" % k["lane"], c, 0, .25, c, .72, coat=.4) if lit else mat("keyoff%d" % k["lane"], tuple(int(v * .2 + 24) for v in c), .2, .3, coat=.5)
        else:
            m = mat("keylit", (220, 240, 255), 0, .25, (196, 230, 255), .72, coat=.4) if lit else mat("keyoff", (44, 52, 64), .3, .34, coat=.4)
        rbox(x + 2, y + 2, w - 4, h - 4, 8, TOP + .02, TOP + .14, m, bevel=.04, seg=3)
    # camera and light
    cam = bpy.data.cameras.new("c")
    cam.type = "ORTHO"
    cam.ortho_scale = W / 100.0
    co = bpy.data.objects.new("c", cam)
    s.collection.objects.link(co)
    co.location = (0, 0, 20)
    s.camera = co
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 2.6
    sun.color = (1.0, .92, .80)
    sun.angle = math.radians(24)
    so = bpy.data.objects.new("sun", sun)
    s.collection.objects.link(so)
    so.rotation_euler = (math.radians(-34), math.radians(-30), 0)          # from the upper left
    for nm, loc, e, col, size in (("soft", (-4.5, 3.0, 7.5), 150, (1.0, .95, .88), 9.0), ("cool", (6.0, -1.5, 3.0), 36, (.82, .90, 1.0), 3.0)):
        a = bpy.data.lights.new(nm, "AREA")
        a.energy, a.color, a.size = e, col, size
        ao = bpy.data.objects.new(nm, a)
        s.collection.objects.link(ao)
        ao.location = loc
        ao.rotation_euler = (math.atan2(-loc[1], -loc[2]) * -1 if False else math.atan2(loc[1], loc[2]) * -1, math.atan2(loc[0], loc[2]), 0)
    wd = bpy.data.worlds.new("w")
    s.world = wd
    wd.use_nodes = True
    bg = wd.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (.62, .68, .78, 1)
    bg.inputs["Strength"].default_value = .55
    s.render.engine = "CYCLES"
    s.cycles.samples = 40
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 4
    s.view_settings.view_transform = "Standard"
    s.render.resolution_x, s.render.resolution_y = W, H
    s.render.image_settings.file_format = "PNG"


for name in ONLY or L["pages"]:
    for tag, lit in (("a", False), ("b", True)):
        build(name, lit)
        bpy.context.scene.render.filepath = "%s/%s_%s.png" % (OUT, name, tag)
        bpy.ops.render.render(write_still=True)
        print("BAKED", name, tag, flush=True)
