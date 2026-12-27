//! Camera raw files with a Bayer mosaic (CR2, ...) -> linear Rec.709.
//!
//! One file is simply converted. Several files (an exposure bracket shot on a tripod) are merged
//! in the raw domain, before demosaicing:
//!
//! 1. [`frame`]: decode each file, measure its black level and clip point
//! 2. [`exposure`]: sort the frames and measure their exposure ratios
//! 3. [`merge`]: white-balanced, noise-weighted average of the unclipped frames, per 2x2 Bayer block
//! 4. [`color`]: neutral highlight clip
//! 5. [`demosaic`]: Bayer -> RGB
//! 6. [`color`]: camera RGB -> linear Rec.709
//!
//! Output scale: 1.0 = clip level of the middle exposure (of the file itself for a single one).

mod color;
mod demosaic;
mod exposure;
mod frame;
mod merge;

use crate::image::LinearImage;
use crate::input::RawOptions;
use crate::matrix::transform;
use anyhow::Result;
use frame::{ActiveArea, Bayer, Frame};
use std::path::PathBuf;

/// Converts one raw file, or merges several into one image.
pub fn convert(paths: &[PathBuf], options: &RawOptions) -> Result<LinearImage> {
    let mut frames = frame::load_all(paths)?;
    exposure::sort_darkest_first(&mut frames, options.exif_ratios)?;
    print_frames(&frames);

    // Exposures relative to the reference (middle) frame, whose clip level becomes 1.0.
    let k = exposure::relative_exposures(&frames, options.exif_ratios)?;
    let n = frames.len();
    let reference = &frames[n / 2];
    let rel: Vec<f32> = k.iter().map(|&v| (v / k[n / 2]) as f32).collect();
    let scale = 1.0 / (reference.sat.iter().take(3).cloned().fold(f32::MAX, f32::min) - reference.black[1]);
    if n > 1 {
        println!("  reference (1.0 = its clip level): {}, total span {:.1} EV", reference.name, (k[n - 1] / k[0]).log2());
    }

    let wb = color::white_balance(&reference.meta, options.wb.as_deref());
    let mut cfa = merge::merge(&frames, &rel, scale, wb);
    color::clip_highlights(&mut cfa, color::neutral_clip_level(&frames[0], scale, rel[0], wb));

    let area = ActiveArea::of(&frames[0].meta);
    let bayer = Bayer::of(&frames[0].meta);
    let (mut pixels, width, height) = if options.half {
        demosaic::bin_2x2(&cfa, area.width, area.height, &bayer)
    } else {
        (demosaic::malvar_he_cutler(&cfa, area.width, area.height, &bayer), area.width, area.height)
    };
    drop(cfa);

    transform(&mut pixels, &color::camera_to_rec709(&reference.meta)?);
    Ok(LinearImage { width, height, pixels }.oriented(reference.meta.orientation))
}

fn print_frames(frames: &[Frame]) {
    let m = &frames[0].meta;
    let area = ActiveArea::of(m);
    println!(
        "{} {} {}x{}, active area {}x{}, CFA {}",
        m.clean_make, m.clean_model, m.width, m.height, area.width, area.height, m.cfa.to_string()
    );
    for f in frames {
        let exif = f
            .exif
            .map(|e| format!("1/{:<6.4} f/{:<4.3} ISO {:<5}", 1.0 / e.time, e.f_number, e.iso))
            .unwrap_or("no EXIF".into());
        println!(
            "  {:<16} {}  black {:.1}/{:.1}/{:.1}  read noise {:.1} DN  clip {:.0}/{:.0}/{:.0}",
            f.name, exif, f.black[0], f.black[1], f.black[2], f.read_noise, f.sat[0], f.sat[1], f.sat[2]
        );
    }
}
