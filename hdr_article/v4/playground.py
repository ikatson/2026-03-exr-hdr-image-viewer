"""Pack scene.npy and night.npy for the playground: log2 of light in 11 bits, as two lossless pictures each (upper 8 bits, lower 3 bits).
Usage: python3 playground.py     Needs numpy and pillow. Writes play_{day,night}_{hi,lo}.webp."""
import json, pathlib
import numpy as np
from PIL import Image
here = pathlib.Path(__file__).parent
W, H = 1200, 800
for name, src, lo, stops in (('day', 'scene.npy', -4, 24), ('night', 'night.npy', -9, 23)):          # the same ranges are in playground.html
    s = np.load(here/src); h, w, _ = s.shape
    if name == 'day':                                                  # the page draws the disc of the sun itself, at a billion nits
        sun = json.loads((here/'sun.json').read_text()); y, x = np.mgrid[0:h, 0:w]; d = np.hypot(x+.5-sun['x']*w, y+.5-sun['y']*h)-sun['r']*w
        s = s.copy(); s[d < 2] = np.median(s[(d > 2) & (d < 4)], 0)
    v = (np.log2(np.maximum(s, 2.**lo))-lo)/stops
    v = np.stack([np.asarray(Image.fromarray(v[..., c].astype(np.float32)).resize((W, H), Image.BOX if w % W == 0 else Image.BICUBIC)) for c in range(3)], -1)      # resize logs, so that one bright pixel cannot swamp its neighbors
    i = (v.clip(0, 1)*2047+.5).astype(int); l = i & 7
    Image.fromarray((i >> 3).astype('u1')).save(here/f'play_{name}_hi.webp', lossless=True, quality=100, method=6)
    Image.fromarray(l.astype('u1')).save(here/f'play_{name}_lo.webp', lossless=True, quality=100, method=6)
    print(name, 'codes', i.min(), i.max())
