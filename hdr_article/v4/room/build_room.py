"""Put room.blend together from the files in assets/ (see get_assets.py).

    blender -b -P build_room.py            or, with "pip install bpy":  python3 build_room.py

You do not need this to change the room: open room.blend in Blender and edit it there.
Light is in real units: 1.0 in a render = 1000 nits (candela per square metre). Lengths are in metres."""
import bpy, math, os, random
from mathutils import Vector, Matrix
HERE = os.path.dirname(os.path.abspath(__file__)); A = os.path.join(HERE, 'assets')
random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
DAY = bpy.context.scene; DAY.name = 'Day'
X0, X1, Y0, Y1, H = -2.75, 2.75, -3.8, 2.2, 3.20                    # the room; the window wall is at Y1
WX0, WX1, WZ0, WZ1 = -2.25, .95, .06, 2.93                         # the window
CAM = Vector((.30, -2.95, 1.16)); FOV = 63
SUN_AZ = math.radians(90+10.5); SUN_EL = math.radians(90-.408203*180) # direction to the sun; the height is that of the sun in the panorama
SUN = Vector((math.cos(SUN_AZ)*math.cos(SUN_EL), math.sin(SUN_AZ)*math.cos(SUN_EL), math.sin(SUN_EL)))
SUN_RGB = (1.10, .985, .82)

# ---------------------------------------------------------------- helpers
def collection(name, parent=None):
    c = bpy.data.collections.new(name); (parent or DAY.collection).children.link(c); return c
ROOM, FURN, PLANTS, PROPS = (collection(n) for n in ('Room', 'Furniture', 'Plants', 'Small things'))
DAYLIGHT = collection('Daylight and monitor on')
HERE_C = ROOM                                                         # new objects go here
def into(c):
    global HERE_C; HERE_C = c
def image(path, data=False):
    i = bpy.data.images.load(path, check_existing=True)
    if data: i.colorspace_settings.name = 'Non-Color'
    return i
def principled(name, **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    for k, v in kw.items(): b.inputs[k.replace('_', ' ')].default_value = (*v, 1) if isinstance(v, tuple) and len(v) == 3 else v
    return m, b, m.node_tree.nodes, m.node_tree.links
def plain(name, col, rough=.5, **kw): return principled(name, Base_Color=col, Roughness=rough, **kw)[0]
def scanned(name, tex, size, tint=None, rough=(0, 1), normal=1., turn=0, sat=1., val=1., **kw):
    """A material from a Poly Haven scan that is `size` metres wide. rough: the scan's roughness is stretched to this range."""
    m, b, N, L = principled(name, **kw)
    uv = N.new('ShaderNodeUVMap'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1/size,)*3; mp.inputs['Rotation'].default_value = (0, 0, math.radians(turn)); L.new(uv.outputs[0], mp.inputs[0])
    def tx(kind, data):
        t = N.new('ShaderNodeTexImage'); t.image = image(f'{A}/textures/{tex}_{kind}.jpg', data); L.new(mp.outputs[0], t.inputs[0]); return t.outputs[0]
    if tint is None:
        hs = N.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = sat; hs.inputs['Value'].default_value = val; L.new(tx('Diffuse', False), hs.inputs['Color']); L.new(hs.outputs[0], b.inputs['Base Color'])
    else: b.inputs['Base Color'].default_value = (*tint, 1)
    mr = N.new('ShaderNodeMapRange'); mr.inputs['To Min'].default_value, mr.inputs['To Max'].default_value = rough; L.new(tx('Rough', True), mr.inputs[0]); L.new(mr.outputs[0], b.inputs['Roughness'])
    nm = N.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = normal; L.new(tx('nor_gl', True), nm.inputs['Color']); L.new(nm.outputs[0], b.inputs['Normal'])
    return m
def add(name, verts, faces, m, bevel=0, smooth=False, uv=True):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update(); o = bpy.data.objects.new(name, me); HERE_C.objects.link(o); me.materials.append(m)
    if smooth: me.shade_smooth()
    if uv:                                                            # box-projected, 1 UV unit = 1 metre, so that scans keep their real size
        l = me.uv_layers.new(name='UVMap')
        for p in me.polygons:
            n = [abs(c) for c in p.normal]; k = n.index(max(n)); a, b = ((1, 2), (0, 2), (0, 1))[k]
            for i in p.loop_indices: v = me.vertices[me.loops[i].vertex_index].co; l.data[i].uv = (v[a], v[b])
    if bevel:
        x = o.modifiers.new('Rounded edges', 'BEVEL'); x.width = bevel; x.segments = 3; x.harden_normals = True
    return o
BOX = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
def box(name, p, q, m, bevel=.003, at=None, turn=0):
    v = [(x, y, z) for z in (p[2], q[2]) for y in (p[1], q[1]) for x in (p[0], q[0])]
    o = add(name, v, BOX, m, bevel)
    if at is not None: o.location = at; o.rotation_euler = (0, 0, math.radians(turn))
    return o
def grid(name, f, nu, nv, m, smooth=True, solid=0):
    v = [f(i/nu, j/nv) for j in range(nv+1) for i in range(nu+1)]
    fc = [(j*(nu+1)+i, j*(nu+1)+i+1, (j+1)*(nu+1)+i+1, (j+1)*(nu+1)+i) for j in range(nv) for i in range(nu)]
    o = add(name, v, fc, m, 0, smooth, uv=False); l = o.data.uv_layers.new(name='UVMap'); vs = o.data.loops
    for i in range(len(vs)): k = vs[i].vertex_index; l.data[i].uv = ((k % (nu+1))/nu, (k//(nu+1))/nv)
    if solid: o.modifiers.new('Thickness', 'SOLIDIFY').thickness = solid
    return o
def lathe(name, prof, at, m, n=72):
    o = grid(name, lambda u, v: (lambda p: (p[0]*math.cos(u*2*math.pi), p[0]*math.sin(u*2*math.pi), p[1]))(prof[round(v*(len(prof)-1))]), n, len(prof)-1, m); o.location = at; return o
def rod(name, p, q, r, m, r2=None):
    p, q = Vector(p), Vector(q); d = q-p; r2 = r if r2 is None else r2
    o = lathe(name, [(0, 0), (r, 0), (r2, d.length), (0, d.length)], p, m, 32); o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    o.modifiers.new('Edges', 'EDGE_SPLIT').split_angle = .7; return o
def model(name, at, turn=0, scale=1., parts=None, new=None, base=None):
    """Bring in a Poly Haven model (or some of its parts), standing at `at`. base: which part goes on the spot (default: the model's own origin)."""
    with bpy.data.libraries.load(f'{A}/{name}/{name}.blend') as (s, d): d.objects = [n for n in s.objects if parts is None or n in parts]
    e = bpy.data.objects.new(new or name, None); e.empty_display_size = .15; HERE_C.objects.link(e); keep = [o for o in d.objects if o and o.type == 'MESH' and 'stash' not in o.name]
    for o in d.objects:
        if o: HERE_C.objects.link(o)
    bpy.context.view_layer.update(); off = Vector()
    if base:
        b = [o.matrix_world@Vector(c) for o in keep if o.name.startswith(base) for c in o.bound_box]; off = Vector(((min(v.x for v in b)+max(v.x for v in b))/2, (min(v.y for v in b)+max(v.y for v in b))/2, min(v.z for v in b)))
    for o in keep: w = o.matrix_world.copy(); w.translation -= off; o.parent = e; o.matrix_parent_inverse = Matrix(); o.matrix_basis = w
    for o in d.objects:
        if o and o not in keep: bpy.data.objects.remove(o)
        elif o and o.asset_data: o.asset_clear()
    e.location = at; e.rotation_euler = (0, 0, math.radians(turn)); e.scale = (scale,)*3
    return e

# ---------------------------------------------------------------- materials
wall = scanned('Wall, white paint', 'painted_plaster_wall', 1.6, tint=(.80, .79, .765), rough=(.75, .95), normal=.35)
ceiling = plain('Ceiling, white paint', (.82, .82, .80), .95)
trim = plain('Trim, satin white', (.80, .80, .78), .32)
frame = plain('Window frame, black metal', (.022, .022, .024), .42)
black = plain('Black plastic', (.014, .014, .016), .38)
blackmetal = plain('Black metal', (.02, .02, .02), .35, Metallic=.6)
steel = plain('Brushed steel', (.62, .61, .6), .28, Metallic=1.)
brass = plain('Brass', (.80, .56, .25), .25, Metallic=1.)
floor = scanned('Floor, oak herringbone', 'herringbone_parquet', 2.4, rough=(.12, .52), normal=.7, sat=1.05, val=.82, Coat_Weight=.12, Coat_Roughness=.12)
oak = scanned('Oak', 'oak_veneer_01', 1.3, rough=(.25, .75), normal=.6, val=.9)
oak_up = scanned('Oak, upright grain', 'oak_veneer_01', 1.3, rough=(.25, .75), normal=.6, val=.9, turn=90)
walnut = scanned('Walnut', 'black_walnut_veneer_01', 1.0, rough=(.2, .65), normal=.6, turn=90, val=.42, sat=1.25)
slat = scanned('Walnut, upright grain', 'black_walnut_veneer_01', 1.0, rough=(.3, .75), normal=.6, turn=0, val=.42, sat=1.25)
wool = scanned('Rug, wool', 'curly_teddy_natural', .33, rough=(.85, 1), normal=1., sat=.8, val=.26)
linen, b, N, L = principled('Curtain, white linen', Base_Color=(.84, .82, .77), Roughness=.9)
uv = N.new('ShaderNodeUVMap'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (6, 11, 1); L.new(uv.outputs[0], mp.inputs[0])
nt = N.new('ShaderNodeTexImage'); nt.image = image(f'{A}/textures/rough_linen_nor_gl.jpg', True); L.new(mp.outputs[0], nt.inputs[0]); nm = N.new('ShaderNodeNormalMap'); nm.inputs[0].default_value = .5; L.new(nt.outputs[0], nm.inputs['Color']); L.new(nm.outputs[0], b.inputs['Normal'])
tl = N.new('ShaderNodeBsdfTranslucent'); tl.inputs[0].default_value = (.80, .76, .68, 1); tp = N.new('ShaderNodeBsdfTransparent'); m1 = N.new('ShaderNodeMixShader'); m1.inputs[0].default_value = .42; m2 = N.new('ShaderNodeMixShader'); m2.inputs[0].default_value = .06
L.new(b.outputs[0], m1.inputs[1]); L.new(tl.outputs[0], m1.inputs[2]); L.new(m1.outputs[0], m2.inputs[1]); L.new(tp.outputs[0], m2.inputs[2]); L.new(m2.outputs[0], N['Material Output'].inputs[0])

# ---------------------------------------------------------------- the room
into(ROOM)
T = .32                                                               # wall thickness
box('Floor', (X0-.2, Y0-.2, -.1), (X1+.2, Y1+.02, 0), floor, 0)
box('Ceiling', (X0-.2, Y0-.2, H), (X1+.2, Y1+T, H+.2), ceiling, 0)
box('Wall left', (X0-.2, Y0, 0), (X0, Y1, H), wall, 0); box('Wall right', (X1, Y0, 0), (X1+.2, Y1, H), plain('Black felt behind the slats', (.008, .008, .009), .95), 0)
SL = X1-.045                                                          # upright walnut slats on the right wall
for i in range(int((Y1-Y0)/.062)): box(f'Slat {i+1}', (SL, Y1-.005-.062*i-.036, 0), (X1, Y1-.005-.062*i, H), slat, .002)
box('Wall behind the camera', (X0-.2, Y0-.2, 0), (X1+.2, Y0, H), plain('Wall, dark blue paint', (.035, .045, .06), .8), 0)
box('Window wall, left', (X0-.2, Y1, 0), (WX0, Y1+T, H), wall, .004); box('Window wall, right', (WX1, Y1, 0), (X1+.2, Y1+T, H), wall, .004)
box('Window wall, top', (WX0, Y1, WZ1), (WX1, Y1+T, H), wall, .004); box('Window sill', (WX0, Y1, -.1), (WX1, Y1+T+.03, WZ0), trim, .006)
for n, p, q in (('left', (X0, Y0, 0), (X0+.016, Y1, .11)), ('window left', (X0, Y1-.016, 0), (WX0, Y1, .11)), ('window right', (WX1, Y1-.016, 0), (SL, Y1, .11))): box('Skirting '+n, p, q, trim, .004)
for i, y in enumerate((-2.9, -1.7, -.5, .70)): box(f'Ceiling beam {i+1}', (X0, y-.07, H-.17), (X1, y+.07, H+.01), oak, .006)
fy = Y1+.17
def bar(n, x0, z0, x1, z1, d=.07, y=fy): box('Window '+n, (x0, y, z0), (x1, y+d, z1), frame, .004)
bar('frame left', WX0, WZ0, WX0+.055, WZ1); bar('frame right', WX1-.055, WZ0, WX1, WZ1); bar('frame top', WX0, WZ1-.055, WX1, WZ1); bar('frame bottom', WX0, WZ0, WX1, WZ0+.06)
third = (WX1-WX0)/3
for i in (1, 2): bar(f'post {i}', WX0+third*i-.034, WZ0, WX0+third*i+.034, WZ1)
rod('Window handle', (WX0+third*2+.05, fy-.035, 1.0), (WX0+third*2+.05, fy-.035, 1.15), .009, steel); rod('Window handle arm', (WX0+third*2+.05, fy, 1.02), (WX0+third*2+.05, fy-.035, 1.02), .007, steel)

# ---------------------------------------------------------------- curtains: gathered folds that loosen towards the floor
def curtain(name, x0, x1, folds, seed):
    r = random.Random(seed); ph = [r.uniform(0, 6.28) for _ in range(6)]
    def f(u, v):
        w = u+.018*math.sin(u*9+ph[0])+.010*math.sin(u*23+ph[1])
        k = w*folds*2*math.pi+.35*math.sin(v*2.3+ph[2]+u*4); amp = .030+.022*v*(1+.4*math.sin(u*11+ph[3]))
        s = math.sin(k); s = math.copysign(abs(s)**.8, s)
        x = x0+(x1-x0)*(w+.012*math.cos(k)*v)+.012*v*math.sin(v*4+u*7+ph[4]); y = Y1-.115+amp*s+.008*math.sin(k*2+v*6+ph[5])*v
        return (x, y, H-.24-(H-.255)*v)
    o = grid(name, f, int(folds*34), 70, linen); o['note'] = 'light passes through it: see the Translucent node'
into(FURN)
curtain('Curtain left', -2.70, -2.02, 8.5, 1); curtain('Curtain right', .80, 1.22, 5.5, 5)
rod('Curtain rail', (-2.74, Y1-.115, H-.225), (1.34, Y1-.115, H-.225), .011, blackmetal)

# ---------------------------------------------------------------- furniture
model('mid_century_lounge_chair', (-1.02, .62, .012), 52, new='Lounge chair')
model('coffee_table_round_01', (.02, .30, .012), 20, .72, new='Coffee table'); TT = .491*.72+.012
def rug(u, v):
    x = -1.75+2.65*u; y = -.62+2.0*v; e = min(u, 1-u, v*.8, (1-v)*.8)*2.55
    return (x+.003*math.sin(v*11), y+.003*math.sin(u*13), .014*min(1, e/.02)**.5+.0015*math.sin(x*17)*math.sin(y*13))
o = grid('Rug', rug, 160, 130, wool); s = o.data.uv_layers[0].data
for d in s: d.uv = (d.uv[0]*2.65, d.uv[1]*2.0)
fib = principled('Rug fibers', Base_Color=(.30, .255, .20), Roughness=.9)[0]; o.data.materials.append(fib)     # short wool pile, grown by Blender when it renders
ps = o.modifiers.new('Rug pile', 'PARTICLE_SYSTEM').particle_system; p = ps.settings; p.name = 'Rug pile'; p.type = 'HAIR'; p.count = 45000; p.hair_length = .013; p.hair_step = 3; p.material = 2
p.child_type = 'INTERPOLATED'; p.child_percent = 2; p.rendered_child_count = 14; p.clump_factor = .55; p.roughness_1 = .006; p.roughness_2 = .006; p.roughness_endpoint = .008; p.brownian_factor = .004; p.length_random = .35
p.root_radius = .055; p.tip_radius = .03; p.radius_scale = .01; p.display_percentage = 4
# desk against the window wall
DZ = .74; dx0, dx1, dy0, dy1 = 1.0, 2.64, 1.36, 2.06
box('Desk top', (dx0, dy0, DZ-.035), (dx1, dy1, DZ), walnut, .004)
for x in (dx0+.10, dx1-.10):
    for y in (dy0+.06, dy1-.06): box('Desk leg', (x-.0175, y-.0175, 0), (x+.0175, y+.0175, DZ-.035), blackmetal, .002)
    box('Desk leg rail', (x-.0175, dy0+.06, DZ-.07), (x+.0175, dy1-.06, DZ-.035), blackmetal, .002)
box('Desk drawer', (dx0+.95, dy0+.02, DZ-.15), (dx1-.13, dy1-.1, DZ-.036), walnut, .003); box('Drawer pull', (dx0+1.14, dy0+.012, DZ-.098), (dx0+1.26, dy0+.022, DZ-.088), brass, .002)
model('modern_arm_chair_01', (1.86, .72, 0), 128, .90, new='Desk chair')
model('modern_wooden_cabinet', (X0+.29, -.95, 0), 90, .95, new='Low cabinet')

# ---------------------------------------------------------------- monitor, keyboard, mouse
into(PROPS)
M, mt = Vector((1.80, 1.80, DZ)), -7; MW, MH, mz = .708, .398, .13
box('Monitor', (-MW/2-.008, 0, mz-.012), (MW/2+.008, .014, mz+MH+.008), black, .003, M, mt); box('Monitor back', (-.26, .014, mz+.05), (.26, .045, mz+.33), black, .012, M, mt)
box('Monitor stand', (-.03, .04, .006), (.03, .052, mz+.2), steel, .003, M, mt); box('Monitor foot', (-.13, -.08, 0), (.13, .11, .007), steel, .003, M, mt)
def screen(name, nits, c):
    into(c); m, b, N, L = principled(name, Base_Color=(.012, .012, .013), Roughness=.32); m.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = nits/1000
    if nits: t = N.new('ShaderNodeTexImage'); t.image = image(os.path.join(HERE, 'screen.png')); L.new(t.outputs[0], b.inputs['Emission Color'])
    o = grid(name, lambda u, v: (-MW/2+MW*u, -.0012, mz+MH*v), 1, 1, m, False); o.location = M; o.rotation_euler = (0, 0, math.radians(mt)); into(PROPS)
key = plain('Keys', (.78, .78, .77), .45); K0 = Vector((1.78, 1.50, DZ))
box('Keyboard', (-.215, -.062, 0), (.215, .062, .010), steel, .003, K0, mt)
kv, kf = [], []
for r in range(6):
    n = 14 if r else 5; x = -.208
    for c in range(n):
        w = (.0268 if r else (.045, .03, .19, .045, .05)[c]); i = len(kv); p, q = (x, -.057+r*.0192, .010), (x+w, -.057+r*.0192+.0165, .0132)
        kv += [(a, b, z) for z in (p[2], q[2]) for b in (p[1], q[1]) for a in (p[0], q[0])]; kf += [tuple(i+j for j in t) for t in BOX]; x += w+.003
o = add('Keyboard keys', kv, kf, key, .0012); o.location = K0; o.rotation_euler = (0, 0, math.radians(mt))
o = lathe('Mouse', [(0, 0), (.030, 0), (.033, .008), (.030, .020), (.020, .030), (.0, .034)], (2.12, 1.49, DZ), key); o.scale = (.95, 1.65, 1)
# picture above the desk, in an oak frame
px, pz, pw, ph = 1.98, 1.80, .72, .54; py = Y1
for n, p, q in (('left', (-pw/2, -.028, -ph/2), (-pw/2+.018, 0, ph/2)), ('right', (pw/2-.018, -.028, -ph/2), (pw/2, 0, ph/2)), ('top', (-pw/2, -.028, ph/2-.018), (pw/2, 0, ph/2)), ('bottom', (-pw/2, -.028, -ph/2), (pw/2, 0, -ph/2+.018))): box('Picture frame '+n, p, q, oak, .0015, (px, py, pz))
box('Picture mount', (-pw/2+.01, -.012, -ph/2+.01), (pw/2-.01, -.004, ph/2-.01), plain('Paper', (.80, .79, .76), .9), 0, (px, py, pz))
pm, b, N, L = principled('Photo print', Roughness=.45); t = N.new('ShaderNodeTexImage'); t.image = image(f'{A}/print.jpg'); L.new(t.outputs[0], b.inputs['Base Color'])
grid('Photo print', lambda u, v: (-.27+.54*u, -.0135, -.187+.374*v), 1, 1, pm, False).location = (px, py, pz)
# things on the desk and the tables
model('stationery_supplies', (2.50, 1.80, DZ), 20, new='Pencil cup', parts=['stationery_supplies_pencilcup'], base='stationery_supplies_pencilcup')
model('potted_plant_04', (1.20, 1.86, DZ), 30, .9, new='Succulent'); model('binder_notebook', (2.42, 1.52, DZ), 80, parts=['binder_notebook_closed'], base='binder_notebook_closed', new='Notebook')
mug = plain('Mug, red glaze', (.50, .055, .03), .18, Coat_Weight=.5); MX = Vector((1.36, 1.55, DZ))
lathe('Mug', [(0, .003), (.030, 0), (.037, .004), (.040, .012), (.041, .05), (.041, .092), (.0395, .0945), (.038, .092), (.0375, .05), (.036, .014), (.028, .008), (0, .007)], MX, mug)
h = grid('Mug handle', lambda u, v: (lambda a, q: (.040+(.022+.0055*math.cos(q))*math.cos(a), .0075*math.sin(q), .050+(.027+.0055*math.cos(q))*math.sin(a)))((u-.5)*3.5, v*2*math.pi), 40, 16, mug); h.location = MX; h.rotation_euler = (0, 0, math.radians(200))
lathe('Coffee', [(0, .080), (.0378, .080)], MX, plain('Coffee', (.018, .008, .004), .08))
model('wooden_bowl_01', (.20, .17, TT), 40, .85, new='Wooden bowl')
model('ceramic_vase_02', (-2.36, -.35, .645), 0, .95, new='Vase'); model('ceramic_vase_04', (-2.42, -1.35, .645), 60, 1, new='Vase with handle'); model('ceramic_vase_03', (-2.42, -.60, .645), 0, .8, new='Tall vase')
z = TT
for i, (w, d, hh, c, r) in enumerate(((.30, .235, .030, (.72, .70, .66), 12), (.265, .20, .022, (.10, .17, .19), 20), (.225, .17, .018, (.62, .30, .14), 5))):
    at = (-.13, .36, z); cov = plain(f'Book cover {i+1}', c, .45); pg = bpy.data.materials.get('Book pages') or plain('Book pages', (.78, .74, .65), .9)
    box(f'Book {i+1} pages', (-w/2+.004, -d/2+.004, .002), (w/2-.004, d/2-.004, hh-.002), pg, 0, at, r); box(f'Book {i+1} back', (-w/2, -d/2, 0), (w/2, d/2, .0025), cov, .001, at, r)
    box(f'Book {i+1} front', (-w/2, -d/2, hh-.0025), (w/2, d/2, hh), cov, .001, at, r); box(f'Book {i+1} spine', (-w/2, -d/2, 0), (-w/2+.003, d/2, hh), cov, .001, at, r); z += hh

# ---------------------------------------------------------------- plants
into(PLANTS)
clay = scanned('Planter, matte white', 'painted_plaster_wall', .5, tint=(.72, .70, .66), rough=(.6, .9), normal=.6); soil = plain('Soil', (.022, .014, .009), 1.)
P = Vector((-1.83, 1.62, 0))
lathe('Planter', [(0, 0), (.150, 0), (.162, .008), (.195, .36), (.196, .372), (.190, .376), (.183, .370), (.178, .325), (0, .325)], P, clay)
grid('Soil', lambda u, v: (P.x+.180*v*math.cos(u*6.2832), P.y+.180*v*math.sin(u*6.2832), .335+.012*math.sin(u*40+v*9)*math.sin(v*17)), 80, 14, soil)
model('pachira_aquatica_01', P+Vector((0, 0, .325)), 40, 1.0, parts=['pachira_aquatica_01_bark_d', 'pachira_aquatica_01_leaves_d'], base='pachira_aquatica_01_bark_d', new='Money tree')
P2 = Vector((-2.42, -.98, .645))

# ---------------------------------------------------------------- light by day
into(DAYLIGHT); screen('Monitor screen, on: white is 200 nits', 200, DAYLIGHT)
def lamp(name, kind, energy, col, c, **kw):
    d = bpy.data.lights.new(name, kind); d.energy = energy; d.color = col; o = bpy.data.objects.new(name, d); c.objects.link(o)
    for k, v in kw.items(): setattr(d, k, v)
    return o
o = lamp('Sun, 67,000 lux', 'SUN', 67., SUN_RGB, DAYLIGHT, angle=math.radians(.53)); o.rotation_euler = SUN.to_track_quat('Z', 'Y').to_euler(); o.location = SUN*6
o = lamp('Window portal (guides Cycles, gives no light)', 'AREA', 1., (1, 1, 1), ROOM, shape='RECTANGLE', size=WX1-WX0, size_y=WZ1-WZ0); o.data.cycles.is_portal = True
o.location = ((WX0+WX1)/2, Y1+T+.05, (WZ0+WZ1)/2); o.rotation_euler = (-math.pi/2, 0, 0)

def world(name, night):
    w = bpy.data.worlds.new(name); w.use_nodes = True; N, L = w.node_tree.nodes, w.node_tree.links; bg = N['Background']; out = N['World Output']
    tc = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); L.new(tc.outputs['Generated'], mp.inputs[0])
    mp.inputs['Rotation'].default_value = (0, 0, (.5-.632935)*2*math.pi-SUN_AZ)   # turns the panorama so that its sun is where the sun lamp is
    e = N.new('ShaderNodeTexEnvironment'); e.image = image(f'{A}/view.exr'); e.image.colorspace_settings.name = 'Linear Rec.709'; L.new(mp.outputs[0], e.inputs[0]); c = e.outputs[0]
    if night:                                                          # the same bay by moonlight: less contrast, blue, about 1,000 times darker
        g = N.new('ShaderNodeGamma'); g.inputs[1].default_value = .62; L.new(c, g.inputs[0]); hs = N.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = .55; L.new(g.outputs[0], hs.inputs['Color'])
        mx = N.new('ShaderNodeVectorMath'); mx.operation = 'MULTIPLY'; mx.inputs[1].default_value = (.0009, .0013, .0021); L.new(hs.outputs[0], mx.inputs[0]); c = mx.outputs[0]
    L.new(c, bg.inputs[0])
    # the disc of the sun (or moon) as the camera sees it; its light comes from the lamp
    dt = N.new('ShaderNodeVectorMath'); dt.operation = 'DISTANCE'; dt.inputs[1].default_value = SUN; L.new(tc.outputs['Generated'], dt.inputs[0]); lt = N.new('ShaderNodeMath'); lt.operation = 'LESS_THAN'; lt.inputs[1].default_value = math.radians(.265); L.new(dt.outputs['Value'], lt.inputs[0])
    lp = N.new('ShaderNodeLightPath'); mu = N.new('ShaderNodeMath'); mu.operation = 'MULTIPLY'; L.new(lt.outputs[0], mu.inputs[0]); L.new(lp.outputs['Is Camera Ray'], mu.inputs[1])
    d = N.new('ShaderNodeBackground'); d.inputs[0].default_value = (*SUN_RGB, 1); d.inputs[1].default_value = 3. if night else 1e6; d.label = 'Moon, 3,000 nits' if night else 'Sun, 1 billion nits'
    mix = N.new('ShaderNodeMixShader'); L.new(mu.outputs[0], mix.inputs[0]); L.new(bg.outputs[0], mix.inputs[1]); L.new(d.outputs[0], mix.inputs[2]); L.new(mix.outputs[0], out.inputs[0]); return w
DAY.world = world('Bay by day', False)

# ---------------------------------------------------------------- camera and render settings
cd = bpy.data.cameras.new('Camera'); co = bpy.data.objects.new('Camera', cd); ROOM.objects.link(co); co.location = CAM; co.rotation_euler = (math.pi/2, 0, 0)
cd.angle = math.radians(FOV); cd.shift_y = .02; cd.clip_start = .05; cd.clip_end = 1000; cd.dof.use_dof = True; cd.dof.focus_distance = 3.3; cd.dof.aperture_fstop = 5.6
def settings(s, name, look):
    s.camera = co; r = s.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y = 1920, 1280; r.filepath = f'//render_{name}.exr'; f = r.image_settings; f.file_format = 'OPEN_EXR'; f.color_depth = '32'
    c = s.cycles; c.device = 'GPU'; c.samples = 256; c.preview_samples = 64; c.use_adaptive_sampling = True; c.adaptive_threshold = .015; c.use_denoising = True; c.denoiser = 'OPENIMAGEDENOISE'; c.use_preview_denoising = True
    c.max_bounces = 10; c.diffuse_bounces = 6; c.transparent_max_bounces = 24; c.caustics_reflective = c.caustics_refractive = False; c.sample_clamp_indirect = 40
    s.unit_settings.system = 'METRIC'; v = s.view_settings; v.view_transform = 'AgX'; v.look = 'AgX - Medium High Contrast'; v.exposure = look
settings(DAY, 'day', 1.3)

# ---------------------------------------------------------------- the night scene shares the room and has its own light
NIGHT = bpy.data.scenes.new('Night'); NIGHT.world = world('Bay by moonlight', True)
for c in (ROOM, FURN, PLANTS, PROPS): NIGHT.collection.children.link(c)
LIT = bpy.data.collections.new('Lamps on and monitor off'); NIGHT.collection.children.link(LIT); screen('Monitor screen, off', 0, LIT)
o = lamp('Moon', 'SUN', .0002, (.75, .87, 1.), LIT, angle=math.radians(.53)); o.rotation_euler = SUN.to_track_quat('Z', 'Y').to_euler(); o.location = SUN*6
glow = principled('Lamp glass, 10,000 nits', Base_Color=(.8, .8, .8), Roughness=.3, Emission_Color=(1.14, .97, .72), Emission_Strength=10.)[0]
off = plain('Lamp glass, off', (.8, .79, .76), .22)
for n, (x, y, z), h, r, base in (('Desk lamp', (1.22, 1.62, DZ), .24, .052, .055), ('Floor lamp', (-1.62, 1.06, 0), 1.52, .085, .13)):
    sph = [(r*math.sin(math.pi*i/40), -r*math.cos(math.pi*i/40)) for i in range(41)]; c = (x, y, z+h+r-.006)
    into(PROPS); rod(n+' base', (x, y, z), (x, y, z+.014), base, brass); rod(n+' stem', (x, y, z), (x, y, z+h), .006 if h < 1 else .009, brass)
    into(LIT); lathe(n+' globe, on', sph, c, glow); into(DAYLIGHT); lathe(n+' globe, off', sph, c, off)
settings(NIGHT, 'night', 4.2)

# ---------------------------------------------------------------- save, with everything packed in; pictures are stored as JPEG to keep the file small
from PIL import Image
os.makedirs(f'{A}/small', exist_ok=True)
for i in bpy.data.images:
    p = bpy.path.abspath(i.filepath)
    if not p.startswith(A) or p.endswith('.exr') or 'print' in p: continue
    q = f'{A}/small/'+os.path.splitext(os.path.basename(p))[0]+'.jpg'
    if not os.path.exists(q):
        im = Image.open(p); im = im.point(lambda v: v/256).convert('L') if im.mode.startswith('I') else im.convert('L' if 'rough' in p.lower() else 'RGB')
        n = 2048 if 'herringbone' in p or 'oak_veneer_01_Diffuse' in p else 1024; im.thumbnail((n, n), Image.LANCZOS); im.save(q, quality=90, subsampling=0 if 'nor' in p else 2)
    cs = i.colorspace_settings.name
    if i.packed_file: i.unpack(method='REMOVE')
    i.filepath = q; i.reload(); i.colorspace_settings.name = cs
for i in list(bpy.data.images):
    if i.users == 0: bpy.data.images.remove(i)
if bpy.context.window: bpy.context.window.workspace = bpy.data.workspaces['Layout']
for scr in bpy.data.screens:                                          # open on the finished picture: camera view, live Cycles render
    for ar in scr.areas:
        for sp in ar.spaces:
            if sp.type == 'VIEW_3D': sp.shading.type = 'RENDERED'; sp.region_3d.view_perspective = 'CAMERA'; sp.overlay.show_overlays = False; sp.clip_end = 1000; sp.lens = 35
t = bpy.data.texts.new('READ ME'); t.write('''The room from "What is HDR?"

- Two scenes share the room: Day and Night. Switch between them at the top right of the window.
- The view starts as a live render through the camera. If that is slow, choose Material Preview or Solid at the top right of the 3D view.
- Press N, then View, then "Lock Camera to View" to walk around with the camera.
- F12 renders. Image, then Save As, then OpenEXR keeps the full range. In the file, 1.0 = 1000 nits.
- To see more of the shadows or of the sky, change Render, Color Management, Exposure. It does not change the EXR.
- The bay is a photo wrapped around the scene (World). To move the sun, turn the "Sun" lamp and the World mapping together.

Models, materials and the panorama: polyhaven.com, CC0.
''')
bpy.ops.outliner.orphans_purge(do_recursive=True); bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'room.blend'), compress=True)
print('saved room.blend,', os.path.getsize(os.path.join(HERE, 'room.blend'))>>20, 'MB')
