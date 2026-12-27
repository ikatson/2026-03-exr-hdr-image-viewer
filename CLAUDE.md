# HDR article and HDR image viewer

Two projects share this repo:

1. **The article "What is HDR?"**, one self-contained HTML page with a playground. Its sources are in `hdr_article/v4/`. This is the active part.
2. **exhdr**, a small Rust viewer for HDR images on macOS and Windows. It is in `src/`.

They share no code. The repo is public, and GitHub Pages publishes `main` within about a minute of each push:
<https://ikatson.github.io/2026-03-exr-hdr-image-viewer/>

## Files

| Path | What it is |
|---|---|
| `what_is_hdr.html` | The built article. **Never edit it by hand**: change the sources and build it. |
| `index.html`, `.nojekyll` | For GitHub Pages. `index.html` redirects to the article and keeps `?…` and `#…`. |
| `hdr_article/v4/` | Sources of the article. Its `README.md` has every step to make the pictures and the room again. |
| `src/`, `Cargo.toml` | The viewer. |
| `what_is_hdr.md` | Igor's own notes, the start of the article. Don't edit. |
| `what_is_hdr_v2.md` | An old script for the article. Don't edit. |
| `hdr_article/v3/` | The previous article. Kept for reference. |
| `hdr_article/*.py`, `*.js`, `template.html`, `scene_hdr.avif`, `desk/` | The first article. Kept for reference. |
| `js/rawhtml/` | A small experiment with gradients. Not used by the article. |

`images/` and `target/` are ignored by git. Old branches (`windows`, `yuv`, `hdr-article`, `fix/viewer-correctness`) are already in `main`.

## The article

Build it after every change to its sources, and commit the result with them:

    cd hdr_article/v4 && python3 build.py ../../what_is_hdr.html      # needs only Python

`build.py` replaces each `{{file}}` in `template.html` with that file: pictures and videos as data URLs, JSON, code, and `playground.html`. The page loads nothing from the network. Keep it that way.

| File in `hdr_article/v4/` | What it is | Made by |
|---|---|---|
| `template.html` | The text, styles and scripts of the article | by hand |
| `playground.html` | The Playground section: styles, HTML and script. All ids start with `pg-`. | by hand |
| `sdr.jpg`, `sim_sdr.jpg`, `sim_hdr.jpg`, `light.jpg` | The room as SDR, as simulated SDR and HDR, and as a map of its light | `images.py` |
| `sdr.*.mp4`, `hdr.*.mp4`, `test.*.mp4` | One-frame HDR videos: the room, and the test for your screen. AV1, and HEVC for Safari. | `images.py` |
| `values.json` | Nits of the labeled points in the room. `points.json` says where they are. | `images.py` |
| `night_hi.webp`, `night_lo.webp` | The night room in 10 bits, for the section about banding | `banding.py` |
| `play_*_hi.webp`, `play_*_lo.webp` | Both rooms with their full range, for the playground | `playground.py` |
| `sun.json` | Where the sun is in the picture | `room/render.py` |
| `cinema.webp` | The movie example, from Google's HDR+ dataset (CC BY-SA) | by hand |
| `example.py` | The code sample shown in the article. It must run as it is. | by hand |
| `encoder/` | The AV1 encoder that runs inside the playground: `onevideo.c`, `worker.js`, and the built `encoder.js` and `encoder.wasm.gz` | `encoder/build.sh` |
| `room/room.blend` | The 3D room, scenes Day and Night, with everything packed inside | `room/build_room.py`, then Blender |

The renders `scene.npy` and `night.npy` are too large for git. You need them only to run `images.py`, `banding.py` or `playground.py`. `room/render.py` makes them again: use a computer with a graphics card. Save `room.blend` with Blender 5.1, or it warns when it opens.

**Units.** In `scene.npy`, `night.npy` and the EXR files from `render.py`, 1.0 = 1 nit. In Blender itself (F12), 1.0 = 1,000 nits. The article's pictures use 200 nits as SDR white, the playground uses 203.

### Showing real HDR in a browser

Learned by measuring. Don't undo it without measuring again.

- **Use one-frame PQ videos, not HDR pictures (AVIF, PNG) and not a WebGPU canvas.** On Windows, Chrome multiplies pictures and canvases by the system's SDR brightness (80 to 480 nits), so they are too bright and a test pattern finds a wrong peak. Videos came out within about 1% of the nits in the file. WebGPU is only the fallback where AV1 doesn't play.
- **Tone mapping.** Chrome tone maps a PQ video if its stated peak (MaxCLL, else the mastering peak, else 1,000 nits) is above what the screen can show. The playground states the real peak of the picture, so nothing is compressed twice. On Windows, Chrome does it for some videos and not for others, which flickers, so there the playground always states 203 nits.
- **The peak test is two videos** on top of each other, each with its own stated peak. With both squares in one video, tone mapping hides the inner one, or it disappears at the wrong place.
- **A video shows its first frame only after `play()`.** Battery savers can refuse it (`NotAllowedError`). `AbortError` is normal here, because one frame ends at once.
- **`(video-dynamic-range: high)` can be false where HDR video works.** Use `(dynamic-range: high)`. No browser says by default how bright the screen gets.
- 203 nits means real nits on Windows. On Macs and phones it means the current SDR white, whatever its real nits.

### Testing the page

There are no automated tests. Before you push:

1. Open the built page in a browser at phone width (390 px) and at desktop width. Check that nothing overflows and the console has no errors.
2. In the playground, turn on Developer mode. It shows the formulas, live values, and at the end how real HDR gets to the screen (`video` or `WebGPU`). Add `?hdr=webgpu` before the `#` to test the fallback.
3. If you changed the pixels or the encoder, decode one of the page's videos with ffmpeg and compare its nits with the values the page sent.

Headless Chrome shows PQ videos wrong: gray and foggy. For screenshots, run normal Chrome under `xvfb-run` with `--use-angle=swiftshader --ignore-gpu-blocklist`.
Only a real HDR screen shows if the result looks right. On Windows, a screen capture in scRGB half float (`ffmpeg -f lavfi -i ddagrab=output_fmt=rgbaf16`, 1.0 = 80 nits) gives the real nits that Windows sends to the screen. Say in your report what you could not test.

### Writing rules

- Plain language as in ISO 24495-1, from start to finish. Short sentences, conclusions first, how it works later. No filler, and no captions that repeat what the reader sees.
- The main text is for curious, tech-savvy people. The appendix is for software engineers.
- Most readers have no good HDR screen, so every HDR point also needs a simulation. Real HDR is the extra.
- Every SDR version must be graded well, with nothing blown out. A bad SDR picture makes the comparison unfair.
- No number without a source or a measurement. Banding and brightness are matters of perception, so say so.
- What the article argues: HDR is mostly about bright highlights. SDR has no fixed maximum, so "SDR is 100 nits" is a convention of grading rooms. 203 nits (BT.2408) is only a convention too, and 10,000 is only the end of the PQ scale. Range and bit depth belong together. PQ's exact nits take the brightness control away from the viewer. Paper white is a key idea. Most movies are dark, and games show HDR best.
- In the playground, hide controls that do nothing, and keep exact math in Developer mode.

## The viewer (exhdr)

    cargo run --release -- picture.exr
    cargo test

It builds only for macOS and Windows. On Linux, type-check both (run `rustup target add` for them first):

    cargo check --target aarch64-apple-darwin
    cargo check --target x86_64-pc-windows-msvc

| File in `src/` | What it does |
|---|---|
| `main.rs` | Command line and event loop |
| `app.rs` | Window, keys, frame loop, and loading the picture (`open_image`, `open_yuv`) |
| `renderer.rs`, `r_to_rgb.wgsl` | The main pass: fit the picture, black level, exposure, tone mapping. The curves are in the shader. |
| `texture.rs` | Uploads each color channel, with smaller copies made in linear light |
| `picker.rs`, `pick_rgb.wgsl` | Reads the pixel under the mouse, before and after tone mapping |
| `blit.rs` | Copies the result to the screen |
| `text_overlay.rs`, `text_overlay.wgsl`, `text_rasterize.wgsl` | The status text |
| `platform/osx.rs`, `platform/windows.rs`, `display_hdr.rs` | Ask the system for the screen's peak |
| `stats.rs` | Prints percentiles of each channel |
| `hdr.rs`, `macos_edr.rs` | Empty leftovers |

- **Keys:** `[` `]` exposure, `-` `=` peak, `0` peak from the system, `T` / `Shift+T` tone mapping, `B` / `Shift+B` black level, `N` black level 0, `F` full screen, click to read a pixel.
- **Units:** in EXR and other pictures, 1.0 = SDR white, set to 300 nits in `platform/`. So an EXR from `render.py` (1.0 = 1 nit) needs its exposure lowered about 300 times. The shader works in nits. The output is scaled by 1/80 on Windows (scRGB) and 1/300 on macOS (EDR).
- **YUV:** a `.yuv` file must be 3840×2160, 4:2:0, 10-bit values in 16-bit little-endian words, PQ, BT.2020.
- `Params` in `r_to_rgb.wgsl` and `ShaderParams` in `renderer.rs` must have the same fields in the same order. The same goes for `fit_uv` in the shader and `image_rect` in `renderer.rs`.

## Git

- Igor uses jj on his own computer. Git works too.
- Finished work goes to `main`, and it is live at once. Commit and push what you do.
- Write commit messages as one plain sentence about what changed. No "Co-Authored-By" line for an AI.
- Never rewrite pushed commits, and don't move or delete branches you didn't make.
- The repo is public: no email addresses, device names or other private details in files.
- Keep large renders (`.exr`, `.npy`) out of git. `room/room.blend` is the only large file here (48 MB).
- When a change makes this file wrong, fix it in the same commit.
