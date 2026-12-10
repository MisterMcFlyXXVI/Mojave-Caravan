"""
Mojave Caravan: procedural 3D tabletop props -> transparent PNG sprites.

Run (needs `pip install bpy`, Blender 4.x/5.x as a python module, no GUI or GPU):

    python3 tools/blender/build_props.py                # all four, final quality
    python3 tools/blender/build_props.py caps nuke      # just some
    python3 tools/blender/build_props.py radio --preview  # fast 50% draft into /tmp-ish dir

Every prop is modelled from primitives / lathes, shaded with procedural
worn-paint materials, lit by the same shared studio rig (warm amber key,
dusty-blue rim, dim fill, shadow-catcher table) and shot with the same
85mm telephoto camera at a 35 degree tabletop tilt.
"""
import bpy, bmesh, math, os, sys, random
from mathutils import Vector, Matrix, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'assets', 'props')

# ------------------------------------------------------------------ utils
def lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
def hexc(h):
    h = h.lstrip('#'); return tuple(lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))
def rgb(r, g, b):  # sRGB 0-255 -> linear
    return (lin(r / 255), lin(g / 255), lin(b / 255))

def smooth_by_angle(obj, deg=40):
    me = obj.data; bm = bmesh.new(); bm.from_mesh(me)
    for f in bm.faces: f.smooth = True
    for e in bm.edges:
        e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(deg))
    bm.to_mesh(me); bm.free(); me.update()

def new_obj(name, me, coll):
    o = bpy.data.objects.new(name, me); coll.objects.link(o); return o

def lathe(name, prof, coll, segs=96, mod=None, mats=None, smooth=40):
    """Revolve a (r,z) profile bottom->top around Z. mod(i,theta,r,z)->(r,z). mats(i)->slot of band i."""
    me = bpy.data.meshes.new(name); bm = bmesh.new(); rings = []
    for i, (r, z) in enumerate(prof):
        if r < 1e-6: rings.append([bm.verts.new((0, 0, z))]); continue
        ring = []
        for j in range(segs):
            t = 2 * math.pi * j / segs; rr, zz = (r, z) if not mod else mod(i, t, r, z)
            ring.append(bm.verts.new((rr * math.cos(t), rr * math.sin(t), zz)))
        rings.append(ring)
    for i in range(len(prof) - 1):
        a, b = rings[i], rings[i + 1]; mi = mats(i) if mats else 0
        for j in range(segs):
            k = (j + 1) % segs
            if len(a) == 1: f = bm.faces.new((a[0], b[k], b[j]))
            elif len(b) == 1: f = bm.faces.new((a[j], a[k], b[0]))
            else: f = bm.faces.new((a[j], a[k], b[k], b[j]))
            f.material_index = mi
    bm.to_mesh(me); bm.free()
    o = new_obj(name, me, coll); smooth_by_angle(o, smooth); return o

def box(name, size, loc, coll, rot=(0, 0, 0), bevel=0.0):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co.x *= size[0]; v.co.y *= size[1]; v.co.z *= size[2]
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = new_obj(name, me, coll); o.location = loc; o.rotation_euler = rot
    if bevel: bev(o, bevel)
    smooth_by_angle(o, 35); return o

def bev(o, w, seg=2, ang=35):
    m = o.modifiers.new('bev', 'BEVEL'); m.width = w; m.segments = seg
    m.limit_method = 'ANGLE'; m.angle_limit = math.radians(ang); return m

def cyl_between(name, p0, p1, r, coll, segs=24, r1=None, caps=True):
    p0 = Vector(p0); p1 = Vector(p1); d = p1 - p0; L = d.length
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=caps, segments=segs, radius1=r, radius2=(r if r1 is None else r1), depth=L)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = new_obj(name, me, coll); o.location = (p0 + p1) / 2
    o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler(); smooth_by_angle(o, 50); return o

def sphere(name, loc, r, coll, scale=(1, 1, 1), seg=16):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2 + 1, radius=r)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = new_obj(name, me, coll); o.location = loc; o.scale = scale; smooth_by_angle(o, 80); return o

def join(objs, name):
    for o in bpy.context.selected_objects: o.select_set(False)
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join(); objs[0].name = name; return objs[0]

def catmull(pts, n):
    """Smooth (r,z) curve through control points, n samples per segment."""
    P = [pts[0]] + list(pts) + [pts[-1]]; out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n; t2 = t * t; t3 = t2 * t
            out.append(tuple(0.5 * ((2 * p1[c]) + (-p0[c] + p2[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t2 + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t3) for c in (0, 1)))
    out.append(pts[-1]); return out

# ------------------------------------------------------------------ material DSL
class MB:
    def __init__(s, name):
        s.mat = bpy.data.materials.new(name); s.mat.use_nodes = True
        s.nodes = s.mat.node_tree.nodes; s.links = s.mat.node_tree.links; s.nodes.clear()
        tc = s.node('ShaderNodeTexCoord'); s.obj = tc.outputs['Object']; s.gen = tc.outputs['Generated']
    def node(s, t, **kw):
        n = s.nodes.new(t)
        for k, v in kw.items(): setattr(n, k, v)
        return n
    def put(s, sock, v):
        if isinstance(v, bpy.types.NodeSocket): s.links.new(v, sock)
        elif isinstance(v, (tuple, list)):
            n = len(sock.default_value); sock.default_value = (tuple(v) + (1.0,))[:n]
        else: sock.default_value = v
    def math(s, op, a, b=None, c=None, clamp=False):
        n = s.node('ShaderNodeMath', operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is not None: s.put(n.inputs[i], v)
        return n.outputs[0]
    def vmath(s, op, a, b=None):
        n = s.node('ShaderNodeVectorMath', operation=op); s.put(n.inputs[0], a)
        if b is not None: s.put(n.inputs[1], b)
        return n
    def xyz(s, vec):
        n = s.node('ShaderNodeSeparateXYZ'); s.links.new(vec, n.inputs[0]); return n.outputs[0], n.outputs[1], n.outputs[2]
    def comb(s, x, y, z):
        n = s.node('ShaderNodeCombineXYZ'); s.put(n.inputs[0], x); s.put(n.inputs[1], y); s.put(n.inputs[2], z); return n.outputs[0]
    def ramp(s, fac, stops, interp='LINEAR'):
        n = s.node('ShaderNodeValToRGB'); n.color_ramp.interpolation = interp
        el = n.color_ramp.elements
        while len(el) > len(stops): el.remove(el[-1])
        while len(el) < len(stops): el.new(0.5)
        for e, (p, c) in zip(el, stops):
            e.position = p; e.color = (tuple(c) + (1.0,))[:4] if isinstance(c, (tuple, list)) else (c, c, c, 1)
        s.links.new(fac, n.inputs[0]); return n.outputs[0]
    def mix(s, fac, a, b):
        n = s.node('ShaderNodeMix', data_type='RGBA'); s.put(n.inputs[0], fac); s.put(n.inputs[6], a); s.put(n.inputs[7], b); return n.outputs[2]
    def fmix(s, fac, a, b):
        n = s.node('ShaderNodeMix', data_type='FLOAT'); s.put(n.inputs[0], fac); s.put(n.inputs[2], a); s.put(n.inputs[3], b); return n.outputs[0]
    def mapped(s, scale, vec=None, loc=(0, 0, 0)):
        n = s.node('ShaderNodeMapping'); s.links.new(vec or s.obj, n.inputs[0])
        n.inputs[1].default_value = loc; n.inputs[3].default_value = (scale,) * 3 if not isinstance(scale, tuple) else scale
        return n.outputs[0]
    def noise(s, vec, scale, detail=4, rough=.5, dist=0.0):
        n = s.node('ShaderNodeTexNoise'); s.links.new(vec, n.inputs[0]); n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail; n.inputs['Roughness'].default_value = rough
        n.inputs['Distortion'].default_value = dist; return n.outputs[0]
    def ao(s, dist, inside=False, samples=12):
        n = s.node('ShaderNodeAmbientOcclusion', inside=inside, samples=samples); n.inputs['Distance'].default_value = dist; return n.outputs['AO']
    def principled(s, **kw):
        p = s.node('ShaderNodeBsdfPrincipled')
        for k, v in kw.items():
            s.put(p.inputs[k.replace('_', ' ')], v)
        out = s.node('ShaderNodeOutputMaterial'); s.links.new(p.outputs[0], out.inputs[0]); return p
    def bump(s, h, strength=.2, dist=.1):
        n = s.node('ShaderNodeBump'); n.inputs['Strength'].default_value = strength; n.inputs['Distance'].default_value = dist
        s.links.new(h, n.inputs['Height']); return n.outputs[0]

def worn(name, paint, metal=(0.5, 0.5, 0.52), prough=.55, mrough=.38, edge=.1, chip=.5, scale=1.0, rust=None,
         dust=.25, metallic_wear=True, dirt=.6, bump=.2, seed=0, bare_edge_only=False, wear_bias=0.0, dustcol=(0.55, 0.43, 0.28), streak=0.0, brushed=False):
    """Chipped-paint / oxidised metal / dust material.  paint = RGB tuple or fn(MB)->colour socket."""
    b = MB(name); off = (seed * 7.31, seed * 3.17, seed * 5.77)
    pc = paint(b) if callable(paint) else paint
    nv = b.mapped(1.0, loc=off)
    big = b.noise(b.mapped(scale * .7, loc=off), 5, 8, .6)          # blotches
    fine = b.noise(b.mapped(scale * 2.0, loc=off), 60, 3, .5)       # speckle
    mid = b.noise(b.mapped(scale * 1.0, loc=off), 18, 5, .55, .3)
    bv = b.node('ShaderNodeBevel', samples=8); bv.inputs['Radius'].default_value = edge
    geo0 = b.node('ShaderNodeNewGeometry')
    dt = b.vmath('DOT_PRODUCT', bv.outputs[0], geo0.outputs['Normal']).outputs['Value']
    edgem = b.math('MULTIPLY', b.math('SUBTRACT', 1.0, dt), 7.0, clamp=True)   # 0 flat .. 1 sharp edge
    pm = b.ramp(geo0.outputs['Pointiness'], [(.56, 0), (.68, 1)])               # convex corners / rounded rims
    edgem = b.math('MAXIMUM', edgem, pm)
    w = b.math('ADD', edgem, b.math('MULTIPLY', b.math('SUBTRACT', mid, .5), .9 * chip))
    w = b.math('ADD', w, wear_bias)
    mask = b.ramp(w, [(.30, 0), (.46, 1)])
    # random flat chips away from edges
    if not bare_edge_only:
        t0 = .72 - .15 * min(chip, 1.4)
        chips = b.ramp(b.math('MULTIPLY', big, b.math('ADD', .55, fine)), [(t0, 0), (t0 + .04, 1)])
        mask = b.math('MAXIMUM', mask, b.math('MULTIPLY', chips, .85))
    # metal underneath: bare or rusty
    if rust is not None:
        rm = b.ramp(big, [(.38, 0), (.62, 1)])
        metalc = b.mix(rm, metal, rust)
        metalrough = b.fmix(rm, mrough, .85)
        metalness = b.math('SUBTRACT', 1.0, b.math('MULTIPLY', rm, .8))
    else:
        metalc = metal; metalrough = mrough; metalness = 1.0 if metallic_wear else 0.0
    col = b.mix(mask, pc, metalc)
    if streak:
        sn = b.noise(b.mapped((14 * scale, 14 * scale, 1.1 * scale), loc=off), 1.0, 5, .6)
        sm = b.math('MULTIPLY', b.ramp(sn, [(.52, 0), (.72, 1)]), streak)
        col = b.mix(sm, col, (rust or rgb(110, 54, 24)))
    # dirt in crevices, dust on up-facing surfaces
    ao_o = b.ao(0.5 * (scale if scale < 3 else 1) if False else 0.6, inside=False, samples=8)
    crev = b.math('SUBTRACT', 1.0, ao_o)
    col = b.mix(b.math('MULTIPLY', crev, dirt), col, (0.03, 0.025, 0.02))
    geo = b.node('ShaderNodeNewGeometry'); nz = b.xyz(geo.outputs['Normal'])[2]
    dm = b.math('MULTIPLY', b.ramp(nz, [(.2, 0), (.85, 1)]), b.math('MULTIPLY', b.ramp(big, [(.3, .2), (.7, 1)]), dust))
    col = b.mix(dm, col, dustcol)
    rough = b.fmix(mask, prough, metalrough); rough = b.math('ADD', rough, b.math('MULTIPLY', b.math('SUBTRACT', fine, .5), .25))
    rough = b.math('ADD', rough, b.math('MULTIPLY', dm, .35), clamp=True)
    mtl = b.math('MULTIPLY', mask, metalness) if (metallic_wear or rust is not None) else 0.0
    p = b.principled(Base_Color=col, Metallic=mtl, Roughness=rough)
    hb = b.math('ADD', b.math('MULTIPLY', fine, .6), b.math('MULTIPLY', mid, .4))
    if brushed: hb = b.math('ADD', hb, b.math('MULTIPLY', b.noise(b.mapped((.5, 90, .5)), 1.0, 2, .5), 1.2))
    bn = b.bump(hb, bump, .05 * max(scale, .1) ** -0.5 * 0.5)
    b.links.new(bn, p.inputs['Normal'])
    return b.mat

def emissive(name, col, strength, pattern=None):
    b = MB(name); em = b.node('ShaderNodeEmission'); c = pattern(b) if pattern else col
    b.put(em.inputs['Color'], c); em.inputs['Strength'].default_value = strength
    out = b.node('ShaderNodeOutputMaterial'); b.links.new(em.outputs[0], out.inputs[0]); return b.mat

def plain(name, col, rough=.5, metal=0.0, **kw):
    b = MB(name); b.principled(Base_Color=col, Roughness=rough, Metallic=metal, **kw); return b.mat

def give(o, *mats):
    for m in mats: o.data.materials.append(m)

# ------------------------------------------------------------------ studio rig
def reset(res):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; r = sc.render
    sc.render.engine = 'CYCLES'
    cy = sc.cycles; cy.device = 'CPU'; cy.use_denoising = True
    try: cy.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    cy.max_bounces = 8; cy.diffuse_bounces = 3; cy.glossy_bounces = 4; cy.transmission_bounces = 6; cy.transparent_max_bounces = 8
    cy.sample_clamp_indirect = 8
    r.resolution_x, r.resolution_y = res; r.resolution_percentage = 100
    r.film_transparent = True
    r.image_settings.file_format = 'PNG'; r.image_settings.color_mode = 'RGBA'; r.image_settings.color_depth = '16'
    r.image_settings.compression = 70
    vs = sc.view_settings; vs.view_transform = 'Standard'; vs.look = 'None'; vs.exposure = 0.0
    sc.display_settings.display_device = 'sRGB'
    # dim warm-dusty world: only for bounce fill / metal reflections (film is transparent)
    w = bpy.data.worlds.new('W'); w.use_nodes = True; sc.world = w
    bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (*rgb(150, 138, 122), 1); bg.inputs[1].default_value = 0.6
    return sc

def studio(sc, S):
    """S = characteristic prop size in cm; the rig scales with it so every prop is lit identically."""
    coll = bpy.data.collections.new('Studio'); sc.collection.children.link(coll)
    # shadow-catching table
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=S * 30)
    me = bpy.data.meshes.new('table'); bm.to_mesh(me); bm.free()
    g = new_obj('ShadowCatcher', me, coll); g.is_shadow_catcher = True
    def light(name, pos, col, power, size, tgt=(0, 0, 0.3)):
        d = bpy.data.lights.new(name, 'AREA'); d.energy = power * S * S; d.color = col; d.size = size * S; d.shape = 'DISK'
        o = new_obj(name, d, coll); o.location = Vector(pos) * S
        o.rotation_euler = (Vector(tgt) * S - o.location).to_track_quat('-Z', 'Y').to_euler(); return o
    light('Key_Amber', (-1.15, -1.0, 1.9), hexc('#ffb642'), 190, 1.1)      # overhead hanging lamp
    light('Rim_Blue', (1.25, 1.55, 1.7), hexc('#8ab4f8'), 430, 0.7)          # twilight through the window
    light('Fill', (1.6, -1.8, 0.9), rgb(255, 238, 220), 70, 1.8)            # soft warm bounce
    return coll

def camera(sc, objs, res, margin=.9, elev=35.0, az=0.0, shadow_k=.35):
    """85mm telephoto, 35 deg tabletop tilt, auto-framed on the subject (+ its contact shadow)."""
    from bpy_extras.object_utils import world_to_camera_view
    cd = bpy.data.cameras.new('Cam'); cd.lens = 85; cd.sensor_width = 36; cd.clip_start = .5; cd.clip_end = 5000
    cam = new_obj('Cam', cd, sc.collection); sc.camera = cam
    bpy.context.view_layer.update()
    pts = []; h = 0
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c); pts.append(w); h = max(h, w.z)
    shadow = [Vector((p.x + p.z * .8 * shadow_k, p.y + p.z * .9 * shadow_k, 0)) for p in pts]   # key from front-left
    pts = pts + shadow
    ctr = sum(pts, Vector()) / len(pts); ctr.z = h * .4
    e, a = math.radians(elev), math.radians(az); dirv = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    dist = 60.0; shx = shy = 0.0
    for _ in range(14):
        cam.location = ctr + dirv * dist
        cam.rotation_euler = (-dirv).to_track_quat('-Z', 'Y').to_euler()
        cd.shift_x, cd.shift_y = shx, shy
        bpy.context.view_layer.update()
        uv = [world_to_camera_view(sc, cam, p) for p in pts]
        x0, x1 = min(u.x for u in uv), max(u.x for u in uv); y0, y1 = min(u.y for u in uv), max(u.y for u in uv)
        wx, wy = x1 - x0, y1 - y0
        ar = res[0] / res[1]; scale = max(wx, wy) / margin if ar >= 1 else max(wx, wy) / margin
        dist *= max(wx, wy) / margin if True else 1
        cx, cy = (x0 + x1) / 2 - .5, (y0 + y1) / 2 - .5
        shx += cx; shy += cy * (res[1] / res[0])
    cd.shift_x, cd.shift_y = shx, shy
    return cam

# ------------------------------------------------------------------ prop 1: caps + chips
def make_caps(coll):
    # --- materials
    def enamel(base, accent, seed):
        def pat(b):
            x, y, z = b.xyz(b.obj); r = b.math('SQRT', b.math('ADD', b.math('MULTIPLY', x, x), b.math('MULTIPLY', y, y)))
            ang = b.math('ARCTAN2', y, x)
            ring = b.ramp(b.math('ABSOLUTE', b.math('SUBTRACT', r, 0.84)), [(.0, 1), (.075, 1), (.095, 0)], 'LINEAR')
            lim = b.math('SUBTRACT', b.math('ADD', .30, b.math('MULTIPLY', b.math('COSINE', b.math('MULTIPLY', ang, 5.0)), .12)), r)
            star = b.ramp(lim, [(0, 0), (.015, 1)])
            dots = b.ramp(b.math('ABSOLUTE', b.math('SUBTRACT', r, .5)), [(.0, 0), (.0, 0)])  # placeholder (kept simple)
            m = b.math('MAXIMUM', ring, star)
            return b.mix(m, base, accent)
        return worn(f'Enamel_{seed}', pat, metal=rgb(165, 165, 160), mrough=.33, prough=.38, edge=.07, chip=.42, scale=2.2,
                    dust=.06, dirt=.4, seed=seed, wear_bias=-.04)
    crim = rgb(118, 14, 16); cream = rgb(226, 206, 160); mustard = rgb(196, 150, 60)
    e1, e2, e3 = enamel(crim, cream, 1), enamel(cream, crim, 2), enamel(crim, cream, 3)
    tin = worn('Tin', rgb(170, 170, 166), metal=rgb(170, 170, 166), prough=.36, mrough=.36, edge=.2, chip=0, scale=2,
               dust=.12, dirt=.5, seed=4, rust=rgb(120, 66, 34), bare_edge_only=True, wear_bias=2.0)
    under = worn('Tarnish', rgb(95, 90, 82), metal=rgb(95, 88, 78), prough=.55, mrough=.5, edge=.2, chip=0, scale=2, dust=.2, dirt=.8,
                 seed=5, rust=rgb(96, 52, 28), bare_edge_only=True, wear_bias=2.0)

    prof = [(1.38, 0.0), (1.33, .14), (1.25, .36), (1.19, .54), (1.12, .61), (.98, .66), (.55, .665), (.0, .64)]
    N = 21 * 8
    def mod(i, t, r, z):
        # i: ring index; crimp amplitude fades from lip to shoulder
        amp = [1.0, .95, .75, .35, 0, 0, 0, 0][i] * .12
        return r + amp * (abs(math.sin(10.5 * t)) ** .8 - .45), z
    def cap(name, mat_top):
        o = lathe(name, prof, coll, segs=N, mod=mod, mats=lambda i: 0 if i >= 4 else 1, smooth=60)
        s = o.modifiers.new('sol', 'SOLIDIFY'); s.thickness = .045; s.offset = -1; s.material_offset = 1
        give(o, mat_top, tin, under); bev(o, .012, 1); return o
    placed = []
    def put(o, loc, rot=(0, 0, 0)):
        o.location = loc; o.rotation_euler = tuple(math.radians(a) for a in rot); placed.append(o); return o
    rnd = random.Random(7)
    # nested stack of 3 (top-up), leaning slightly
    put(cap('c1', e1), (.1, 1.2, 0), (0, 0, 12)); put(cap('c2', e2), (.42, .9, .4), (3.5, -2.5, 70)); put(cap('c3', e3), (-.1, 1.0, .86), (-5, 4, 130))
    # loose caps
    put(cap('c4', e2), (2.9, .2, 0), (0, 0, 200)); put(cap('c5', e1), (1.4, -1.9, 0), (0, 0, 40))
    put(cap('c6', e3), (-1.6, -.9, .66), (180, 0, 15))          # upside-down: shows tarnished underside
    put(cap('c7', e1), (3.6, 2.2, 1.3), (82, 8, 215))           # on its rim, leaning on the stack side
    # clay chips
    def chip(name, base, accent, seed):
        def pat(b):
            x, y, z = b.xyz(b.obj); r = b.math('SQRT', b.math('ADD', b.math('MULTIPLY', x, x), b.math('MULTIPLY', y, y)))
            ang = b.math('ARCTAN2', y, x)
            notch = b.ramp(b.math('FRACT', b.math('ADD', b.math('MULTIPLY', ang, 6 / (2 * math.pi)), 10.0)), [(0, 0), (.0, 1), (.32, 1), (.33, 0)], 'LINEAR')
            edgeband = b.ramp(r, [(1.74, 0), (1.76, 1)])
            ring = b.ramp(b.math('ABSOLUTE', b.math('SUBTRACT', r, 1.2)), [(0, 1), (.07, 1), (.09, 0)])
            disc = b.ramp(r, [(.64, 1), (.66, 0)])
            m = b.math('MAXIMUM', b.math('MULTIPLY', notch, edgeband), b.math('MAXIMUM', ring, disc))
            return b.mix(m, base, accent)
        return worn(f'Chip_{seed}', pat, metal=rgb(228, 218, 190), mrough=.7, prough=.62, edge=.09, chip=.7, scale=1.6,
                    dust=.3, dirt=.6, seed=seed, metallic_wear=False, bump=.35)
    cp = [(0, 0), (1.78, 0), (1.92, .06), (1.92, .26), (1.80, .33), (1.30, .335), (1.26, .31), (.70, .31), (.66, .335), (0, .335)]
    def chipobj(name, mat):
        o = lathe(name, cp, coll, segs=96, smooth=50); give(o, mat); bev(o, .01, 1); return o
    put(chipobj('chip1', chip('c1', rgb(54, 88, 78), rgb(226, 208, 168), 11)), (-3.1, 1.5, 0), (0, 0, 20))
    put(chipobj('chip2', chip('c2', rgb(160, 120, 40), rgb(226, 208, 168), 12)), (-2.75, 1.25, .335), (3, -2, 75))
    return placed, 6.5

# ------------------------------------------------------------------ prop 2: radio
def make_radio(coll):
    W, D, H = 26.0, 11.0, 15.0
    olive = rgb(92, 98, 62); gun = rgb(78, 82, 88)
    case = worn('RadioCase', rgb(70, 78, 46), metal=rgb(70, 72, 76), prough=.38, mrough=.4, edge=.5, chip=.9, scale=.5, rust=rgb(110, 62, 32),
                dust=.14, dirt=.7, seed=21, bump=.12)
    steel = worn('Gunmetal', gun, metal=gun, prough=.35, mrough=.3, edge=.3, chip=.2, scale=.5, rust=rgb(88, 58, 40), dust=.2, dirt=.6, seed=22,
                 bare_edge_only=True, wear_bias=2.0, bump=.1)
    # polygon (x,z) rounded body with a gentle arch
    def body_poly():
        hw = W / 2; pts = []; rt, rb = 6.2, 1.2
        def arc(cx, cz, r, a0, a1, n=14):
            for k in range(n + 1):
                a = math.radians(a0 + (a1 - a0) * k / n); pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))
        arc(hw - rb, rb, rb, -90, 0, 5); arc(hw - rt, H - rt, rt, 0, 90, 16)
        arc(-hw + rt, H - rt, rt, 90, 180, 16); arc(-hw + rb, rb, rb, 180, 270, 5)
        return [(x, z + 1.0 * max(0, 1 - (x / hw) ** 2) * (z > H * .6)) for x, z in pts]
    bm = bmesh.new(); vs = [bm.verts.new((x, -D / 2, z)) for x, z in body_poly()]
    f = bm.faces.new(vs)
    if f.normal.y > 0: f.normal_flip()
    ext = bmesh.ops.extrude_face_region(bm, geom=[f]); ev = [v for v in ext['geom'] if isinstance(v, bmesh.types.BMVert)]
    for v in ev:
        v.co.y += D; k = .84; v.co.x *= k; v.co.z = H * .5 + (v.co.z - H * .5) * (k + .04)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('body'); bm.to_mesh(me); bm.free()
    body = new_obj('RadioBody', me, coll); body.location = (0, 0, .7); bev(body, .75, 4, 30)
    smooth_by_angle(body, 30); give(body, case)
    objs = [body]
    fy = -D / 2 + .7 * 0  # front face plane
    plate = box('Faceplate', (22.6, .4, 11.6), (0, fy - .12, .7 + 7.1), coll, bevel=.3); give(plate, worn('Faceplate', rgb(88, 92, 98), metal=rgb(88, 92, 98), prough=.34, mrough=.3, edge=.4, chip=.3, scale=.5, rust=rgb(90, 56, 36), dust=.18, dirt=.7, seed=25, bare_edge_only=True, wear_bias=2.0, bump=.5, brushed=True)); objs.append(plate)
    # ---- speaker grille (left)
    gx0, gx1, gz0, gz1 = -11.6, -.9, 2.6, 12.4
    frame = box('GrilleFrame', (gx1 - gx0 + .8, .55, gz1 - gz0 + .8), ((gx0 + gx1) / 2, fy - .22, .7 + (gz0 + gz1) / 2), coll, bevel=.14); give(frame, steel); objs.append(frame)
    def cloth_pat(b):
        x, y, z = b.xyz(b.obj)
        wv = b.math('ADD', b.math('MULTIPLY', b.math('SINE', b.math('MULTIPLY', x, 36)), .5), b.math('MULTIPLY', b.math('SINE', b.math('MULTIPLY', z, 36)), .5))
        return b.mix(b.ramp(wv, [(-1, 0), (1, 1)]), rgb(84, 70, 48), rgb(128, 108, 76))
    cloth = worn('SpeakerCloth', cloth_pat, prough=.95, edge=.2, chip=0, scale=.6, dust=.5, dirt=.7, seed=23, bump=.6, bare_edge_only=True, wear_bias=-2, metallic_wear=False)
    cl = box('Cloth', (gx1 - gx0 - .4, .1, gz1 - gz0 - .4), ((gx0 + gx1) / 2, fy - .55, .7 + (gz0 + gz1) / 2), coll); give(cl, cloth); objs.append(cl)
    n = 9
    for i in range(n):
        zc = gz0 + .9 + (gz1 - gz0 - 1.8) * i / (n - 1)
        s = box(f'Slat{i}', (gx1 - gx0 - .3, .5, .42), ((gx0 + gx1) / 2, fy - .85, .7 + zc), coll, bevel=.1); give(s, steel); objs.append(s)
    # ---- dial window (right)
    dx0, dx1, dz0, dz1 = 1.9, 11.7, 8.0, 12.4
    bez = box('DialBezel', (dx1 - dx0 + 1.0, .55, dz1 - dz0 + 1.0), ((dx0 + dx1) / 2, fy - .22, .7 + (dz0 + dz1) / 2), coll, bevel=.18); give(bez, steel); objs.append(bez)
    def dial_pat(b):
        x, y, z = b.xyz(b.obj)
        u = b.math('ADD', b.math('MULTIPLY', x, 1 / (dx1 - dx0)), .5)    # 0..1 across (object coords centred)
        major = b.ramp(b.math('FRACT', b.math('MULTIPLY', u, 10.0)), [(0, 1), (.04, 1), (.07, 0)])
        minor = b.ramp(b.math('FRACT', b.math('MULTIPLY', u, 40.0)), [(0, 1), (.08, 1), (.15, 0)])
        ztop = b.ramp(b.math('ADD', b.math('MULTIPLY', z, 1 / (dz1 - dz0)), .5), [(.0, 0), (.30, 0), (.31, 1), (1, 1)])
        zlow = b.ramp(b.math('ADD', b.math('MULTIPLY', z, 1 / (dz1 - dz0)), .5), [(.0, 0), (.52, 0), (.53, 1), (1, 1)])
        ticks = b.math('MAXIMUM', b.math('MULTIPLY', major, ztop), b.math('MULTIPLY', minor, zlow))
        needle = b.ramp(b.math('ABSOLUTE', b.math('SUBTRACT', u, .38)), [(0, 1), (.012, 1), (.016, 0)])
        glow = b.ramp(b.math('ABSOLUTE', b.math('SUBTRACT', u, .5)), [(0, 1), (.7, .55)])
        amber = b.mix(b.math('MULTIPLY', ticks, 1.0), (1.0, .42, .07), (.10, .03, .0))
        return b.mix(needle, b.mix(b.math('SUBTRACT', 1.0, glow), amber, (.9, .35, .04)), (.8, .06, .03))
    dial = box('DialFace', (dx1 - dx0, .08, dz1 - dz0), ((dx0 + dx1) / 2, fy - .62, .7 + (dz0 + dz1) / 2), coll); give(dial, emissive('AmberDial', None, 2.1, dial_pat)); objs.append(dial)
    gb = MB('YellowGlass'); gb.principled(Base_Color=rgb(255, 226, 150), Roughness=.06, Transmission_Weight=.92, IOR=1.45, Alpha=1.0)
    gl = box('DialGlass', (dx1 - dx0 - .1, .12, dz1 - dz0 - .1), ((dx0 + dx1) / 2, fy - .78, .7 + (dz0 + dz1) / 2), coll); give(gl, gb.mat); objs.append(gl)
    # ---- knobs
    ivory = worn('Bakelite', rgb(206, 186, 140), metal=rgb(120, 70, 36), prough=.28, mrough=.5, edge=.12, chip=.5, scale=2, dust=.25, dirt=.7, seed=24,
                 metallic_wear=False, bump=.15)
    chrome = plain('Chrome', rgb(190, 192, 195), .18, 1.0)
    kprof = [(0, 0), (1.8, 0), (2.05, .12), (2.05, 1.0), (1.85, 1.35), (1.25, 1.55), (.0, 1.6)]
    for i, kx in enumerate((4.3, 9.3)):
        k = lathe(f'Knob{i}', kprof, coll, segs=96, mod=lambda ii, t, r, z: (r * (1 + (.045 * math.cos(24 * t) if 1 <= ii <= 3 else 0)), z), smooth=45)
        k.rotation_euler = (math.radians(90), 0, 0); k.location = (kx, fy - .1, .7 + 4.6); give(k, ivory); bev(k, .04, 1); objs.append(k)
        cap_ = lathe(f'KCap{i}', [(0, 0), (.9, 0), (1.0, .1), (1.0, .25), (.0, .28)], coll, segs=48); cap_.rotation_euler = (math.radians(90), 0, 0)
        cap_.location = (kx, fy - 1.7, .7 + 4.6); give(cap_, chrome); objs.append(cap_)
        ptr = box(f'Ptr{i}', (.16, .18, 1.25), (kx + (.1 if i else -.45), fy - 1.2, .7 + 4.6 + 1.2), coll, rot=(0, math.radians(18 if i else -22), 0)); ptr.rotation_euler = (0, math.radians(14 if i else -20), 0)
        give(ptr, plain('Ptr', rgb(35, 28, 22), .5)); objs.append(ptr)
    # ---- feet, antenna
    rub = plain('Rubber', rgb(26, 24, 22), .85)
    for fx in (-9.8, 9.8):
        for fyy in (-3.2, 3.2):
            ft = lathe('Foot', [(0, 0), (1.0, 0), (1.05, .6), (0, .7)], coll, segs=24); ft.location = (fx, fyy, 0); give(ft, rub); objs.append(ft)
    base = Vector((8.0, 2.4, H * .5 + 6.4 + .3)); dirs = [Vector((.10, .12, 1)), Vector((.10, .12, 1)), Vector((.42, .05, 1)), Vector((.95, .1, .6))]
    rad = [.26, .21, .16, .11]; lens = [3.8, 4.0, 4.0, 3.4]; p = base.copy()
    ant = plain('AntChrome', rgb(196, 198, 202), .22, 1.0)
    mount = lathe('AntMount', [(0, 0), (.9, 0), (.8, .5), (.4, .9), (.3, 1.2), (0, 1.2)], coll, segs=32); mount.location = base - Vector((0, 0, .4)); give(mount, steel); objs.append(mount)
    for i in range(4):
        q = p + dirs[i].normalized() * lens[i]
        s = cyl_between(f'Ant{i}', p, q, rad[i], coll, 20, r1=rad[i]); give(s, ant); objs.append(s)
        p = q
    tip = sphere('AntTip', p, .38, coll); give(tip, ant); objs.append(tip)
    return objs, 14


# ------------------------------------------------------------------ prop 3: shotgun shells
def make_shells(coll):
    red = lambda b: b.mix(b.ramp(b.xyz(b.obj)[2], [(1.8, 0), (6.3, 1)]), rgb(118, 16, 14), rgb(158, 52, 40))
    hull = worn('Hull', red, metal=rgb(190, 120, 100), prough=.34, mrough=.5, edge=.12, chip=.22, scale=1.8, dust=.16, dirt=.65, seed=31,
                metallic_wear=False, bump=.5, bare_edge_only=False, wear_bias=-.05, dustcol=(.5, .4, .3))
    brass_pat = lambda b: b.mix(b.ramp(b.noise(b.mapped(2.2), 6, 8, .6), [(.35, 0), (.65, 1)]), rgb(205, 150, 58), rgb(112, 84, 40))
    brass = worn('Brass', brass_pat, metal=rgb(225, 170, 70), prough=.3, mrough=.22, edge=.1, chip=.15, scale=2.2, dust=.18, dirt=.8, seed=32, bare_edge_only=True, wear_bias=2.0, bump=.25)
    brass_dark = worn('BrassTarnish', rgb(76, 56, 30), metal=rgb(120, 85, 40), prough=.42, mrough=.35, edge=.1, chip=0, scale=2.2, dust=.25, dirt=.8, seed=33, bare_edge_only=True, wear_bias=2.0)
    primer = plain('Primer', rgb(176, 168, 150), .3, 1.0)
    crimp = worn('Crimp', rgb(64, 20, 16), metal=rgb(60, 50, 44), prough=.55, mrough=.5, edge=.05, chip=0, scale=2.4, dust=.4, dirt=.9, seed=34, metallic_wear=False, bare_edge_only=True, wear_bias=-2, bump=.4)
    prof = [(0, .06), (.27, .06), (.30, .16), (.52, .16), (.52, 0.0), (1.03, 0.0), (1.08, .05), (1.08, .17), (1.0, .22), (.975, .32),
            (.975, 1.75), (.965, 1.95), (.955, 2.05), (.95, 2.1), (.95, 6.15), (.94, 6.28), (.90, 6.42), (.82, 6.62), (.62, 6.78), (.34, 6.62), (.0, 6.5)]
    N = 144
    def mod(i, t, r, z):
        if 12 <= i <= 17: r = r * (1 + .016 * math.cos(40 * t))        # moulded hull ribs
        if i >= 15:
            f = abs(math.sin(3 * t)); r = r * (1 - .1 * (1 - f) * (i - 14) / 6); z = z - .10 * (1 - f) ** 2 * (i - 14) / 6
        return r, z
    def mats(i):
        if i <= 2: return 3                       # primer
        if i <= 10: return 1 if i != 9 else 1     # brass base
        if i <= 14: return 0                      # hull (rings 11..14 up to the crimp start)
        return 2                                  # crimp
    def shell(name):
        o = lathe(name, prof, coll, segs=N, mod=mod, mats=mats, smooth=35); give(o, hull, brass, crimp, primer); bev(o, .01, 1); return o
    # fix: hull covers bands 11..14 (z 2.05..6.28)
    objs = []
    s1 = shell('shellA'); s1.location = (-2.0, .9, 0); s1.rotation_euler = (math.radians(1.2), math.radians(-1.0), math.radians(40))
    s2 = shell('shellB'); s2.location = (.25, 1.55, 0); s2.rotation_euler = (math.radians(-.6), math.radians(1.4), math.radians(200))
    s3 = shell('shellC'); s3.rotation_euler = (0, math.radians(90 - .8), math.radians(-28)); s3.location = (.8, -1.9, 1.07)   # lying; base end toward camera-left
    s3.rotation_euler = Euler((math.radians(86), 0, 0), 'XYZ')
    s3.rotation_euler = (0, 0, 0)
    s3.matrix_world = Matrix.Translation((1.4, -2.3, 1.06)) @ Matrix.Rotation(math.radians(-148), 4, 'Z') @ Matrix.Rotation(math.radians(90), 4, 'Y')
    return [s1, s2, s3], 8

# ------------------------------------------------------------------ prop 4: mini nuke
def make_nuke(coll):
    OL = rgb(58, 74, 28)
    paint = worn('NukePaint', OL, metal=rgb(78, 80, 84), prough=.7, mrough=.42, edge=.35, chip=1.1, scale=.45, rust=rgb(104, 46, 18),
                 dust=.05, dirt=.75, seed=41, bump=.25, wear_bias=.02, streak=.85)
    def hazard(b):
        x, y, z = b.xyz(b.obj)
        d = b.math('FRACT', b.math('ADD', b.math('MULTIPLY', b.math('ADD', b.math('ARCTAN2', y, x), b.math('MULTIPLY', z, .9)), 2.2), 10.0))
        st = b.ramp(d, [(0, 0), (.499, 0), (.5, 1), (1, 1)], 'LINEAR')
        return b.mix(st, rgb(238, 190, 28), rgb(30, 28, 22))
    yellow = worn('Hazard', hazard, metal=rgb(78, 80, 84), prough=.6, mrough=.34, edge=.3, chip=1.1, scale=.45, rust=rgb(128, 64, 30), dust=.3, dirt=.7, seed=42, bump=.2)
    ybold = worn('YellowBand', rgb(232, 182, 24), metal=rgb(78, 80, 84), prough=.55, mrough=.34, edge=.3, chip=1.2, scale=.45, rust=rgb(128, 64, 30), dust=.3, dirt=.7, seed=43, bump=.2)
    steel = worn('RustSteel', rgb(70, 66, 58), metal=rgb(84, 84, 88), prough=.55, mrough=.45, edge=.3, chip=.2, scale=.5, rust=rgb(120, 54, 22),
                 dust=.12, dirt=.8, seed=44, bare_edge_only=True, wear_bias=2.0, bump=.35, streak=.9)
    # streaky rust that runs down from the seams
    steel_streak = steel
    ctrl = [(0, .4), (1.3, .4), (1.45, 1.0), (1.45, 3.4), (1.85, 4.6), (2.65, 5.9), (3.25, 7.1), (3.6, 8.3), (3.65, 9.3), (3.4, 10.4), (2.85, 11.5), (2.05, 12.5), (1.2, 13.2), (.5, 13.55), (0, 13.65)]
    prof = [(r, z) for r, z in catmull(ctrl, 7)]
    prof[0] = (0, .4)
    body = lathe('Body', prof, coll, segs=128, smooth=60,
                 mats=lambda i: 3 if prof[i][1] < 3.6 else (2 if 10.75 <= prof[i][1] <= 11.55 else (1 if (10.5 <= prof[i][1] < 10.75 or 11.55 < prof[i][1] <= 11.8) else 0)))
    give(body, paint, ybold, yellow, steel); bev(body, .012, 1)
    objs = [body]
    rv = []; rvm = steel
    def radius_at(z):
        for (r0, z0), (r1, z1) in zip(prof, prof[1:]):
            if z0 <= z <= z1 and z1 > z0: return r0 + (r1 - r0) * (z - z0) / (z1 - z0)
        return 1
    # belt flanges with rivets
    for zb in (8.9, 5.4):
        r = radius_at(zb)
        t = bpy.data.meshes.new('belt'); bm = bmesh.new(); bmesh.ops.create_circle(bm, segments=1, radius=1)
        bm.free()
        belt = lathe(f'Belt{zb}', [(r - .02, zb - .22), (r + .1, zb - .16), (r + .12, zb - .06), (r + .12, zb + .06), (r + .08, zb + .16), (r - .02, zb + .22)], coll, segs=128, smooth=50)
        give(belt, steel); objs.append(belt)
        n = 40
        for k in range(n):
            a = 2 * math.pi * (k + (.5 if zb == 5.2 else 0)) / n
            rv.append(sphere('rv', ((r + .13) * math.cos(a), (r + .13) * math.sin(a), zb), .08, coll, (1, 1, 1), 8))
    # four fins, riveted
    fins = []
    for k in range(4):
        a = math.radians(45 + 90 * k)
        pts = [(1.45, 0.0), (4.7, 0.0), (4.7, 2.3), (4.15, 3.2), (1.7, 5.0)]
        bm = bmesh.new(); vs = [bm.verts.new((px, -.16, pz)) for px, pz in pts]; f = bm.faces.new(vs)
        if f.normal.y > 0: f.normal_flip()
        e = bmesh.ops.extrude_face_region(bm, geom=[f])
        for v in [v for v in e['geom'] if isinstance(v, bmesh.types.BMVert)]: v.co.y += .32
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new('fin'); bm.to_mesh(me); bm.free()
        fo = new_obj(f'Fin{k}', me, coll); fo.rotation_euler = (0, 0, a); fo.location = (0, 0, 0); bev(fo, .06, 2, 40); smooth_by_angle(fo, 40)
        give(fo, steel); objs.append(fo)
        # rivets along the root flange and rim
        for q in range(7):
            u = (q + .5) / 7; px = 1.9 + u * 2.6; pz = 0.35
            for sgn in (-1, 1):
                rv.append(sphere('rv', (px * math.cos(a) - sgn * .17 * -math.sin(a), px * math.sin(a) - sgn * .17 * math.cos(a), 0.42 + (1 - abs(u - .5) * 0) * 0), .075, coll, (1, 1, 1), 8))
        for q in range(5):
            pz = .8 + q * .65; px = 4.4 - q * .08
            for sgn in (-1, 1):
                rv.append(sphere('rv', (px * math.cos(a) + sgn * .17 * math.sin(a), px * math.sin(a) - sgn * .17 * math.cos(a), pz), .075, coll, (1, 1, 1), 8))
    # fuse cap at the tip
    cap_ = lathe('Fuse', [(0, 0), (.62, 0), (.62, .16), (.46, .22), (.46, .55), (.38, .78), (.0, .9)], coll, segs=48, smooth=40)
    cap_.location = (0, 0, 13.55); give(cap_, plain('FuseRed', rgb(150, 36, 28), .35, .6)); objs.append(cap_)
    nut = lathe('FuseNut', [(.0, 0), (.95, 0), (.95, .3), (.0, .3)], coll, segs=6, smooth=10); nut.location = (0, 0, 13.4); give(nut, steel); objs.append(nut)
    rvj = join(rv, 'Rivets'); give(rvj, steel); objs.append(rvj)
    return objs, 14

# ------------------------------------------------------------------ prop 5: deck stack
def rounded_rect(w, h, r, n=8):
    pts = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180), (w / 2 - r, -h / 2 + r, 270)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n); pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts

def make_deck(coll):
    CW, CH, T, R, N = 6.35, 8.89, .056, .42, 28
    paper = [worn(f'CardEdge{i}', rgb(*c), metal=rgb(*c), prough=.8, edge=.05, chip=.2, scale=3, dust=.35, dirt=.9, seed=60 + i, metallic_wear=False,
                  bump=.5, bare_edge_only=True, wear_bias=-1.0) for i, c in enumerate(((226, 212, 180), (214, 198, 164), (232, 220, 190)))]
    def back(b):
        x, y, z = b.xyz(b.obj)
        r = b.math('SQRT', b.math('ADD', b.math('MULTIPLY', x, x), b.math('MULTIPLY', y, y)))
        ang = b.math('ARCTAN2', y, x)
        ray = b.ramp(b.math('FRACT', b.math('ADD', b.math('MULTIPLY', ang, 18 / (2 * math.pi)), 20.0)), [(0, 0), (.499, 0), (.5, 1), (1, 1)])
        col = b.mix(ray, rgb(98, 42, 30), rgb(64, 27, 21))
        bx = b.math('DIVIDE', b.math('ABSOLUTE', x), CW / 2); by = b.math('DIVIDE', b.math('ABSOLUTE', y), CH / 2)
        bd = b.math('MAXIMUM', bx, by)
        col = b.mix(b.ramp(bd, [(.855, 0), (.865, 1), (.89, 1), (.90, 0)]), col, rgb(240, 160, 70))     # amber keyline
        col = b.mix(b.ramp(bd, [(.915, 0), (.925, 1)]), col, rgb(228, 214, 182))                     # cream margin
        dia = b.math('ADD', b.math('DIVIDE', b.math('ABSOLUTE', x), 2.0), b.math('DIVIDE', b.math('ABSOLUTE', y), 2.9))
        col = b.mix(b.ramp(dia, [(.96, 1), (1.0, 0)]), col, rgb(236, 150, 60))                       # diamond medallion
        col = b.mix(b.ramp(dia, [(.55, 1), (.58, 0)]), col, rgb(52, 22, 17))
        col = b.mix(b.ramp(r, [(.34, 1), (.38, 0)]), col, rgb(244, 176, 84))                         # hub
        return col
    backm = worn('DeckBack', back, metal=rgb(226, 212, 180), prough=.62, edge=.06, chip=.3, scale=1.5, dust=.15, dirt=.6, seed=70, metallic_wear=False,
                 bump=.35, wear_bias=-.05)
    rnd = random.Random(26)
    objs = []
    for i in range(N):
        bm = bmesh.new(); vs = [bm.verts.new((x, y, 0)) for x, y in rounded_rect(CW, CH, R)]
        f = bm.faces.new(vs)
        if f.normal.z < 0: f.normal_flip()
        e = bmesh.ops.extrude_face_region(bm, geom=[f])
        for v in [v for v in e['geom'] if isinstance(v, bmesh.types.BMVert)]: v.co.z += T
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        pm = 1 + rnd.randrange(3)
        for fc in bm.faces: fc.material_index = 0 if (i == N - 1 and fc.normal.z > .9) else pm
        me = bpy.data.meshes.new(f'card{i}'); bm.to_mesh(me); bm.free()
        o = new_obj(f'card{i}', me, coll); bev(o, .012, 1, 40); smooth_by_angle(o, 30)
        give(o, backm, *paper)
        o.location = (rnd.uniform(-.09, .09), rnd.uniform(-.09, .09), i * T * 1.03)
        o.rotation_euler = (0, 0, math.radians(rnd.uniform(-1.5, 1.5)))
        objs.append(o)
    return objs, 9

# ------------------------------------------------------------------ prop 6: platinum chip (Lucky 38 / Strip bosses)
def make_platinum(coll):
    def pat(b):
        x, y, z = b.xyz(b.obj); r = b.math('SQRT', b.math('ADD', b.math('MULTIPLY', x, x), b.math('MULTIPLY', y, y)))
        ang = b.math('ARCTAN2', y, x)
        # rim notches: 12 geometric slots
        notch = b.ramp(b.math('FRACT', b.math('ADD', b.math('MULTIPLY', ang, 12 / (2 * math.pi)), 10.0)), [(0, 0), (.0, 1), (.3, 1), (.31, 0)])
        band = b.ramp(r, [(2.38, 0), (2.40, 1)])
        # engraved circuitry: orthogonal traces on a 0.3 grid, kept to an annulus, with solder nodes
        def trace(c, off, w):
            f = b.math('ABSOLUTE', b.math('SUBTRACT', b.math('FRACT', b.math('ADD', b.math('MULTIPLY', c, 1 / .3), off)), .5))
            return b.ramp(f, [(.5 - w, 0), (.5 - w * .6, 1)])
        gate = b.math('MULTIPLY', b.ramp(r, [(.82, 0), (.86, 1)]), b.ramp(r, [(1.92, 1), (1.96, 0)]))
        fx = b.math('ABSOLUTE', b.math('SUBTRACT', b.math('FRACT', b.math('MULTIPLY', b.math('ADD', x, .15), 1 / .6)), .5))
        fy = b.math('ABSOLUTE', b.math('SUBTRACT', b.math('FRACT', b.math('MULTIPLY', b.math('ADD', y, .15), 1 / .6)), .5))
        # traces appear only where a cheap hash-like stripe mask is on, so it reads as routed paths, not a plain grid
        sel_h = b.ramp(b.math('FRACT', b.math('MULTIPLY', b.math('ADD', b.math('MULTIPLY', x, 1.7), b.math('MULTIPLY', y, .6)), 1.3)), [(0, 1), (.7, 1), (.71, 0)])
        sel_v = b.ramp(b.math('FRACT', b.math('MULTIPLY', b.math('SUBTRACT', b.math('MULTIPLY', y, 1.9), b.math('MULTIPLY', x, .5)), 1.1)), [(0, 1), (.7, 1), (.71, 0)])
        lines = b.math('MAXIMUM', b.math('MULTIPLY', b.ramp(fy, [(.38, 0), (.43, 1)]), sel_h), b.math('MULTIPLY', b.ramp(fx, [(.38, 0), (.43, 1)]), sel_v))
        nodes = b.ramp(b.math('ADD', fx, fy), [(.0, 1), (.16, 1), (.2, 0)])
        circ = b.math('MULTIPLY', b.math('MAXIMUM', lines, b.math('MULTIPLY', nodes, .9)), gate)
        ring = b.ramp(b.math('ABSOLUTE', b.math('SUBTRACT', r, 2.12)), [(.0, 1), (.03, 1), (.05, 0)])
        hub = b.ramp(b.math('ABSOLUTE', b.math('SUBTRACT', r, .62)), [(.0, 1), (.04, 1), (.06, 0)])
        eng = b.math('MAXIMUM', b.math('MAXIMUM', circ, ring), hub)
        base = b.mix(eng, rgb(104, 106, 112), rgb(34, 36, 42))
        return b.mix(b.math('MULTIPLY', notch, band), base, rgb(30, 31, 36))
    plat = worn('Platinum', pat, metal=rgb(150, 154, 162), mrough=.3, prough=.4, edge=.09, chip=.4, scale=1.4, dust=.25, dirt=1.0, seed=21,
                rust=None, metallic_wear=True, bump=.28, wear_bias=-.06)
    plat2 = worn('PlatinumDark', rgb(70, 72, 78), metal=rgb(110, 112, 118), mrough=.4, prough=.45, edge=.1, chip=.4, scale=1.6, dust=.3, dirt=.9, seed=22, bump=.2)
    cp = [(0, 0), (2.34, 0), (2.50, .08), (2.50, .52), (2.34, .60), (1.70, .605), (1.62, .57), (.95, .57), (.90, .605), (0, .605)]
    def chipobj(name, m):
        o = lathe(name, cp, coll, segs=96, smooth=50); give(o, m); bev(o, .012, 1); return o
    placed = []
    base = chipobj('pc0', plat2); base.location = (.25, .15, 0); base.rotation_euler = (0, 0, math.radians(30)); placed.append(base)
    top = chipobj('pc1', plat); top.location = (-.15, -.1, .62); top.rotation_euler = (math.radians(2.5), math.radians(-2), math.radians(-18)); placed.append(top)
    return placed, 5.2

# ------------------------------------------------------------------ prop 7: Sunset Sarsaparilla star cap (Wasteland / Prospector bosses)
def make_star_cap(coll):
    """Sunset Sarsaparilla star cap: smooth, straight-walled skirt (no crimp) lying open-side up, the faded blue star printed on the INSIDE."""
    def inner(b):
        x, y, z = b.xyz(b.obj); r = b.math('SQRT', b.math('ADD', b.math('MULTIPLY', x, x), b.math('MULTIPLY', y, y)))
        ang = b.math('ARCTAN2', y, x)
        # flat-sided five-point star: each edge is a straight line (polygon formula), not a rounded petal
        t5 = b.math('FRACT', b.math('ADD', b.math('MULTIPLY', b.math('SUBTRACT', ang, math.pi / 2), 5 / (2 * math.pi)), 10.5))
        a = b.math('MULTIPLY', b.math('SUBTRACT', t5, .5), 2 * math.pi / 5)                      # -36..+36 deg about the sector centre
        R, rr = .66, .27
        # exact straight edge: distance of the point from the edge line, in the sector frame
        px = b.math('MULTIPLY', r, b.math('COSINE', a)); py = b.math('MULTIPLY', r, b.math('SINE', b.math('ABSOLUTE', a)))
        ox, oy = R, 0.0; ix, iy = rr * math.cos(math.radians(36)), rr * math.sin(math.radians(36))
        ex, ey = ix - ox, iy - oy; ln = math.hypot(ex, ey); nx, ny = ey / ln, -ex / ln              # outward normal of the tip->vertex edge
        d = b.math('SUBTRACT', b.math('ADD', b.math('MULTIPLY', b.math('SUBTRACT', px, ox), nx), b.math('MULTIPLY', b.math('SUBTRACT', py, oy), ny)), 0.0)
        star = b.ramp(d, [(-.01, 1), (.0, 0)])
        liner = b.mix(b.ramp(r, [(.82, 0), (.86, 1)]), rgb(168, 146, 104), rgb(122, 100, 66))
        return b.mix(b.math('MULTIPLY', star, b.ramp(r, [(.80, 1), (.84, 0)])), liner, rgb(62, 94, 150))
    star_in = worn('StarInner', inner, metal=rgb(120, 120, 116), mrough=.36, prough=.42, edge=.07, chip=.5, scale=2.0, dust=.1, dirt=.7, seed=31, wear_bias=-.02)
    def outer(b):
        x, y, z = b.xyz(b.obj); r = b.math('SQRT', b.math('ADD', b.math('MULTIPLY', x, x), b.math('MULTIPLY', y, y)))
        ring = b.ramp(b.math('ABSOLUTE', b.math('SUBTRACT', r, 0.84)), [(.0, 1), (.04, 1), (.06, 0)])
        return b.mix(ring, rgb(150, 78, 34), rgb(186, 168, 126))                       # sunset-orange dome, cream ring
    top = worn('SarsOuter', outer, metal=rgb(120, 120, 116), mrough=.5, prough=.62, edge=.07, chip=.5, scale=2.0, dust=.08, dirt=.5, seed=32, wear_bias=-.02)
    tin = worn('Tin', rgb(150, 150, 146), metal=rgb(170, 170, 166), prough=.36, mrough=.36, edge=.2, chip=0, scale=2, dust=.12, dirt=.5, seed=4,
               rust=rgb(120, 66, 34), bare_edge_only=True, wear_bias=2.0)
    tin_in = worn('TinInner', rgb(112, 104, 92), metal=rgb(150, 150, 146), prough=.45, mrough=.4, edge=.2, chip=.2, scale=2, dust=.2, dirt=.8, seed=6,
                  rust=rgb(110, 60, 30), bare_edge_only=False, wear_bias=.3)
    # the original fluted crimp profile from the caps prop
    prof = [(1.38, 0.0), (1.33, .14), (1.25, .36), (1.19, .54), (1.12, .61), (.98, .66), (.55, .665), (.0, .64)]
    def mod(i, t, r, z):
        amp = [1.0, .95, .75, .35, 0, 0, 0, 0][i] * .12
        return r + amp * (abs(math.sin(10.5 * t)) ** .8 - .45), z
    def cap():
        # slots: 0 painted dome, 1 outer skirt tin, 2 inner floor (star), 3 inner skirt tin
        o = lathe('cap', prof, coll, segs=21 * 8, mod=mod, mats=lambda i: 0 if i >= 4 else 1, smooth=60)
        sd = o.modifiers.new('sol', 'SOLIDIFY'); sd.thickness = .045; sd.offset = -1; sd.material_offset = 2
        give(o, top, tin, star_in, tin_in); bev(o, .012, 1); return o
    placed = []
    hi = cap(); hi.name = 'sc_open'; hi.rotation_euler = (math.radians(180 + 5), math.radians(-3), math.radians(-14)); hi.location = (0, 0, .70); placed.append(hi)  # dome down, mouth up
    lo = cap(); lo.name = 'sc_closed'; lo.location = (3.0, 1.4, 0); lo.rotation_euler = (0, 0, math.radians(40)); placed.append(lo)                          # a spare, dome up
    return placed, 4.8

# ------------------------------------------------------------------ seamless table surfaces
TILE = 10.0   # world size of one tile; UVs come from object coords so the plane can overhang the camera frame

def tnoise(b, su, sv, detail=4, rough=.5, w=0.0):
    """Tileable noise over the plane's 0..1 UV: four blended samples, so the left/right and top/bottom edges match."""
    u, v, _ = b.xyz(b.gen)
    def N(du, dv):
        return b.noise(b.comb(b.math('MULTIPLY', b.math('ADD', u, du), su), b.math('MULTIPLY', b.math('ADD', v, dv), sv), w), 1.0, detail, rough)
    def sm(t): return b.math('MULTIPLY', b.math('MULTIPLY', t, t), b.math('SUBTRACT', 3.0, b.math('MULTIPLY', t, 2.0)))
    fu, fv = sm(u), sm(v)
    return b.fmix(fv, b.fmix(fu, N(0, 0), N(-1, 0)), b.fmix(fu, N(0, -1), N(-1, -1)))

def hash1(b, x):
    n = b.node('ShaderNodeTexWhiteNoise', noise_dimensions='1D'); b.put(n.inputs['W'], x); return n.outputs['Value']

def saloon_material():
    b = MB('SaloonPlanks'); b.gen = b.mapped(1 / TILE, loc=(.5, .5, 0)); u, v, _ = b.xyz(b.gen); ROWS = 8
    rv = b.math('MULTIPLY', v, ROWS); row = b.math('FLOOR', rv); fv = b.math('FRACT', rv)
    j = hash1(b, b.math('ADD', row, 3.0))
    uu = b.math('MULTIPLY', b.math('SUBTRACT', u, j), 2.0)                      # two boards per row; their end joints sit at u=j and u=j+.5
    seg = b.math('FLOOR', b.math('FRACT', b.math('SUBTRACT', u, j)) , None) if False else b.math('FLOOR', b.math('MULTIPLY', b.math('FRACT', b.math('SUBTRACT', u, j)), 2.0))
    key = b.math('ADD', b.math('MULTIPLY', row, 2.0), seg); kh = hash1(b, b.math('ADD', key, 11.0))
    mfr = b.math('FRACT', uu); dj = b.math('MINIMUM', mfr, b.math('SUBTRACT', 1.0, mfr))             # distance to an end joint (board units)
    ds = b.math('MINIMUM', fv, b.math('SUBTRACT', 1.0, fv))                                          # distance to a long seam (plank units)
    groove = b.math('MAXIMUM', b.ramp(ds, [(.0, 1), (.03, .9), (.07, 0)]), b.ramp(dj, [(.0, 1), (.004, .9), (.012, 0)]))
    wv = b.math('MULTIPLY', kh, 40.0)
    g1 = tnoise(b, 2.0, 46.0, 6, .58, wv); g2 = tnoise(b, 7.0, 150.0, 4, .5, b.math('ADD', wv, 5.0))
    g = b.math('ADD', b.math('MULTIPLY', g1, .65), b.math('MULTIPLY', g2, .35))
    blot = tnoise(b, 3.0, 3.0, 3, .5, 91.0)
    wood = b.ramp(g, [(.30, rgb(40, 22, 11)), (.47, rgb(86, 50, 26)), (.60, rgb(122, 76, 40)), (.78, rgb(150, 100, 56))])
    tint = b.math('ADD', .72, b.math('MULTIPLY', kh, .55))
    vm = b.node('ShaderNodeVectorMath', operation='SCALE'); b.links.new(wood, vm.inputs[0]); b.put(vm.inputs[3], b.math('ADD', tint, b.math('MULTIPLY', b.math('SUBTRACT', blot, .5), .5)))
    col = vm.outputs[0]
    # dust settled in the seams, then scratches in the varnish
    fine = tnoise(b, 90.0, 90.0, 2, .5)
    dust = b.math('MULTIPLY', b.ramp(ds, [(.015, 0), (.05, 1), (.13, 0)]), b.ramp(fine, [(.3, .25), (.7, 1)]))
    dust = b.math('MAXIMUM', dust, b.math('MULTIPLY', b.ramp(dj, [(.002, 0), (.006, 1), (.02, 0)]), .7))
    col = b.mix(b.math('MULTIPLY', dust, .75), col, rgb(150, 124, 88))
    col = b.mix(b.math('MULTIPLY', groove, .8), col, rgb(10, 5, 3))
    sc1 = b.ramp(tnoise(b, 1.2, 80.0, 1, .5, 7.0), [(.665, 0), (.675, 1)]); sc2 = b.ramp(tnoise(b, 90.0, 1.6, 1, .5, 19.0), [(.675, 0), (.685, 1)])
    scr = b.math('MAXIMUM', sc1, sc2)
    col = b.mix(b.math('MULTIPLY', scr, .16), col, rgb(196, 150, 100))
    # water rings: wrap-aware distance to a few centres
    ring = 0.0
    for (cu, cv, R, w) in ((.28, .30, .085, .006), (.31, .33, .07, .005), (.74, .70, .09, .007), (.12, .82, .075, .005)):
        dx = b.math('WRAP', b.math('SUBTRACT', u, cu), -.5, .5); dy = b.math('WRAP', b.math('SUBTRACT', v, cv), -.5, .5)
        d = b.math('SQRT', b.math('ADD', b.math('MULTIPLY', dx, dx), b.math('MULTIPLY', dy, dy)))
        broken = b.ramp(tnoise(b, 30.0, 30.0, 2, .5, 23.0), [(.25, .2), (.6, 1)])
        rr = b.math('MULTIPLY', b.ramp(b.math('ABSOLUTE', b.math('SUBTRACT', d, R)), [(0, 1), (w, .8), (w * 2.4, 0)]), broken)
        ring = b.math('MAXIMUM', ring, rr)
    col = b.mix(b.math('MULTIPLY', ring, .55), col, rgb(26, 14, 7))
    rough = b.math('ADD', .30, b.math('ADD', b.math('MULTIPLY', scr, .4), b.math('MULTIPLY', dust, .5)))
    rough = b.math('ADD', rough, b.math('MULTIPLY', ring, .25), clamp=True)
    h = b.math('SUBTRACT', b.math('ADD', b.math('MULTIPLY', g, .55), b.math('MULTIPLY', fine, .08)), b.math('MULTIPLY', groove, 1.4))
    p = b.principled(Base_Color=col, Roughness=rough)
    p.inputs['Coat Weight'].default_value = .6; p.inputs['Coat Roughness'].default_value = .18
    b.links.new(b.bump(h, 1.1, .05), p.inputs['Normal'])
    return b.mat

def baize_material():
    b = MB('CasinoBaize'); b.gen = b.mapped(1 / TILE, loc=(.5, .5, 0)); u, v, _ = b.xyz(b.gen)
    big = tnoise(b, 3.0, 3.0, 5, .55, 3.0); mid = tnoise(b, 14.0, 14.0, 4, .5, 8.0); fine = tnoise(b, 160.0, 160.0, 2, .5, 1.0)
    col = b.mix(b.ramp(big, [(.35, 0), (.65, 1)]), rgb(8, 70, 44), rgb(18, 104, 64))
    two = 2 * math.pi
    wx = b.math('SINE', b.math('MULTIPLY', u, two * 240)); wy = b.math('SINE', b.math('MULTIPLY', v, two * 240))
    weave = b.math('ADD', b.math('MULTIPLY', wx, wy), b.math('MULTIPLY', b.math('ADD', wx, wy), .35))
    col = b.mix(b.math('MULTIPLY', b.ramp(weave, [(-1, 0), (1, 1)]), .35), col, rgb(4, 40, 24))
    # crimson diamond lattice, faded
    m1 = b.math('ABSOLUTE', b.math('SUBTRACT', b.math('FRACT', b.math('MULTIPLY', b.math('ADD', u, v), 6.0)), .5))
    m2 = b.math('ABSOLUTE', b.math('SUBTRACT', b.math('FRACT', b.math('MULTIPLY', b.math('SUBTRACT', u, v), 6.0)), .5))
    lat = b.math('MAXIMUM', b.ramp(m1, [(.474, 0), (.494, 1)]), b.ramp(m2, [(.474, 0), (.494, 1)]))
    lat = b.math('MULTIPLY', lat, b.ramp(mid, [(.30, .35), (.65, .95)]))
    col = b.mix(b.math('MULTIPLY', lat, .8), col, rgb(150, 20, 34))
    # chalk smudges and rubbed-bare patches
    chalk = b.ramp(tnoise(b, 7.0, 7.0, 4, .6, 17.0), [(.66, 0), (.80, 1)])
    col = b.mix(b.math('MULTIPLY', chalk, .30), col, rgb(206, 204, 188))
    worn_ = b.ramp(tnoise(b, 4.0, 4.0, 4, .5, 29.0), [(.60, 0), (.76, 1)])
    col = b.mix(b.math('MULTIPLY', worn_, .38), col, rgb(52, 120, 82))
    col = b.mix(b.math('MULTIPLY', b.ramp(fine, [(.4, 0), (.8, 1)]), .18), col, rgb(30, 130, 82))
    p = b.principled(Base_Color=col, Roughness=.93)
    p.inputs['Sheen Weight'].default_value = .9; p.inputs['Sheen Roughness'].default_value = .45
    p.inputs['Sheen Tint'].default_value = (*rgb(120, 200, 150), 1)
    b.links.new(b.bump(b.math('ADD', b.math('MULTIPLY', weave, .5), b.math('MULTIPLY', fine, .9)), .55, .02), p.inputs['Normal'])
    return b.mat

def make_seamless(path):
    """Belt and braces: report how well the opposite edges match (a seam shows up as an edge step bigger than a normal pixel step)."""
    try:
        from PIL import Image
        import numpy as np
        a = np.asarray(Image.open(path).convert('RGB')).astype('float')
        e_x = abs(a[:, 0] - a[:, -1]).mean(); n_x = abs(a[:, 1:] - a[:, :-1]).mean()
        e_y = abs(a[0] - a[-1]).mean(); n_y = abs(a[1:] - a[:-1]).mean()
        print(f'seam check {os.path.basename(path)}: wrap step x={e_x:.2f} (normal {n_x:.2f}), y={e_y:.2f} (normal {n_y:.2f})')
    except Exception as ex:
        print('seam check skipped:', ex)

def render_table(key, samples, preview, outdir):
    fname, mat = {'saloon': ('table_saloon', saloon_material), 'strip': ('table_strip', baize_material)}[key]
    R = 512 if preview else 1024
    sc = reset((R, R)); sc.cycles.samples = samples
    sc.render.film_transparent = False; sc.render.image_settings.color_mode = 'RGB'; sc.render.image_settings.color_depth = '8'
    coll = bpy.data.collections.new(key); sc.collection.children.link(coll)
    SZ = TILE; bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=160, y_segments=160, size=SZ * .6)
    me = bpy.data.meshes.new('table'); bm.to_mesh(me); bm.free()
    o = new_obj('Table', me, coll); o.scale = (1, 1, 1); w = o.dimensions.x; o.scale = (SZ * 1.2 / w, SZ * 1.2 / w, 1)
    o.data.materials.append(mat())
    # warm amber key (overhead lamp), dusty-blue rim, as in the prop rig; suns keep the light even so the tile stays seamless
    def sun(name, direction, col, strength):
        d = bpy.data.lights.new(name, 'SUN'); d.energy = strength; d.color = col; d.angle = math.radians(6)
        L = new_obj(name, d, coll); L.rotation_euler = (-Vector(direction)).to_track_quat('-Z', 'Y').to_euler(); return L
    sun('Key_Amber', (-.55, -.6, .9), hexc('#ffb642'), 3.4 if key == 'saloon' else 1.7)
    if key == 'strip': sun('Fill', (.2, -.5, 1.0), rgb(255, 244, 228), 2.4)
    sun('Rim_Blue', (.8, .5, .35), hexc('#8ab4f8'), .55)
    cd = bpy.data.cameras.new('Cam'); cd.type = 'ORTHO'; cd.ortho_scale = SZ; cam = new_obj('Cam', cd, sc.collection)
    cam.location = (0, 0, 20); cam.rotation_euler = (0, 0, 0); sc.camera = cam
    os.makedirs(outdir, exist_ok=True); sc.render.filepath = os.path.join(outdir, fname + '.png')
    bpy.ops.render.render(write_still=True); print('wrote', sc.render.filepath); make_seamless(sc.render.filepath)

# ------------------------------------------------------------------ driver
PROPS = {
    'caps':   ('caps_stack',      make_caps,  (512, 512),  dict(yaw=0)),
    'radio':  ('tabletop_radio',  make_radio, (1024, 512), dict(yaw=-14)),
    'shells': ('shotgun_shells',  make_shells, (512, 512), dict(yaw=0)),
    'nuke':   ('mini_nuke',       make_nuke,  (512, 512),  dict(yaw=10)),
    'deck':   ('deck_stack',      make_deck,  (512, 512),  dict(yaw=-8)),
    'platinum': ('platinum_chip', make_platinum, (512, 512), dict(yaw=-6)),
    'starcap':  ('star_cap',      make_star_cap, (512, 512), dict(yaw=0)),
}

def render_prop(key, samples, preview, outdir):
    fname, builder, res, opt = PROPS[key]
    if preview: res = (res[0] // 2, res[1] // 2)
    sc = reset(res); sc.cycles.samples = samples
    coll = bpy.data.collections.new(key); sc.collection.children.link(coll)
    objs, S = builder(coll)
    pivot = bpy.data.objects.new('pivot', None); sc.collection.objects.link(pivot)
    for o in objs:
        if o.parent is None: o.parent = pivot
    pivot.rotation_euler = (0, 0, math.radians(opt['yaw']))
    bpy.context.view_layer.update()
    studio(sc, S)
    camera(sc, [o for o in objs if o.type == 'MESH'], res)
    os.makedirs(outdir, exist_ok=True)
    sc.render.filepath = os.path.join(outdir, fname + '.png')
    bpy.ops.render.render(write_still=True)
    print('wrote', sc.render.filepath)

if __name__ == '__main__':
    argv = sys.argv[1:]; preview = '--preview' in argv
    samples = 40 if preview else 160
    for a in argv:
        if a.startswith('--samples='): samples = int(a.split('=')[1])
    keys = [a for a in argv if a in PROPS or a == 'table'] or list(PROPS) + ['table']
    outdir = os.environ.get('PROP_OUT', '') or (os.path.join('/tmp', 'prop_preview') if preview else OUT)
    for k in keys:
        if k == 'table':
            for t in ('saloon', 'strip'): render_table(t, samples, preview, outdir)
        else: render_prop(k, samples, preview, outdir)
