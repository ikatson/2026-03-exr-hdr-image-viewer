"""Render room.blend to EXR and NumPy files in nits: linear light, BT.709 primaries, 1.0 = 1 nit.

    blender -b room.blend -P render.py -- day 1920 512          -> scene.exr, scene.npy, sun.json
    blender -b room.blend -P render.py -- night 1200 512        -> night.exr, night.npy

The numbers are the width in pixels and the samples per pixel. The files go into the folder above this one, where images.py and
banding.py look for them. Pressing F12 in Blender also works: that EXR has 1.0 = 1000 nits."""
import bpy, math, os, sys
import numpy as np
a = sys.argv[sys.argv.index('--')+1:]; kind, W, SPP = a[0], int(a[1]), int(a[2])
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); name = os.path.join(OUT, {'day': 'scene', 'night': 'night'}[kind])
S = bpy.data.scenes[kind.capitalize()]; bpy.context.window.scene = S
S.render.resolution_x, S.render.resolution_y, S.render.resolution_percentage = W, W*2//3, 100; S.cycles.samples = SPP; S.cycles.device = 'CPU'
try:                                                     # use the graphics card if there is one
    pr = bpy.context.preferences.addons['cycles'].preferences
    for t in ('METAL', 'OPTIX', 'CUDA', 'HIP'):
        try: pr.compute_device_type = t
        except TypeError: continue
        pr.get_devices()
        for d in pr.devices: d.use = True
        if any(d.type == t for d in pr.devices): S.cycles.device = 'GPU'; break
except KeyError: pass
print('render device:', S.cycles.device, flush=True)
raw = name+'_raw.exr'; S.render.filepath = raw; bpy.ops.render.render(write_still=True)
i = bpy.data.images.load(raw); i.colorspace_settings.name = 'Non-Color'; w, h = i.size
px = np.empty(w*h*4, np.float32); i.pixels.foreach_get(px); px = px.reshape(h, w, 4)[::-1, :, :3]*1000; os.remove(raw)
# draw the disc of the sun (or moon) again, sharp and at its exact brightness: the denoiser and the lens blur soften it a little
from mathutils import Vector
cam = S.camera; cd = cam.data; lamp = next(o for o in S.objects if o.type == 'LIGHT' and o.data.type == 'SUN')
v = cam.matrix_world.to_3x3().inverted()@(lamp.matrix_world.to_3x3()@Vector((0, 0, 1))); f = .5/math.tan(cd.angle/2)
sx, sy = (.5+f*v.x/-v.z-cd.shift_x)*w, h/2-(f*v.y/-v.z-cd.shift_y)*w; rad = f*w*math.radians(.265)
yy, xx = np.mgrid[0:h, 0:w]; m = np.clip(rad-np.hypot(xx+.5-sx, yy+.5-sy)+.5, 0, 1)[..., None]
px = (px*(1-m)+np.array([1.10, .985, .82], np.float32)*(1e9 if kind == 'day' else 3e3)*m).astype(np.float32); np.save(name+'.npy', px)
if kind == 'day': open(os.path.join(OUT, 'sun.json'), 'w').write('{"x":%.5f,"y":%.5f,"r":%.6f}' % (sx/w, sy/h, rad/w))
o = bpy.data.images.new('out', w, h, float_buffer=True); o.colorspace_settings.name = 'Non-Color'
o.pixels.foreach_set(np.dstack([px, np.ones((h, w), np.float32)])[::-1].ravel()); o.filepath_raw = name+'.exr'; o.file_format = 'OPEN_EXR'; o.save(); print('wrote', name+'.exr', w, h, 'sun at', sx/w, sy/h)
