"""Grade one raw night photo into the SDR, simulated-HDR and real-HDR versions used in the article.
Usage: python3 photo.py merged.dng
Source: Google HDR+ Burst Photography Dataset, 0037_20160716_220719_999 (CC BY-SA)."""
import sys, subprocess, zlib, struct
import numpy as np, rawpy
from PIL import Image
Y = np.array([.2126, .7152, .0722], np.float32)
r = rawpy.imread(sys.argv[1])
a = r.postprocess(gamma=(1, 1), no_auto_bright=True, output_bps=16, use_camera_wb=True,
                  highlight_mode=rawpy.HighlightMode.Clip).astype(np.float32) / 65535
h, w, _ = a.shape
a = a[int(.135*h):int(.68*h), int(.20*w):int(.85*w)]
def resize(x, W):
    H = round(x.shape[0] * W / x.shape[1])
    return np.stack([np.asarray(Image.fromarray(x[..., c]).resize((W, H), Image.BILINEAR)) for c in range(3)], -1).clip(0)
a = resize(a, 1280) * np.array([1.03, .93, 1.0], np.float32)
a = np.maximum(a - .0006, 0) * 14            # exposure: 1.0 = SDR white; sensor maximum = 14
def grade(a, knee, peak):
    """Leave everything below the knee alone, roll the rest off below peak, never clip a channel."""
    L = a @ Y
    d = np.maximum(L - knee, 0); room = peak - knee
    k = room / np.log1p((14 - knee) / room * 3)
    T = np.where(L < knee, L, knee + k * np.log1p(d / room * 3) * min(1, 1))
    o = a * (T / np.maximum(L, 1e-6))[..., None]
    m = o.max(-1)
    # compress the brightest channel too, so saturated neon keeps its hue
    lim = np.where(m > peak * .8, peak * (.8 + .2 * np.tanh((m / peak - .8) / .2)), m)
    return o * (lim / np.maximum(m, 1e-6))[..., None]
enc = lambda x: np.where(x <= .0031308, 12.92*x, 1.055*np.maximum(x, 1e-9)**(1/2.4) - .055)
def jpg(x, name, q=82): Image.fromarray((enc(x.clip(0, 1))*255 + .5).astype('u1')).save(name, quality=q, subsampling=0)
def pq(n):
    y = (n / 10000).clip(0, 1) ** (2610/16384)
    return ((3424/4096 + 2413/128*y) / (1 + 2392/128*y)) ** (2523/32)
sdr, hdr = grade(a, .45, 1.), grade(a, .45, 5.)
print('sdr max', sdr.max(), 'hdr max nits', hdr.max()*203, 'share above white', (hdr.max(-1) > 1).mean())
jpg(sdr, 'sdr.jpg'); SIM = 3.5
jpg(sdr/SIM*1.0, 'sim_sdr.jpg'); jpg(grade(a, .45, SIM)/SIM, 'sim_hdr.jpg')
M = np.array([[.6274, .3293, .0433], [.0691, .9195, .0114], [.0164, .0880, .8956]], np.float32)
def avif(nits709, name, crf):
    v = (pq(nits709 @ M.T) * 65535 + .5).astype('>u2'); H, W, _ = v.shape
    ch = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    raw = b''.join(b'\0' + v[i].tobytes() for i in range(H))
    open('t.png', 'wb').write(b'\x89PNG\r\n\x1a\n' + ch(b'IHDR', struct.pack('>IIBBBBB', W, H, 16, 2, 0, 0, 0)) +
        ch(b'cICP', bytes([9, 16, 0, 1])) + ch(b'IDAT', zlib.compress(raw, 3)) + ch(b'IEND', b''))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', 't.png', '-vf', 'scale=out_color_matrix=bt2020:out_range=tv,format=yuv444p10le',
        '-c:v', 'libaom-av1', '-still-picture', '1', '-crf', str(crf), '-cpu-used', '4', '-color_primaries', 'bt2020',
        '-color_trc', 'smpte2084', '-colorspace', 'bt2020nc', '-color_range', 'tv', name], check=True)
avif(hdr * 203, 'hdr.avif', 20)
avif(np.full((128, 128, 3), 1000., np.float32), 'square.avif', 10)
# scene light for the demos: PQ-coded nits, 1.0 (SDR white) stored as 100 nits
s = resize(a, 720) * 100
Image.fromarray((pq(s) * 255 + .5).astype('u1')).save('scene.webp', quality=92, method=6)
