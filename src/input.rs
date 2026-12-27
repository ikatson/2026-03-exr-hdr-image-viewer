//! Opening any supported input: the one place that decides how to read a file.

use crate::image::LinearImage;
use crate::{picture, proraw, raw};
use anyhow::{bail, ensure, Context, Result};
use std::path::PathBuf;

/// Choices that only make sense for camera raw files.
#[derive(clap::Args, Default)]
pub struct RawOptions {
    /// Half-size output: average each 2x2 Bayer block instead of demosaicing
    #[arg(long)]
    pub half: bool,
    /// White balance multipliers instead of the camera's as-shot ones
    #[arg(long, num_args = 3, value_names = ["R", "G", "B"])]
    pub wb: Option<Vec<f32>>,
    /// Use EXIF exposure ratios instead of measuring them from the images
    #[arg(long)]
    pub exif_ratios: bool,
    /// ProRAW only: leave out Apple's shadow gain and tone curve, keep plain linear values
    #[arg(long)]
    pub linear: bool,
}

/// Opens one picture or raw file, or merges several raw files (an exposure bracket).
pub fn load(paths: &[PathBuf], options: &RawOptions) -> Result<LinearImage> {
    let bayer_only = options.half || options.wb.is_some();
    for path in paths {
        let name = path.display();
        if let Some(format) = picture::format(path)? {
            ensure!(paths.len() == 1, "{name} is not a raw file, only raw files can be merged");
            ensure!(!bayer_only, "--half and --wb work only with raw files, and {name} is not one");
            return picture::load(path, format);
        }
        if let Some(dng) = proraw::dng::load(path)? {
            ensure!(paths.len() == 1, "{name} is ProRAW, which the phone has already merged: open it alone");
            ensure!(!bayer_only, "--half and --wb don't work with ProRAW files");
            return Ok(proraw::convert(dng, options.linear));
        }
    }
    raw::convert(paths, options)
}

/// Expands wildcards, because Windows shells leave that to the program.
pub fn expand_wildcards(paths: &[PathBuf]) -> Result<Vec<PathBuf>> {
    let mut files = Vec::new();
    for path in paths {
        let pattern = path.to_string_lossy();
        // A file can have brackets in its name.
        if !pattern.contains(['*', '?', '[']) || path.exists() {
            files.push(path.clone());
            continue;
        }
        let mut matches: Vec<PathBuf> =
            glob::glob(&pattern).with_context(|| format!("bad pattern {pattern}"))?.filter_map(|r| r.ok()).collect();
        if matches.is_empty() {
            bail!("no files match {pattern}");
        }
        matches.sort();
        files.extend(matches);
    }
    Ok(files)
}
