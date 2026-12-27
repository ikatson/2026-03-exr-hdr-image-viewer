# HDR toolbox

Tools and articles for understanding HDR pictures. This repo has:

- **`hdrview`**, a viewer that shows pictures and camera raw files on an HDR screen
- **`toexr`**, a converter from camera raw files and ordinary pictures to linear OpenEXR
- **[What is HDR?](https://ikatson.github.io/2026-03-exr-hdr-image-viewer/)**, an interactive article
- **[From photons to nits](https://ikatson.github.io/2026-03-exr-hdr-image-viewer/photons_to_nits/)**, an article that follows one photo from the camera sensor to an HDR TV

Both programs can merge several photos with different exposures into one HDR picture.

## Install

You need [Rust](https://rustup.rs).

```sh
git clone https://github.com/ikatson/2026-03-exr-hdr-image-viewer
cd 2026-03-exr-hdr-image-viewer
cargo install --path .
```

`hdrview` works on macOS and Windows. On Linux, install only the converter: `cargo install --path . --bin toexr`.

## View pictures: `hdrview`

```sh
hdrview picture.exr
hdrview IMG_9205.CR2           # a raw file
hdrview IMG_920*.CR2           # several raw files, merged into one HDR picture
```

| Key | What it does |
|---|---|
| `[` `]` | Lower or raise the exposure |
| `T`, `Shift+T` | Next or previous tone mapping |
| `-` `=` | Lower or raise the peak brightness that tone mapping aims for |
| `0` | Use the peak brightness that the system reports |
| `B`, `Shift+B` | Raise or lower the black level |
| `N` | Set the black level to 0 |
| `F` | Full screen |
| Click | Show the values of the pixel under the mouse |

The value 1.0 in a picture is shown as 300 nits before you change the exposure.

## Convert to EXR: `toexr`

```sh
toexr IMG_9205.CR2                  # writes IMG_9205.exr next to it
toexr IMG_920*.CR2                  # merges the photos into IMG_9200-9209.exr
toexr IMG_3644.DNG --ev -2.75       # iPhone ProRAW, 2.75 stops darker
toexr picture.png -o linear.exr
```

| Option | What it does |
|---|---|
| `-o`, `--output` | Name of the EXR file |
| `--ev` | Makes the picture brighter or darker, in stops |
| `--float32` | Writes 32-bit floats. The default is 16-bit half floats. |
| `--half` | Raw only: half the width and height, without demosaicing |
| `--wb R G B` | Raw only: your own white balance |
| `--exif-ratios` | Merging only: takes the exposure differences from EXIF and does not measure them |
| `--linear` | ProRAW only: leaves out Apple's shadow brightening and tone curve |

The EXR has linear light values with Rec.709 primaries. What 1.0 means depends on the input:

- **One raw file:** the level where the photo clips.
- **Merged raw files:** the clip level of the middle exposure. Brighter areas go above 1.0.
- **ProRAW:** SDR white, as the phone intended. Highlights go above 1.0.

## Supported files

| Files | Notes |
|---|---|
| Camera raw: CR2 and others that [rawloader](https://crates.io/crates/rawloader) reads | One file, or several to merge. CR3 does not work. |
| Apple ProRAW (`.DNG` from an iPhone) | One file at a time, because the phone has already merged its exposures |
| EXR, PNG, JPEG, TIFF and others that [image](https://crates.io/crates/image) reads | Taken as Rec.709 or sRGB colors |
| `.yuv` | `hdrview` only: 3840×2160, 4:2:0, 10-bit PQ, BT.2020 |

## Photos for merging

- Use a tripod. The programs do not align the photos.
- Keep the scene still. Things that move can show up twice.
- Change only the shutter speed between photos.

[NOTES.md](NOTES.md) explains how merging and ProRAW work, and what we measured.

## License

The Rust code is under the [MIT](LICENSE-MIT) or [Apache 2.0](LICENSE-APACHE) license, whichever you prefer. The articles and their pictures are not covered. The article's video encoder has [its own license](hdr_article/v4/encoder/LICENSE.libaom).
