# pip install numpy; needs ffmpeg
import numpy as np, subprocess

def pq_encode(nits):  # returns 0..1
    y = (np.clip(nits, 0, 10000) / 10000) ** 0.1593017578125
    return ((0.8359375 + 18.8515625 * y) / (1 + 18.6875 * y)) ** 78.84375

W, H = 1280, 720
x, y = np.meshgrid(np.arange(W), np.arange(H))
r = np.hypot(x - W/2, y - H/2)
# a 1,000-nit disc in a dim glow
nits = np.where(r < 60, 1000.0, 100 * np.exp(-r / 250))
# gray, so no color conversion is needed
rgb = np.repeat(nits[..., None], 3, axis=2)
frame = (pq_encode(rgb) * 65535).round().astype("<u2")

subprocess.run(["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le",
    "-s", f"{W}x{H}", "-r", "1", "-i", "-", "-frames:v", "1",
    "-vf", "scale=out_color_matrix=bt2020:out_range=tv,format=yuv420p10le",
    "-c:v", "libaom-av1", "-crf", "15", "-color_primaries", "bt2020",
    "-color_trc", "smpte2084", "-colorspace", "bt2020nc", "-color_range", "tv",
    "hdr.mp4"], input=frame.tobytes(), check=True)
