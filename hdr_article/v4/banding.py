"""Pack night.npy for the banding figure: 10-bit sRGB, as two lossless pictures (upper 8 bits, lower 2 bits).
1.0 is SDR white; the scene is exposed so that white falls at 200/3 nits. Usage: python3 banding.py"""
import pathlib
import numpy as np
from PIL import Image
here = pathlib.Path(__file__).parent
x = (np.load(here/'night.npy')*3/200).clip(0, 1)
v = (np.where(x <= .0031308, 12.92*x, 1.055*np.maximum(x, 1e-9)**(1/2.4)-.055)*1023+.5).astype(int)
Image.fromarray((v >> 2).astype('u1')).save(here/'night_hi.webp', lossless=True, quality=100, method=6)
lo = v & 3; Image.fromarray((lo[..., 0]*16+lo[..., 1]*4+lo[..., 2]).astype('u1')).convert('RGB').save(here/'night_lo.webp', lossless=True, quality=100, method=6)
