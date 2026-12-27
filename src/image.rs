//! The picture type that everything else reads or produces.

use rawloader::Orientation;
use rayon::prelude::*;

/// An RGB picture in linear light with Rec.709 primaries. Values can go above 1.0.
pub struct LinearImage {
    pub width: usize,
    pub height: usize,
    /// Row by row, from the top left.
    pub pixels: Vec<[f32; 3]>,
}

impl LinearImage {
    /// Makes the picture brighter or darker by `ev` stops.
    pub fn expose(&mut self, ev: f32) {
        let gain = 2f32.powf(ev);
        self.pixels.par_iter_mut().flatten().for_each(|v| *v *= gain);
    }

    /// Rotates or flips the picture as the camera's orientation tag says.
    pub fn oriented(self, o: Orientation) -> LinearImage {
        let (w, h) = (self.width, self.height);
        if matches!(o, Orientation::Normal | Orientation::Unknown) {
            return self;
        }
        let swaps_axes = matches!(o, Orientation::Rotate90 | Orientation::Rotate270 | Orientation::Transpose | Orientation::Transverse);
        let (nw, nh) = if swaps_axes { (h, w) } else { (w, h) };

        // where each output pixel (x, y) comes from in the input
        let source = |x: usize, y: usize| -> (usize, usize) {
            match o {
                Orientation::HorizontalFlip => (w - 1 - x, y),
                Orientation::Rotate180 => (w - 1 - x, h - 1 - y),
                Orientation::VerticalFlip => (x, h - 1 - y),
                Orientation::Transpose => (y, x),
                Orientation::Rotate90 => (y, h - 1 - x),
                Orientation::Transverse => (w - 1 - y, h - 1 - x),
                Orientation::Rotate270 => (w - 1 - y, x),
                _ => (x, y),
            }
        };

        let mut out = vec![[0f32; 3]; nw * nh];
        out.par_chunks_mut(nw).enumerate().for_each(|(y, row)| {
            for (x, px) in row.iter_mut().enumerate() {
                let (sx, sy) = source(x, y);
                *px = self.pixels[sy * w + sx];
            }
        });
        LinearImage { width: nw, height: nh, pixels: out }
    }

    /// Prints how the luminance is distributed.
    pub fn print_stats(&self) {
        let mut lum: Vec<f32> = self
            .pixels
            .iter()
            .step_by(7)
            .map(|p| 0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2])
            .filter(|v| *v > 0.0)
            .collect();
        if lum.len() <= 100 {
            return;
        }
        lum.sort_unstable_by(|a, b| a.total_cmp(b));
        let q = |p: f64| lum[((lum.len() - 1) as f64 * p) as usize];
        println!(
            "  luminance p0.1={:.4e} median={:.4} p99={:.4} max={:.4} (~{:.1} stops p0.1..max)",
            q(0.001), q(0.5), q(0.99), q(1.0), (q(1.0) / q(0.001)).log2()
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rotates_clockwise() {
        // 1 2 3        4 1
        // 4 5 6   ->   5 2
        //              6 3
        let pixels = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0].map(|v| [v; 3]).to_vec();
        let turned = LinearImage { width: 3, height: 2, pixels }.oriented(Orientation::Rotate90);
        assert_eq!((turned.width, turned.height), (2, 3));
        assert_eq!(turned.pixels, [4.0, 1.0, 5.0, 2.0, 6.0, 3.0].map(|v| [v; 3]));
    }
}
