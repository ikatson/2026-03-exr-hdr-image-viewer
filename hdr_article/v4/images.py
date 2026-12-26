"""Turn scene.npy (linear light, 1.0 = 1 nit) into every picture the article uses, and print the callout values.
Usage: python3 images.py     Needs numpy, pillow and ffmpeg with libaom-av1 and libx265."""
import json, subprocess, pathlib
import numpy as np
from PIL import Image
here = pathlib.Path(__file__).parent
Y = np.array([.2126, .7152, .0722], np.float32)
TO2020 = np.array([[.6274, .3293, .0433], [.0691, .9195, .0114], [.0164, .0880, .8956]], np.float32)
s = np.load(here/'scene.npy'); H0, W0, _ = s.shape
WHITE = 200.                                            # nits of SDR white in every version

def shrink(x, W):
    """Resize encoded values, never raw light: one sun pixel would swamp its neighbors."""
    H = round(x.shape[0]*W/x.shape[1])
    return np.stack([np.asarray(Image.fromarray(x[..., c].astype(np.float32)).resize((W, H), Image.BICUBIC)) for c in range(3)], -1)
srgb = lambda x: np.where(x <= .0031308, 12.92*x, 1.055*np.maximum(x, 1e-9)**(1/2.4)-.055)
def pq(n):
    y = (n/10000).clip(0, 1)**(2610/16384)
    return ((3424/4096+2413/128*y)/(1+2392/128*y))**(2523/32)
def unpq(e):
    p = e.clip(0, 1)**(32/2523); return 1e4*(np.maximum(p-3424/4096, 0)/(2413/128-2392/128*p))**(16384/2610)
def jpg(x, name, q=84): Image.fromarray((srgb(x.clip(0, 1))*255+.5).astype('u1')).save(here/name, quality=q, subsampling=0)

# Tone curves: scene nits in, picture nits out. All of them treat the room the same way, up to 200 nits in the scene (paper and wall).
# From there on, SDR has to squeeze the sky, the sun and the glare under its white; HDR lets them rise.
ROOM = [(1, .45), (10, 4.5), (60, 27), (200, 80)]
SDR = ROOM+[(1000, 124), (5000, 160), (3e4, 186), (3e5, 200)]
HDR = ROOM+[(1000, 200), (5000, 520), (3e4, 1150), (3e5, 2000)]
SIM = ROOM+[(1000, 185), (5000, 410), (3e4, 740), (3e5, 1000)]     # HDR for the simulations, where 1,000 nits is your screen's white
def curve(points):
    """A smooth, always rising curve through the points, on log scales."""
    x, y = np.log(np.array(points, np.float64)).T; h, d = np.diff(x), np.diff(y)/np.diff(x)
    m = np.concatenate([[d[0]], 2/(1/d[1:]+1/d[:-1]), [d[-1]]])
    g = np.linspace(x[0], x[-1], 4096); i = np.clip(np.searchsorted(x, g)-1, 0, len(h)-1); t = (g-x[i])/h[i]
    v = y[i]*(1+2*t)*(1-t)**2+y[i+1]*t*t*(3-2*t)+h[i]*(m[i]*t*(1-t)**2-m[i+1]*t*t*(1-t))
    return lambda n: np.where(n < points[0][0], n*points[0][1]/points[0][0], np.exp(np.interp(np.log(np.maximum(n, 1e-6)), g, v)))
def grade(x, points):
    c, peak = curve(points), points[-1][1]
    L = np.maximum(x@Y, 1e-6); a = x*(c(L)/L)[..., None]; b = c(np.maximum(x, 0))      # keep the color, or let brights go white: mostly the first
    o = .7*a+.3*b; m = o.max(-1); lim = np.where(m > peak*.9, peak*(.9+.1*np.tanh((m/peak-.9)/.1)), m)
    return (o*(lim/np.maximum(m, 1e-6))[..., None]).astype(np.float32)

def video(nits, name, crf=13):
    """One-frame HDR10 video, twice: AV1 for Chrome, Edge and Firefox, HEVC for Safari."""
    h, w = nits.shape[0]//2*2, nits.shape[1]//2*2
    raw = (pq((nits[:h, :w]@TO2020.T))*65535+.5).astype('<u2').tobytes()
    tags = ['-color_primaries', 'bt2020', '-color_trc', 'smpte2084', '-colorspace', 'bt2020nc', '-color_range', 'tv']
    for out, enc in ((f'{name}.av1.mp4', ['-c:v', 'libaom-av1', '-crf', str(crf-8), '-cpu-used', '3']),
                     (f'{name}.hevc.mp4', ['-c:v', 'libx265', '-crf', str(crf-1), '-preset', 'slow', '-tag:v', 'hvc1', '-x265-params', 'log-level=error:hdr10=1:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc'])):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb48le', '-s', f'{w}x{h}', '-r', '1', '-i', '-',
            '-vf', 'scale=in_range=full:out_range=tv:out_color_matrix=bt2020:flags=accurate_rnd+full_chroma_int,format=yuv420p10le',
            *enc, '-frames:v', '1', *tags, '-movflags', '+faststart', str(here/out)], input=raw, check=True)

if __name__ == '__main__':
    e = np.minimum(s, 3e5)
    fit = lambda x: np.minimum(unpq(shrink(pq(x), 1440)), x.max()).astype(np.float32)
    sdr, hdr = fit(grade(e, SDR)), fit(grade(e, HDR))
    jpg(sdr/WHITE, 'sdr.jpg'); jpg(sdr/1000, 'sim_sdr.jpg'); jpg(fit(grade(e, SIM))/1000, 'sim_hdr.jpg')
    video(sdr, 'sdr'); video(hdr, 'hdr')
    t = np.full((360, 640, 3), 203., np.float32); t[110:250, 250:390] = 1000; video(t, 'test', 12)
    # scene light for the interactive figures: log2, 1 nit to 2^20 nits, dithered so that 8 bits do not band
    sun = json.loads((here/'sun.json').read_text()); yy, xx = np.mgrid[0:H0, 0:W0]; d = np.hypot(xx+.5-sun['x']*W0, yy+.5-sun['y']*H0)-sun['r']*W0
    b = s.copy(); b[d < 2] = np.median(s[(d > 2) & (d < 4)], 0)     # the page draws the sun's disc itself, at a billion nits
    c = shrink(np.log2(b.clip(1, 2**20))/20*255, 1200)
    Image.fromarray((c+np.random.default_rng(1).random(c.shape[:2])[..., None]).clip(0, 255).astype('u1')).save(here/'light.jpg', quality=88, subsampling=0)
    pts = json.loads((here/'points.json').read_text()); out = []
    for p in pts:
        x, y = int(p['x']*W0), int(p['y']*H0); r = 1 if p['id'] == 'sun' else 5; k = W0/1440
        n = float(np.median((s@Y)[y-r:y+r+1, x-r:x+r+1])); xx, yy = int(x/k), int(y/k); f = lambda z: np.median(z[yy-3:yy+4, xx-3:xx+4].reshape(-1, 3), 0)
        S, D = f(sdr), f(hdr)
        out.append({**p, 'nits': n, 'rgb': [int(v) for v in (srgb((S/WHITE).clip(0, 1))*255+.5)], 'sdr': float(S@Y), 'hdr': float(D@Y), 'pq': int(pq(np.float32(D@Y))*1023+.5)})
        print(out[-1])
    (here/'values.json').write_text(json.dumps(out)); print('size', hdr.shape, 'hdr max', hdr.max(), 'share over SDR white', (hdr.max(-1) > WHITE).mean())
