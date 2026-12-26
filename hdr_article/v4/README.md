# Sources of the HDR article (v4)

The article is `template.html`. `build.py` puts the pictures, videos and data into it. Run everything from this folder.

    python3 build.py ../../what_is_hdr.html                  # the article
    python3 build.py ../../what_is_hdr_banding.html banding.html   # the banding section on its own

## Render the room again

`scene.py` builds the whole room in code. It also saves a .blend file, which you can open to look around. The unit is nits: 1.0 = 1 nit.
On a Mac, `blender` is usually `/Applications/Blender.app/Contents/MacOS/Blender`. The script uses the graphics card if Blender finds one.

    blender -b -P scene.py -- 1600 192          # day: scene.exr, scene.npy, scene.blend, sun.json
    blender -b -P scene.py -- 1200 128 night    # night: night.exr, night.npy, night.blend

The two numbers are the width in pixels and the samples per pixel.
Without Blender, `pip install bpy` and use `python3 scene.py ...` instead. The published pictures were made that way, with bpy 5.3.1.

## Make the pictures from the renders

    python3 images.py     # needs scene.npy, numpy, pillow and ffmpeg: all pictures and one-frame HDR videos in the article
    python3 banding.py    # needs night.npy, numpy and pillow: the picture in the banding section

The renders (`.exr`, `.npy`, `.blend`) are large and can be made again, so they are not in the repo.
