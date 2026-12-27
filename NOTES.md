# Notes on raw files

How `toexr` and `hdrview` turn camera raw files into HDR pictures, what we measured, and how to repeat it. The article [From photons to nits](https://ikatson.github.io/2026-03-exr-hdr-image-viewer/photons_to_nits/) explains merging with pictures.

## Merging a bracket

A bracket is several photos of one scene with different exposures. The code is in `src/raw/`. It merges the sensor values before it computes colors.

For each photo, it measures:

- **Black level:** from the covered pixels at the edge of the sensor, for each color.
- **Clip level:** clipped pixels pile up at one value at the top of the histogram. A photo without clipped pixels borrows the level from one that has them, because the level that the decoder states is often wrong.
- **Exposure compared with the next photo:** the median ratio of the pixels. EXIF is only the first guess, because cameras round shutter speeds and light can change. The program warns when the two differ by more than 0.5 stops.

Then it merges each 2×2 block of pixels:

- Longer exposures count more, because they have less noise. The weight is the square of the exposure.
- A photo fades out of a block when the block's brightest pixel goes from 80% to 95% of the clip level. All four pixels switch together, so no colored edges appear.
- A clipped pixel proves that the scene was at least that bright. If the merged value is below 75% of that level, something moved or light spread around an edge. The block then comes from the shortest photo that clipped there.
- Where even the shortest photo clips, the result is white and not tinted.

After that come demosaicing (Malvar-He-Cutler), the camera's color matrix, and rotation.

### A mistake to avoid

When you measure the exposure ratio, choose pixels only by their value in the brighter photo. If you also require a minimum in the darker one, noise decides which pixels pass, and the ratio comes out wrong. This matters once two photos are about 5 stops apart.

### Example

A 10-photo bracket from a Canon EOS T2i, 1/640 s to 30 s:

- The exposures cover 14.7 stops.
- The measured steps differ from EXIF by up to 0.17 stops.
- The merged picture has about 12.7 stops between its darkest 0.1% and its maximum.

`toexr` prints these numbers for every merge.

## Apple ProRAW

ProRAW files are already merged and demosaiced by the phone. The code is in `src/proraw/`:

1. Decode the tiles, which are lossless JPEG or JPEG XL, and make the values linear with the table in the file.
2. Apply the file's `BaselineExposure`, which sets 1.0 to SDR white, and convert the colors with the file's matrices.
3. Multiply by the file's gain map (`ProfileGainTableMap`), but only where it brightens. Elsewhere it squeezes highlights into SDR.
4. Apply the file's tone curve below 1.0. Values above 1.0 stay linear.

`--linear` skips steps 3 and 4.

### Why shadows need Apple's curve

Plain linear values looked hazy. A corner that looked black in the room was only about 44 times darker than the cabinet doors next to it. It stayed at about 2% of the doors' brightness in all four photos we checked, so a wrong black level is not the cause. Light scattered inside the lens would explain it, but we did not prove that. Apple's curve pushes these tones to almost black.

### How much highlight range the files hold

We compared eight photos of one dim kitchen with bright lamps, all from one iPhone. Other phones and scenes may differ.

| Photo | Largest value the file can hold (1.0 = SDR white) | Stops from median to peak |
|---|---|---|
| 12 MP, 0 EV, lossless JPEG | 59.9 | 9.5 |
| 12 MP, 0 EV, JPEG XL | 35.6 | 8.9 |
| 12 MP, −2 EV, lossless JPEG | 12.3 | 9.9 |
| 12 MP, −2 EV, JPEG XL | 12.5 | 9.7 |
| 48 MP, 0 EV, lossless JPEG | 2.3 | 6.3 |
| 48 MP, 0 EV, JPEG XL | 2.5 | 6.2 |
| 48 MP, −2 EV, lossless JPEG | 1.04 | 7.6 |
| 48 MP, −2 EV, JPEG XL | 1.07 | 7.6 |

- **For HDR, use 12 MP.** It kept about 3 stops more highlights than 48 MP at 0 EV, and about 2 at −2 EV. Perhaps the phone merges fewer exposures at 48 MP.
- **The compression made no clear difference** to the range.
- **Compare stops above the median**, not the largest value. At −2 EV the whole scene is stored darker.

### Practical points

- The phone brightens dark scenes like any automatic exposure. The kitchen looked right at −2.75 stops in `hdrview`.
- Some apps send a JPEG with a `.DNG` name. It opens as an ordinary SDR picture. Real 12 MP files were 10 to 15 MB, real 48 MP files 41 to 74 MB, and the JPEGs 3 to 5 MB.
- `AnalogBalance` in the file is not 1/1/1. Without it, white looks right but colors are wrong.
- JPEG XL tiles hold 10-bit values in a 16-bit picture. Scale them by the bit depth in the JPEG XL data, not by the DNG's `BitsPerSample`.

## Checking a change

The raw photos are not in the repo. With your own files:

1. Before the change, convert a bracket, a single raw file and a ProRAW file with `toexr`. Keep the EXR files.
2. Convert them again after the change, and compare the files byte by byte. The same pixels give the same file.
3. Open a raw file, and then its EXR made with `--float32`, in `hdrview`. The printed statistics must be the same.
