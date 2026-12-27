# Sources of the HDR article (v4)

The article is `template.html`. `build.py` puts everything else into it. Run everything from this folder.

    python3 build.py ../../what_is_hdr.html

- `engine.html` draws every picture of the room, in the article and in the playground. It also holds the screen setup and the switch between Simulated and Real HDR.
- `playground.html` is the section "Playground".
- `data.html` holds the pictures and the encoder. It comes last, so that the text shows first.

## Tone mapping

Tone map is Reinhard's curve, `x / (1 + x/P)`, on red, green and blue one by one. That fades bright colors to white but also shifts hues: the sunlit floor turns from orange to yellow. So `render()` keeps the lightness and chroma of the result and puts back the hue from before the curve, in Oklab. Using the curve on brightness only also keeps hues, but it leaves yellow patches around the sun. Clip has no such step, except in the exposure figure of the section "Real light has almost no limit", which sets `hue: true`.

## Real HDR

The page shows real HDR as videos of one frame, which it makes itself. On Windows, Chrome multiplies HDR canvases and HDR pictures by the system's SDR brightness, but not HDR videos.
Measured on Windows 11 with SDR white at 480 nits: videos came out within 1% of the nits in the file, from 50 to 10,000. A WebGPU canvas and a PQ PNG came out 2.36 times too bright.

- `encoder/onevideo.c` turns nits into one 10-bit AV1 frame with [libaom](https://aomedia.googlesource.com/aom/) (BSD license, see `encoder/LICENSE.libaom` and `encoder/PATENTS.libaom`).
- `encoder/worker.js` puts the frame into an MP4 file. The file states the brightest light in the picture, so a browser that tone maps leaves it alone if the screen can show it. On Windows the file always states 203 nits, because Chrome there tone maps some videos and not others, which flickers.
- `sh encoder/build.sh` builds `encoder.js` and `encoder.wasm.gz` again. It needs Emscripten.

Where AV1 videos don't play, the page uses WebGPU. Add `?hdr=webgpu` to the address to test that.

Every push to `main` publishes the article at <https://ikatson.github.io/2026-03-exr-hdr-image-viewer/>.

## Open the room in Blender

Open `room/room.blend` in Blender 5.1 or newer. Everything is inside that one file: models, materials, the photo of the bay and the lights.
It opens on a live render through the camera. If that is slow on your computer, choose Material Preview at the top right of the 3D view.

- **Day and night** are two scenes in the same file. Switch between them at the top right of the window. They share the room, so a change to the furniture shows up in both.
- **Walk around**: press N, open the View tab, turn on Lock Camera to View.
- **Render**: press F12. Save as OpenEXR to keep the full range. In that file, 1.0 = 1000 nits.
- **Look into the shadows or the sky**: change Render, Color Management, Exposure. This changes only the view, not the EXR.

## Render the pictures

On a Mac, `blender` is usually `/Applications/Blender.app/Contents/MacOS/Blender`. The script uses the graphics card if Blender finds one.

    blender -b room/room.blend -P room/render.py -- day 1920 512      # scene.exr, scene.npy, sun.json
    blender -b room/room.blend -P room/render.py -- night 1200 512    # night.exr, night.npy
    python3 playground.py # needs scene.npy, night.npy, numpy and pillow: the full range of both pictures

The two numbers are the width in pixels and the samples per pixel. In these EXR files, 1.0 = 1 nit.
The renders (`.exr`, `.npy`) are large and can be made again, so they are not in the repo.

## Build room.blend from scratch

You need this only to change how the file is put together.

    python3 room/get_assets.py                  # downloads the models and materials, about 200 MB
    blender -b -P room/build_room.py            # writes room/room.blend; Blender's Python needs pillow

The models, materials and panoramas are from [Poly Haven](https://polyhaven.com), public domain (CC0). The room, windows, curtains, desk, monitor, lamps and lighting are built in `build_room.py`.
