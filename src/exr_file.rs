//! Writing OpenEXR files.

use crate::image::LinearImage;
use anyhow::{Context, Result};
use exr::meta::attribute::Chromaticities;
use exr::prelude::{f16, Encoding, Image, IntoSample, Layer, LayerAttributes, SpecificChannels, Vec2, WritableImage};
use std::path::Path;

/// Above this, half floats lose the value.
const HALF_MAX: f32 = 65000.0;

/// Writes a ZIP-compressed EXR with Rec.709 chromaticities, in half floats or 32-bit floats.
pub fn write(path: &Path, img: &LinearImage, float32: bool) -> Result<()> {
    if float32 {
        write_samples(path, img, |v| v)
    } else {
        if img.pixels.iter().flatten().any(|v| v.abs() > HALF_MAX) {
            println!("  warning: values exceed half-float range, use --float32 or a lower --ev");
        }
        write_samples(path, img, f16::from_f32)
    }
    .with_context(|| format!("writing {}", path.display()))
}

fn write_samples<T: IntoSample + Sync>(path: &Path, img: &LinearImage, sample: impl Fn(f32) -> T + Sync) -> exr::error::UnitResult {
    let channels = SpecificChannels::rgb(|p: Vec2<usize>| {
        let [r, g, b] = img.pixels[p.y() * img.width + p.x()];
        (sample(r), sample(g), sample(b))
    });
    let size = Vec2(img.width, img.height);
    let mut image = Image::from_layer(Layer::new(size, LayerAttributes::default(), Encoding::SMALL_LOSSLESS, channels));
    image.attributes.chromaticities = Some(Chromaticities {
        red: Vec2(0.64, 0.33),
        green: Vec2(0.30, 0.60),
        blue: Vec2(0.15, 0.06),
        white: Vec2(0.3127, 0.3290),
    });
    image.write().to_file(path)
}
