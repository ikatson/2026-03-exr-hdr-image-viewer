//! Ordinary pictures (EXR, PNG, JPEG, ...) -> linear light.

use crate::image::LinearImage;
use anyhow::{Context, Result};
use image::metadata::CicpTransferCharacteristics;
use image::{ImageFormat, ImageReader};
use std::path::Path;

/// The file's format, if it is an ordinary picture and not camera raw.
pub fn format(path: &Path) -> Result<Option<ImageFormat>> {
    let reader = ImageReader::open(path).and_then(ImageReader::with_guessed_format);
    let format = reader.with_context(|| format!("reading {}", path.display()))?.format();
    // Most raw formats are TIFF files inside, so for TIFF the name decides.
    Ok(format.filter(|f| *f != ImageFormat::Tiff || ImageFormat::from_path(path).is_ok()))
}

/// Loads a picture. Values that are not linear in the file are taken as sRGB.
pub fn load(path: &Path, format: ImageFormat) -> Result<LinearImage> {
    let mut reader = ImageReader::open(path)?;
    reader.set_format(format);
    let rgb = reader.decode().with_context(|| format!("decoding {}", path.display()))?.into_rgb32f();

    let is_linear = format == ImageFormat::OpenExr || rgb.color_space().transfer == CicpTransferCharacteristics::Linear;
    let to_linear = if is_linear { |v| v } else { srgb_to_linear };
    let (width, height) = (rgb.width() as usize, rgb.height() as usize);
    let pixels = rgb.as_chunks::<3>().0.iter().map(|p| p.map(to_linear)).collect();
    Ok(LinearImage { width, height, pixels })
}

/// sRGB transfer function (IEC 61966-2-1), encoded -> linear.
fn srgb_to_linear(v: f32) -> f32 {
    if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
}
