//! Apple ProRAW (iPhone DNG): camera RGB -> linear Rec.709, with Apple's shadows and unclipped
//! highlights. The phone has already merged and demosaiced these files. [`dng`] reads them.
//!
//! The phone's lens scatters some light from bright areas over the whole picture, so plain linear
//! values have hazy blacks. Apple's own rendering (described by tags in the DNG) hides that with:
//!
//! 1. a gain map: brightens shadows and squeezes highlights into SDR, differently in each region
//! 2. a tone curve: pulls the darkest tones down to black, and does very little near white
//!
//! We apply both, except that gains below 1 (the squeezing of highlights) are left out and the
//! curve ends at SDR white (1.0). Shadows then match Apple's picture and highlights stay linear.

pub mod dng;
mod ljpeg;

use crate::image::LinearImage;
use crate::matrix::{apply, invert, mul, transform, Matrix3};
use dng::{GainMap, LinearDng};
use rawloader::Orientation;
use rayon::prelude::*;

const BRADFORD: Matrix3 = [[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]];
const XYZ_TO_REC709: Matrix3 =
    [[3.2404542, -1.5371385, -0.4985314], [-0.969266, 1.8760108, 0.041556], [0.0556434, -0.2040259, 1.0572252]];
/// ProPhoto primaries (white D50): the space DNG tone curves are defined in.
const PROPHOTO_TO_XYZ: Matrix3 =
    [[0.7976749, 0.1351917, 0.0313534], [0.2880402, 0.7118741, 0.0000857], [0.0, 0.0, 0.82521]];
const D50: [f32; 3] = [0.96422, 1.0, 0.82521];
const D65: [f32; 3] = [0.95047, 1.0, 1.08883];

/// Converts a decoded ProRAW file, 1.0 = SDR white as the camera intended.
/// `plain` leaves out the gain map and the curve.
pub fn convert(mut dng: LinearDng, plain: bool) -> LinearImage {
    println!(
        "{} ProRAW {}x{}, {}, baseline exposure {:+.2} EV (largest value it can hold: {:.1})",
        dng.model, dng.width, dng.height, dng.compression, dng.baseline_exposure, 2f32.powf(dng.baseline_exposure)
    );
    if !plain && (dng.gain_map.is_none() || dng.tone_curve.is_none()) {
        println!("  warning: no gain map or tone curve in the file, shadows may look hazy");
    }
    let pixels = render(&mut dng, plain);
    LinearImage { width: dng.width, height: dng.height, pixels }.oriented(Orientation::from_u16(dng.orientation))
}

/// Turns the DNG's pixels into linear Rec.709.
fn render(dng: &mut LinearDng, plain: bool) -> Vec<[f32; 3]> {
    let mut img = std::mem::take(&mut dng.pixels);
    let exposure = 2f32.powf(dng.baseline_exposure);
    let to_prophoto = camera_to_prophoto(dng).map(|row| row.map(|v| v * exposure));
    let to_rec709 = mul(&mul(&XYZ_TO_REC709, &adaptation(D50, D65)), &PROPHOTO_TO_XYZ);
    if plain {
        transform(&mut img, &mul(&to_rec709, &to_prophoto));
        return img;
    }

    transform(&mut img, &to_prophoto);
    let (w, h) = (dng.width, dng.height);
    let curve = dng.tone_curve.as_deref();
    img.par_chunks_mut(w).enumerate().for_each(|(y, row)| {
        for (x, px) in row.iter_mut().enumerate() {
            let mut p = px.map(|v| v.max(0.0));
            if let Some(map) = &dng.gain_map {
                let gain = shadow_gain(map, (x as f64 + 0.5) / w as f64, (y as f64 + 0.5) / h as f64, p);
                p = p.map(|v| v * gain);
            }
            *px = curve.map_or(p, |c| apply_curve(c, p));
        }
    });
    transform(&mut img, &to_rec709);
    img
}

/// White-balanced: the as-shot neutral maps to white.
fn camera_to_prophoto(dng: &LinearDng) -> Matrix3 {
    let brightest = dng.as_shot_neutral.iter().cloned().fold(f32::MIN, f32::max);
    let neutral = dng.as_shot_neutral.map(|v| v / brightest);

    // The color matrix depends on the light's color temperature, which is found with the matrix: iterate.
    let mut temperature = 5000.0;
    let mut white = D50;
    let mut to_xyz = [[0.0; 3]; 3];
    for _ in 0..50 {
        // share of the illuminant A (2856 K) matrix against the D65 (6504 K) one, linear in 1/T
        let a = ((1.0 / temperature - 1.0 / 6504.0) / (1.0 / 2856.0 - 1.0 / 6504.0f32)).clamp(0.0, 1.0);
        let [warm, cool] = &dng.color_matrices;
        to_xyz = invert(&[0, 1, 2].map(|r| [0, 1, 2].map(|c| a * warm[r][c] + (1.0 - a) * cool[r][c])));
        white = apply(&to_xyz, neutral);
        let sum: f32 = white.iter().sum();
        let (x, y) = (white[0] / sum, white[1] / sum);
        let n = (x - 0.3320) / (0.1858 - y); // McCamy's formula
        temperature = (449.0 * n.powi(3) + 3525.0 * n.powi(2) + 6823.3 * n + 5520.33).clamp(1500.0, 50000.0);
    }
    let luminance = white[1];
    let to_d50 = adaptation(white.map(|v| v / luminance), D50).map(|row| row.map(|v| v / luminance));
    mul(&mul(&invert(&PROPHOTO_TO_XYZ), &to_d50), &to_xyz)
}

/// Bradford chromatic adaptation between two white points (XYZ).
fn adaptation(from: [f32; 3], to: [f32; 3]) -> Matrix3 {
    let (f, t) = (apply(&BRADFORD, from), apply(&BRADFORD, to));
    let mut scaled = BRADFORD;
    for i in 0..3 {
        scaled[i] = scaled[i].map(|v| v * t[i] / f[i]);
    }
    mul(&invert(&BRADFORD), &scaled)
}

/// The gain map's value for a pixel at (u, v), 0..1 across the image, but never below 1.
fn shadow_gain(map: &GainMap, u: f64, v: f64, p: [f32; 3]) -> f32 {
    let (min, max) = min_max(p);
    let w = &map.weights;
    let level = p[0] * w[0] + p[1] * w[1] + p[2] * w[2] + min * w[3] + max * w[4];

    let split = |pos: f64, n: usize| {
        let pos = pos.clamp(0.0, (n - 1) as f64);
        let i = (pos as usize).min(n.saturating_sub(2));
        (i, (i + 1).min(n - 1), (pos - i as f64) as f32)
    };
    let (r0, r1, fr) = split((v - map.origin[0]) / map.spacing[0], map.rows);
    let (c0, c1, fc) = split((u - map.origin[1]) / map.spacing[1], map.cols);
    let (k0, k1, fk) = split(level as f64 * map.points as f64, map.points);
    let mix = |a: f32, b: f32, t: f32| a + (b - a) * t;
    let cell = |r: usize, c: usize| {
        let curve = &map.gains[(r * map.cols + c) * map.points..][..map.points];
        mix(curve[k0].max(1.0), curve[k1].max(1.0), fk)
    };
    mix(mix(cell(r0, c0), cell(r0, c1), fc), mix(cell(r1, c0), cell(r1, c1), fc), fr)
}

/// Applies the curve the way DNG defines it, keeping the hue: to the largest and smallest channel,
/// with the middle one staying at the same relative position between them.
fn apply_curve(curve: &[[f32; 2]], p: [f32; 3]) -> [f32; 3] {
    let (min, max) = min_max(p);
    let (new_min, new_max) = (curve_at(curve, min), curve_at(curve, max));
    let slope = if max > min { (new_max - new_min) / (max - min) } else { 0.0 };
    p.map(|v| new_min + (v - min) * slope)
}

/// The curve covers 0..1; anything above stays as it is.
fn curve_at(curve: &[[f32; 2]], x: f32) -> f32 {
    if x >= 1.0 {
        return x;
    }
    let i = curve.partition_point(|p| p[0] <= x).clamp(1, curve.len() - 1);
    let ([x0, y0], [x1, y1]) = (curve[i - 1], curve[i]);
    y0 + (y1 - y0) * ((x - x0) / (x1 - x0)).clamp(0.0, 1.0)
}

fn min_max(p: [f32; 3]) -> (f32, f32) {
    (p[0].min(p[1]).min(p[2]), p[0].max(p[1]).max(p[2]))
}

#[cfg(test)]
mod tests {
    use super::*;

    const CURVE: [[f32; 2]; 3] = [[0.0, 0.0], [0.5, 0.2], [1.0, 1.0]];

    #[test]
    fn curve_darkens_shadows_and_leaves_highlights() {
        assert_eq!(curve_at(&CURVE, 0.0), 0.0);
        assert!((curve_at(&CURVE, 0.25) - 0.1).abs() < 1e-6);
        assert!((curve_at(&CURVE, 0.75) - 0.6).abs() < 1e-6);
        assert_eq!(curve_at(&CURVE, 40.0), 40.0);
        assert_eq!(apply_curve(&CURVE, [3.0, 2.0, 5.0]), [3.0, 2.0, 5.0]);
        assert_eq!(apply_curve(&CURVE, [0.5; 3]), [0.2; 3]);
    }

    #[test]
    fn gain_brightens_but_never_darkens() {
        let map = GainMap {
            rows: 1,
            cols: 2,
            points: 2,
            spacing: [1.0, 1.0],
            origin: [0.0, 0.0],
            weights: [0.0, 0.0, 0.0, 0.0, 0.5],
            gains: vec![2.0, 0.1, 4.0, 0.1],
        };
        assert_eq!(shadow_gain(&map, 0.0, 0.5, [0.0; 3]), 2.0);
        assert_eq!(shadow_gain(&map, 0.5, 0.5, [0.0; 3]), 3.0);
        assert_eq!(shadow_gain(&map, 0.5, 0.5, [9.0; 3]), 1.0);
    }

    #[test]
    fn neutral_becomes_white() {
        let m = [[1.3, -0.65, -0.23], [-0.46, 1.51, -0.03], [-0.04, 0.14, 0.64]];
        let mut dng = LinearDng {
            model: String::new(),
            width: 1,
            height: 1,
            pixels: vec![[0.5, 1.0, 0.8]],
            compression: "",
            orientation: 1,
            color_matrices: [m, m],
            as_shot_neutral: [0.5, 1.0, 0.8],
            baseline_exposure: 1.0,
            tone_curve: None,
            gain_map: None,
        };
        for v in render(&mut dng, true)[0] {
            assert!((v - 2.0).abs() < 2e-3, "{v}");
        }
    }
}
