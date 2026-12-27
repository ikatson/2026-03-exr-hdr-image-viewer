//! Tools for HDR pictures: read camera raw files and ordinary pictures into linear light, merge
//! exposure brackets, and write OpenEXR. Two programs use it, both in `src/bin/`:
//!
//! - `toexr` converts files to EXR
//! - `hdrview` shows them on an HDR screen
//!
//! [`input::load`] opens any supported file and returns an [`image::LinearImage`].

pub mod exr_file;
pub mod image;
pub mod input;
mod matrix;
mod picture;
mod proraw;
mod raw;
