"""Download the scanned models, materials and panoramas that build_room.py uses, from polyhaven.com (all CC0).
You only need this to rebuild room.blend from scratch: room.blend itself already contains everything.

    python3 get_assets.py          about 200 MB, into assets/     Needs numpy, pillow and OpenEXR (pip install)"""
import json, os, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); A = os.path.join(HERE, 'assets')
MODELS = '''mid_century_lounge_chair modern_arm_chair_01 coffee_table_round_01 pachira_aquatica_01 potted_plant_04 modern_wooden_cabinet
decorative_book_set_01 ceramic_vase_01 ceramic_vase_02 ceramic_vase_03 ceramic_vase_04 wooden_bowl_01 tea_set_01 binder_notebook stationery_supplies modern_ceiling_lamp_01
wicker_basket_02 calathea_orbifolia_01'''.split()
TEXTURES = 'herringbone_parquet black_walnut_veneer_01 oak_veneer_01 painted_plaster_wall rough_linen curly_teddy_natural'.split()

def get(url, path=None):
    r = urllib.request.Request(url, headers={'User-Agent': 'hdr-room-scene-builder/1.0'})
    if path is None: return urllib.request.urlopen(r, timeout=60).read()
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True); d = urllib.request.urlopen(r, timeout=300).read()
        open(path, 'wb').write(d)
files = lambda n: json.loads(get('https://api.polyhaven.com/files/'+n))
def model(n):
    f = files(n)['blend']['1k']['blend']; get(f['url'], f'{A}/{n}/{n}.blend')
    for k, v in f['include'].items(): get(v['url'], f'{A}/{n}/{k}')
def texture(n):
    f = files(n)
    for m in ('Diffuse', 'nor_gl', 'Rough'): get(f[m]['2k']['jpg']['url'], f'{A}/textures/{n}_{m}.jpg')
def panorama(n, res): get(files(n)['hdri'][res]['exr']['url'], f'{A}/{n}_{res}.exr')

def read(path):
    import OpenEXR
    c = OpenEXR.File(path).channels(); return c.get('RGB', c.get('RGBA')).pixels[..., :3].astype(np.float32)
def view():
    """The bay outside: 1.0 = 1000 nits, the photographed sun taken out (the scene has its own), saved small enough to travel in room.blend."""
    import OpenEXR
    a = read(f'{A}/simons_town_rocks_8k.exr'); a *= 12                          # makes the photographed sun about as bright as the lamp in the scene, 67,000 lux
    L = a@np.array([.2126, .7152, .0722], np.float32); h, w = L.shape
    y, x = np.unravel_index(L.argmax(), L.shape); print('sun in the panorama at', x/w, y/h)
    top = np.where(np.arange(h) < h*.505, 300, 1500)[:, None]                    # glow around the sun up to 300,000 nits, glints on the water up to 1.5 million
    a *= np.minimum(1, top/np.maximum(L, 1e-6))[..., None]
    b = np.roll(a, w//2-x, 1)                                              # what is behind the camera needs no detail
    keep = slice(w//2-1500, w//2+1500); low = np.repeat(b.reshape(h//8, 8, w//8, 8, 3).mean((1, 3)).repeat(8, 0), 8, 1); low[:, keep] = b[:, keep]
    OpenEXR.File({'compression': OpenEXR.DWAA_COMPRESSION, 'type': OpenEXR.scanlineimage, 'dwaCompressionLevel': 90.}, {'RGB': np.roll(low, x-w//2, 1).astype(np.float16)}).write(f'{A}/view.exr')
def print_():
    """The framed picture: a black-and-white photo of mountains, cut out of another panorama."""
    from PIL import Image
    c = read(f'{A}/pizzo_pernice_4k.exr')[880:1150, 2340:2730]@np.array([.5, .4, .1], np.float32); lo, hi = np.percentile(c, (.5, 99.7))
    g = np.clip((c-lo)/(hi-lo), 0, 1)**.75; Image.fromarray(np.uint8(18+225*g)).resize((1170, 810), Image.LANCZOS).save(f'{A}/print.jpg', quality=92)

if __name__ == '__main__':
    with ThreadPoolExecutor(8) as p:
        for r in [p.submit(model, n) for n in MODELS]+[p.submit(texture, n) for n in TEXTURES]+[p.submit(panorama, 'simons_town_rocks', '8k'), p.submit(panorama, 'pizzo_pernice', '4k')]: r.result()
    view(); print_()
