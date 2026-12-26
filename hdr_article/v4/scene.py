"""Render the article's room with Blender. Linear light, BT.709 primaries, 1.0 = 1 nit.

    blender -b -P scene.py -- 1600 192            the room by day    -> scene.exr, scene.npy, scene.blend, sun.json
    blender -b -P scene.py -- 1200 128 night      the room at night  -> night.exr, night.npy, night.blend

The numbers are width and samples per pixel. Without Blender, "pip install bpy" and then "python3 scene.py 1600 192".
Everything is built in this file, except for the picture on the monitor (screen.png, drawn by screen.py)."""
import bpy, math, sys, random, os
import numpy as np
from mathutils import Vector
args = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:]
NIGHT = 'night' in args; args = [a for a in args if a.isdigit()]
W, SPP = (list(map(int, args))+[1600, 512][len(args):])[:2]
HERE = os.path.dirname(os.path.abspath(__file__))
K = 1000.                                   # one Blender radiance unit = 1000 nits
random.seed(4)
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
CAM = Vector((.35, -2.35, 1.35))
SUN = (Vector((-.12, 1.6, 2.66)) - CAM).normalized()      # direction to the sun

def mat(name, col=(.8, .8, .8), rough=.6, **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough
    for k, v in kw.items(): b.inputs[k.replace('_', ' ')].default_value = v
    return m
def noise_mix(m, c1, c2, scale, stretch=(1, 1, 1), detail=6, bump=0):
    t = m.node_tree; N = t.nodes; L = t.links; b = N['Principled BSDF']
    tc = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = stretch
    n = N.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail
    r = N.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position = .3; r.color_ramp.elements[1].position = .7
    r.color_ramp.elements[0].color = (*c1, 1); r.color_ramp.elements[1].color = (*c2, 1)
    L.new(tc.outputs['Object'], mp.inputs[0]); L.new(mp.outputs[0], n.inputs['Vector']); L.new(n.outputs[0], r.inputs[0]); L.new(r.outputs[0], b.inputs['Base Color'])
    if bump:
        bp = N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = bump; bp.inputs['Distance'].default_value = .005
        L.new(n.outputs[0], bp.inputs['Height']); L.new(bp.outputs[0], b.inputs['Normal'])
    return m
def add(ob, m, bevel=0, smooth=False):
    ob.data.materials.append(m)
    if bevel:
        x = ob.modifiers.new('b', 'BEVEL'); x.width = bevel; x.segments = 3
    if smooth:
        for p in ob.data.polygons: p.use_smooth = True
    return ob
def box(a, b, m, bevel=.004, rot=0):
    a, b = Vector(a), Vector(b)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(a+b)/2, rotation=(0, 0, rot)); o = bpy.context.object
    o.scale = b-a; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return add(o, m, bevel)
def cyl(p, q, r, m, r2=None):
    p, q = Vector(p), Vector(q); d = q-p
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=r, radius2=r if r2 is None else r2, depth=d.length, location=(p+q)/2, rotation=d.to_track_quat('Z', 'Y').to_euler())
    o = add(bpy.context.object, m, 0, True); o.modifiers.new('e', 'EDGE_SPLIT').split_angle = .7; return o
def grid(f, nu, nv, m, solid=0, smooth=True):
    v = [f(i/nu, j/nv) for j in range(nv+1) for i in range(nu+1)]
    fc = [(j*(nu+1)+i, j*(nu+1)+i+1, (j+1)*(nu+1)+i+1, (j+1)*(nu+1)+i) for j in range(nv) for i in range(nu)]
    me = bpy.data.meshes.new('g'); me.from_pydata(v, [], fc); me.update(); o = bpy.data.objects.new('g', me); S.collection.objects.link(o)
    add(o, m, 0, smooth)
    if solid: o.modifiers.new('s', 'SOLIDIFY').thickness = solid
    return o

wall = mat('wall', (.82, .81, .78), .9) if NIGHT else noise_mix(mat('wall', rough=.9), (.80, .79, .76), (.84, .83, .80), 3, bump=.05)
trim = mat('trim', (.82, .82, .80), .35)
frame = mat('frame', (.05, .05, .055), .4)
black = mat('black', (.012, .012, .014), .35)
steel = mat('steel', (.6, .6, .62), .25, Metallic=1.)
oak = noise_mix(mat('oak', rough=.45), (.30, .165, .075), (.47, .29, .15), 5, (1, 9, 9), bump=.1)
walnut = noise_mix(mat('walnut', rough=.4), (.07, .034, .018), (.15, .075, .038), 5, (1, 8, 8), bump=.1)

# --- room shell; the window wall is at y = 1.6
X0, X1, Y0, Y1, H = -2.5, 2.6, -2.7, 1.6, 3.2
wx0, wx1, wz0, wz1 = -1.75, .55, .1, 2.95
box((X0-.2, Y0-.2, H), (X1+.2, Y1+.3, H+.2), wall, 0); box((X0-.2, Y0, 0), (X0, Y1, H), wall, 0); box((X1, Y0, 0), (X1+.2, Y1, H), wall, 0)
box((X0, Y0-.2, 0), (X1, Y0, H), mat('back', (.03, .035, .04), .9), 0)         # dark wall behind the camera soaks up the sun
box((X0-.2, Y1, 0), (wx0, Y1+.28, H), wall, 0); box((wx1, Y1, 0), (X1+.2, Y1+.28, H), wall, 0)
box((wx0, Y1, wz1), (wx1, Y1+.28, H), wall, 0); box((wx0, Y1, -.1), (wx1, Y1+.28, wz0), trim, .005)
for a, b in (((X0, Y1-.018, 0), (wx0, Y1, .12)), ((wx1, Y1-.018, 0), (X1, Y1, .12)), ((X1-.018, Y0, 0), (X1, Y1, .12)), ((X0, Y0, 0), (X0+.018, Y1, .12))): box(a, b, trim, .004)
fy = Y1+.16
def bar(x0, z0, x1, z1, t=.06): box((x0, fy, z0), (x1, fy+t, z1), frame, .004)
bar(wx0, wz0, wx0+.05, wz1); bar(wx1-.05, wz0, wx1, wz1); bar(wx0, wz1-.05, wx1, wz1); bar(wx0, wz0, wx1, wz0+.06)
mx = (wx0+wx1)/2; bar(mx-.035, wz0, mx+.035, wz1); bar(wx0, 2.18, wx1, 2.225)
cyl((mx+.055, fy-.03, 1.02), (mx+.055, fy-.03, 1.16), .009, steel)
# floor boards
y = Y0; k = 0
fl = [noise_mix(mat(f'fl{i}', rough=.38), tuple(c*g for c in (.15, .08, .04)), tuple(c*g for c in (.25, .145, .075)), 4, (9, 1, 9), bump=.08) for i, g in enumerate((.85, 1, 1.13))]
x = X0
while x < X1:
    yy = Y0 - random.random()*1.2
    while yy < Y1:
        l = random.uniform(1.2, 1.9); o = box((x, yy, -.03), (x+.138, min(yy+l-.0015, Y1+.1), 0), random.choice(fl), .0015); yy += l
    x += .1395

# --- outside
sea = mat('sea', (.012, .035, .05), .12); t = sea.node_tree; N, L = t.nodes, t.links
g = N.new('ShaderNodeNewGeometry'); bp = N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = .55; bp.inputs['Distance'].default_value = 1.2
n1 = N.new('ShaderNodeTexNoise'); n1.inputs['Scale'].default_value = .05; n1.inputs['Detail'].default_value = 12; n1.inputs['Roughness'].default_value = .62
mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (.5, 1.2, 1); L.new(g.outputs['Position'], mp.inputs[0]); L.new(mp.outputs[0], n1.inputs['Vector'])
L.new(n1.outputs[0], bp.inputs['Height']); L.new(bp.outputs[0], N['Principled BSDF'].inputs['Normal'])
bpy.ops.mesh.primitive_plane_add(size=60000, location=(0, 0, -45)); add(bpy.context.object, sea)
def ridge(xa, xb, y, h, col, seed):
    m = mat('hill', col, 1.); rs = np.random.RandomState(seed); ph = rs.rand(8)*6.3
    def f(u, v):
        x = xa+(xb-xa)*u; e = math.sin(math.pi*min(1, u*1.0))**.6
        z = h*e*(.62+sum(.3/(i+1)**1.15*math.sin((i+1)*2.3*u*math.pi+ph[i]) for i in range(8)))
        z += h*.012*math.sin(u*900+ph[0])*math.sin(u*370)
        return (x, y+v*2, -45+max(z, 0)*v)
    grid(f, 700, 6, m)
ridge(-6400, 600, 9000, 760, (.13, .17, .22), 3); ridge(-4300, -1150, 5200, 430, (.055, .075, .08), 8)
ridge(300, 5200, 12500, 520, (.2, .25, .31), 5)

# --- desk, monitor, chair
box((.78, .78, .715), (2.48, 1.52, .75), oak, .006)
for x in (.84, 2.42):
    for y in (.84, 1.46): cyl((x, y, 0), (x, y, .715), .017, black, .021)
box((1.92, .92, .1), (2.36, 1.46, .70), walnut, .006)
for z in (.12, .32, .52): box((1.93, .905, z), (2.35, .925, z+.17), walnut, .004); box((2.09, .888, z+.12), (2.19, .906, z+.132), steel, .003)
M = Vector((1.62, 1.27, 0)); a = math.radians(-9)
R = lambda x, y, z: tuple(M + Vector((x*math.cos(a)-y*math.sin(a), x*math.sin(a)+y*math.cos(a), z)))
def rbox(p, q, m, bv=.004):
    p, q = Vector(p), Vector(q); c = (p+q)/2; bpy.ops.mesh.primitive_cube_add(size=1, location=R(*c), rotation=(0, 0, a)); o = bpy.context.object
    o.scale = q-p; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True); return add(o, m, bv)
MW, MH = .74, .43; mz = .90
rbox((-MW/2-.012, 0, mz-.016), (MW/2+.012, .035, mz+MH+.012), black, .006); rbox((-.035, .03, .78), (.035, .055, mz+.2), black); rbox((-.13, -.07, .75), (.13, .13, .762), black, .005)
sm = mat('screen', (.01, .01, .01), .35); N, L = sm.node_tree.nodes, sm.node_tree.links; tx = N.new('ShaderNodeTexImage'); tx.image = bpy.data.images.load(os.path.join(HERE, 'screen.png'))
L.new(tx.outputs[0], N['Principled BSDF'].inputs['Emission Color']); N['Principled BSDF'].inputs['Emission Strength'].default_value = 0 if NIGHT else 200/K      # the monitor is off at night
o = grid(lambda u, v: R(-MW/2+MW*u, -.001, mz+MH*v), 1, 1, sm, smooth=False); uv = o.data.uv_layers.new()
for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))): uv.data[i].uv = c
rbox((-.24, -.33, .75), (.2, -.2, .766), mat('kb', (.55, .55, .56), .5), .004)
for r in range(5):
    for c in range(14): rbox((-.232+c*.0305, -.325+r*.0238, .766), (-.232+c*.0305+.027, -.325+r*.0238+.0205, .772), mat('key', (.85, .85, .85), .5) if r+c == 0 else bpy.data.materials['key'], .002)
rbox((.27, -.31, .75), (.33, -.21, .775), bpy.data.materials['key'], .012)
def lathe(prof, c, m, n=64):
    return grid(lambda u, v: (lambda p: (c[0]+p[0]*math.cos(u*2*math.pi), c[1]+p[0]*math.sin(u*2*math.pi), c[2]+p[1]))(prof[round(v*(len(prof)-1))]), n, len(prof)-1, m)
cer = mat('mug', (.62, .10, .06), .22)
lathe([(0, .004), (.034, 0), (.040, .01), (.041, .09), (.038, .092), (.036, .088), (.035, .02), (0, .015)], (1.05, 1.0, .75), cer)
bpy.ops.mesh.primitive_torus_add(location=(1.005, 1.0, .797), rotation=(math.pi/2, 0, 0), major_radius=.025, minor_radius=.006); add(bpy.context.object, cer, 0, True)
if NIGHT:                                                # a glass globe lamp, 10,000 nits, about as much light as a 60-watt bulb
    cyl((.98, 1.28, .75), (.98, 1.28, .765), .06, steel); cyl((.98, 1.28, .76), (.98, 1.28, 1.02), .008, steel)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=.05, location=(.98, 1.28, 1.06)); add(bpy.context.object, mat('globe', (.8, .8, .8), .3, Emission_Color=(1.12, .98, .80, 1), Emission_Strength=10000/K), 0, True)
z = .75
for (w, dd, h, c, r) in ((.24, .17, .028, (.05, .12, .2), .1), (.22, .16, .02, (.7, .6, .42), -.12), (.2, .145, .024, (.5, .12, .08), .22)):
    box((2.24-w/2, 1.2-dd/2, z), (2.24+w/2, 1.2+dd/2, z+h), mat('bk', c, .6), .002, r); z += h
# chair with a curved back, turned a little towards the window
felt = noise_mix(mat('felt', rough=.95, Sheen_Weight=.4), (.12, .15, .155), (.18, .215, .22), 60, bump=.3)
cx, cy, ca = 1.22, .30, math.radians(20)
def C(x, y, z): return (cx+x*math.cos(ca)-y*math.sin(ca), cy+x*math.sin(ca)+y*math.cos(ca), z)
def shell(u, v):
    s = (u-.5)*2; t_ = v*1.65
    if t_ < .75: y, z = .24-t_*.55, .455-.02*math.sin(t_*3)
    else:
        q = t_-.75; y, z = -.17-.12*(1-math.exp(-q*3))-.03*q, .445+.46*max(q-.03*math.exp(-q*8), 0)
    w = .235-.035*max(t_-1.35, 0)**1.3; curl = .07*s*s
    return C(s*w, y+(curl*min(1, max(t_-.55, 0)*2)), z+curl*.6*max(0, 1-t_))
o = grid(shell, 24, 40, felt, .028); x = o.modifiers.new('ss', 'SUBSURF'); x.render_levels = 2
for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)): cyl(C(sx*.15, sy*.13-.03, .44), C(sx*.22, sy*.21-.03, 0), .014, oak, .010)

# --- window side: rug, plant, curtains, side table
rug = noise_mix(mat('rug', rough=1.), (.13, .15, .17), (.22, .24, .26), 90, bump=.8)
box((-1.75, -1.15, 0), (.45, .75, .012), rug, .006)
for yy in (-.95, .5): box((-1.75, yy, .0121), (.45, yy+.05, .0127), mat('stripe', (.5, .46, .38), 1.), 0)
pot = noise_mix(mat('pot', rough=.7), (.72, .70, .66), (.80, .78, .74), 12)
P = Vector((-1.45, .95, 0)); lathe([(0, 0), (.13, 0), (.15, .02), (.185, .30), (.175, .305), (.16, .27), (0, .265)], P, pot)
leaf = bpy.data.materials.new('leaf'); leaf.use_nodes = True; N, L = leaf.node_tree.nodes, leaf.node_tree.links; b = N['Principled BSDF']; b.inputs['Base Color'].default_value = (.035, .115, .03, 1); b.inputs['Roughness'].default_value = .32
tr = N.new('ShaderNodeBsdfTranslucent'); tr.inputs[0].default_value = (.16, .40, .045, 1); mxs = N.new('ShaderNodeMixShader'); mxs.inputs[0].default_value = .45
L.new(b.outputs[0], mxs.inputs[1]); L.new(tr.outputs[0], mxs.inputs[2]); L.new(mxs.outputs[0], N['Material Output'].inputs[0])
for i in range(30):                                       # rubber-plant style: stem, then a broad folded leaf
    az = i*2.399+random.uniform(-.25, .25); hgt = .42+i*.034; reach = .20+.22*math.sin(min(1, (i+4)/22)*math.pi)
    base = P+Vector((.03*math.cos(az), .03*math.sin(az), hgt)); ln = random.uniform(.26, .36)*(1-.25*i/30); wd = ln*.27; up = .55-.35*(1-i/30)
    dv = Vector((math.cos(az), math.sin(az), 0)); sv = Vector((-math.sin(az), math.cos(az), 0)); j = base+dv*reach*.45+Vector((0, 0, .07)); cyl(base, j, .005, leaf)
    def lf(u, v): s = (u-.5)*2; w = wd*math.sin(math.pi*min(1, v**.8*.97+.015))**.8; return tuple(j+dv*(ln*v)+sv*(w*s)+Vector((0, 0, up*ln*v-.62*ln*v*v+abs(s)*w*.35)))
    grid(lf, 8, 16, leaf)
cyl(P+Vector((0, 0, .26)), P+Vector((0, 0, 1.46)), .016, mat('stem', (.12, .075, .04), .8), .007)
cl = bpy.data.materials.new('cloth'); cl.use_nodes = True; N, L = cl.node_tree.nodes, cl.node_tree.links; N.remove(N['Principled BSDF'])
d1 = N.new('ShaderNodeBsdfDiffuse'); d1.inputs[0].default_value = (.80, .77, .70, 1); t1 = N.new('ShaderNodeBsdfTranslucent'); t1.inputs[0].default_value = (.70, .65, .56, 1); q = N.new('ShaderNodeMixShader'); q.inputs[0].default_value = .35
L.new(d1.outputs[0], q.inputs[1]); L.new(t1.outputs[0], q.inputs[2]); L.new(q.outputs[0], N['Material Output'].inputs[0])
def curtain(x0, x1, folds, ph):
    grid(lambda u, v: (x0+(x1-x0)*u+.012*math.sin(v*5+u*9), 1.46+(.035+.018*v)*math.sin(u*folds*2*math.pi+ph+.5*math.sin(v*2.2)), 3.03-3.0*v), 260, 40, cl)
curtain(-2.38, -1.72, 9, 0); curtain(.50, .74, 4.5, 1)
cyl((-2.45, 1.47, 3.05), (.86, 1.47, 3.05), .013, black)
box((1.36, 1.565, 1.72), (1.96, 1.598, 2.52), black, .003); pic = noise_mix(mat('pic', rough=.8), (.75, .72, .66), (.16, .27, .33), 2.2, (1, 1, 1.8), 2); box((1.375, 1.558, 1.735), (1.945, 1.57, 2.505), mat('mat_', (.86, .85, .82), .9), 0); box((1.47, 1.552, 1.85), (1.85, 1.560, 2.39), pic, 0)

# --- light: sun lamp (67,000 lux, so the disc is about 1 billion nits) and a clear, slightly hazy sky with thin cloud
sd = bpy.data.lights.new('sun', 'SUN'); so = bpy.data.objects.new('sun', sd); S.collection.objects.link(so)
sd.energy = (.2 if NIGHT else 67000)/K; sd.angle = math.radians(.53); sd.color = (1.10, .985, .82); so.rotation_euler = SUN.to_track_quat('Z', 'Y').to_euler()
wd_ = bpy.data.worlds.new('w'); S.world = wd_; wd_.use_nodes = True; N, L = wd_.node_tree.nodes, wd_.node_tree.links; bg = N['Background']
def math_(op, a, b=None, clamp=False):
    n = N.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: L.new(v, n.inputs[i])
    return n.outputs[0]
tc = N.new('ShaderNodeTexCoord'); dt = N.new('ShaderNodeVectorMath'); dt.operation = 'DOT_PRODUCT'; dt.inputs[1].default_value = SUN; L.new(tc.outputs['Generated'], dt.inputs[0])
sp = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Generated'], sp.inputs[0]); up = math_('MAXIMUM', sp.outputs[2], .0)
ang = math_('ARCCOSINE', math_('MINIMUM', dt.outputs['Value'], .9999999))                 # radians from the sun
ramp = N.new('ShaderNodeValToRGB'); L.new(math_('POWER', up, .5), ramp.inputs[0]); e = ramp.color_ramp.elements
e[0].color = (7.6, 7.9, 8.1, 1); e[1].position = 1; e[1].color = (1.1, 2.0, 4.1, 1); z = e.new(.38); z.color = (3.6, 5.2, 7.9, 1)
glow = math_('ADD', math_('MULTIPLY', math_('EXPONENT', math_('MULTIPLY', ang, -7.)), 7.), math_('DIVIDE', .010, math_('ADD', math_('POWER', ang, 2.), .00012)))
nz = N.new('ShaderNodeTexNoise'); nz.inputs['Detail'].default_value = 9; nz.inputs['Roughness'].default_value = .58; nz.inputs['Scale'].default_value = 1.5
cb = N.new('ShaderNodeCombineXYZ'); dz = math_('ADD', up, .12); L.new(math_('MULTIPLY', math_('DIVIDE', sp.outputs[0], dz), .8), cb.inputs[0]); L.new(math_('DIVIDE', sp.outputs[1], dz), cb.inputs[1]); L.new(cb.outputs[0], nz.inputs['Vector'])
cloud = math_('MULTIPLY', math_('SUBTRACT', nz.outputs[0], .50), 4.5, True)
def mixc(kind, a, b, f):
    n = N.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.blend_type = kind; n.clamp_factor = False
    (L.new(f, n.inputs[0]) if not isinstance(f, (int, float)) else setattr(n.inputs[0], 'default_value', f))
    for i, v in ((6, a), (7, b)):
        if isinstance(v, tuple): n.inputs[i].default_value = (*v, 1)
        else: L.new(v, n.inputs[i])
    return n.outputs[2]
c = mixc('MIX', ramp.outputs[0], (17., 16.4, 15.4), math_('MULTIPLY', cloud, .75)); c = mixc('ADD', c, (1.05, .98, .86), glow)
if NIGHT:                                                # just after dusk: 3 nits at the horizon, 0.3 overhead, a soft glow around the moon
    e[0].color = (2.3, 2.6, 3.5, 1); e[1].position = .75; e[1].color = (.12, .20, .42, 1); e[2].position = .3; e[2].color = (.75, 1.0, 1.55, 1)
    c = mixc('ADD', ramp.outputs[0], (1., .97, .9), math_('MULTIPLY', math_('EXPONENT', math_('MULTIPLY', ang, -9.)), 1.6))
L.new(c, bg.inputs[0]); bg.inputs[1].default_value = 1/K if NIGHT else 1.

# --- camera and render
cd = bpy.data.cameras.new('c'); co = bpy.data.objects.new('c', cd); S.collection.objects.link(co); S.camera = co
co.location = CAM; co.rotation_euler = (math.pi/2, 0, 0); cd.angle = math.radians(62); cd.shift_y = .03; cd.clip_end = 1e6
S.render.engine = 'CYCLES'; cy_ = S.cycles; cy_.samples = SPP; cy_.use_adaptive_sampling = True; cy_.adaptive_threshold = .015
cy_.use_denoising = True; cy_.denoiser = 'OPENIMAGEDENOISE'; cy_.max_bounces = 10; cy_.diffuse_bounces = 6; cy_.caustics_reflective = cy_.caustics_refractive = False; cy_.sample_clamp_indirect = 60
try:                                                     # use the graphics card if there is one
    pr = bpy.context.preferences.addons['cycles'].preferences
    for kind in ('METAL', 'OPTIX', 'CUDA', 'HIP'):
        try: pr.compute_device_type = kind
        except TypeError: continue
        pr.get_devices()
        for dv in pr.devices: dv.use = True
        if any(dv.type == kind for dv in pr.devices): cy_.device = 'GPU'; break
except KeyError: pass
print('render device:', cy_.device, flush=True)
S.render.resolution_x = W; S.render.resolution_y = W*2//3
# save through a buffer, scale to nits, and draw the sun's disc at its true brightness
im_ = S.render.image_settings; im_.file_format = 'OPEN_EXR'; im_.color_depth = '32'; S.render.filepath = '/tmp/raw.exr'
bpy.ops.file.pack_all(); bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'night.blend' if NIGHT else 'scene.blend'))   # to look around in Blender
bpy.ops.render.render(write_still=True)
i = bpy.data.images.load('/tmp/raw.exr'); i.colorspace_settings.name = 'Non-Color'; w, h = i.size
px = np.empty(w*h*4, np.float32); i.pixels.foreach_get(px); px = px.reshape(h, w, 4)[::-1, :, :3]*K
f = .5/math.tan(cd.angle/2); d = SUN; sx = (.5+f*d.x/d.y)*w; sy = h/2-(f*d.z/d.y-cd.shift_y)*w
yy, xx = np.mgrid[0:h, 0:w]; rad = f*w*math.radians(.265)
m = np.clip(rad-np.hypot(xx+.5-sx, yy+.5-sy)+.5, 0, 1)[..., None]
px = px*(1-m)+np.array([1.10, .985, .82], np.float32)*(3000. if NIGHT else 1.0e9)*m
name = os.path.join(HERE, 'night' if NIGHT else 'scene'); np.save(name+'.npy', px.astype(np.float32))
if not NIGHT: open(os.path.join(HERE, 'sun.json'), 'w').write('{"x":%.5f,"y":%.5f,"r":%.6f}' % (sx/w, sy/h, rad/w))
o = bpy.data.images.new('out', w, h, float_buffer=True); o.colorspace_settings.name = 'Non-Color'
o.pixels.foreach_set(np.dstack([px, np.ones((h, w))])[::-1].astype(np.float32).ravel()); o.filepath_raw = name+'.exr'; o.file_format = 'OPEN_EXR'; o.save()
print('wrote', name+'.exr', w, h)
