//! Single-channel image textures with a full mip chain, for filtered (trilinear) sampling.
//!
//! The mips are built on the CPU with a box filter. The input is linear light (or YUV codes),
//! so averaging pixel values is the physically right way to shrink it: a mip pixel is the mean
//! radiance of the pixels it covers.

use half::f16;
use wgpu::util::DeviceExt;

/// Number of mip levels down to 1x1.
fn mip_level_count(width: u32, height: u32) -> u32 {
    32 - width.max(height).max(1).leading_zeros()
}

/// Halves an image with a box filter. Odd sizes are handled by letting the output pixels cover
/// 2 or 3 source pixels, so no source pixel is dropped.
fn downsample(src: &[f32], w: usize, h: usize) -> (Vec<f32>, usize, usize) {
    let nw = (w / 2).max(1);
    let nh = (h / 2).max(1);
    let mut dst = Vec::with_capacity(nw * nh);
    for y in 0..nh {
        let (y0, y1) = (y * h / nh, ((y + 1) * h / nh).max(y * h / nh + 1));
        for x in 0..nw {
            let (x0, x1) = (x * w / nw, ((x + 1) * w / nw).max(x * w / nw + 1));
            let mut sum = 0f64;
            for row in src[y0 * w..y1 * w].chunks_exact(w) {
                sum += row[x0..x1].iter().map(|&v| v as f64).sum::<f64>();
            }
            dst.push((sum / ((y1 - y0) * (x1 - x0)) as f64) as f32);
        }
    }
    (dst, nw, nh)
}

/// Uploads one channel with all its mips. Uses R32Float when the device can filter it
/// (`Features::FLOAT32_FILTERABLE`), otherwise R16Float, which is always filterable.
pub fn create_channel_view(
    device: &wgpu::Device,
    queue: &wgpu::Queue,
    label: &str,
    width: u32,
    height: u32,
    values: &[f32],
) -> wgpu::TextureView {
    let levels = mip_level_count(width, height);
    let mut all = values.to_vec();
    let (mut level, mut w, mut h) = (values.to_vec(), width as usize, height as usize);
    for _ in 1..levels {
        (level, w, h) = downsample(&level, w, h);
        all.extend_from_slice(&level);
    }

    let f32_filterable = device.features().contains(wgpu::Features::FLOAT32_FILTERABLE);
    let (format, bytes): (_, Vec<u8>) = if f32_filterable {
        (wgpu::TextureFormat::R32Float, all.iter().flat_map(|v| v.to_ne_bytes()).collect())
    } else {
        (
            wgpu::TextureFormat::R16Float,
            all.iter().flat_map(|&v| f16::from_f32(v).to_ne_bytes()).collect(),
        )
    };

    let texture = device.create_texture_with_data(
        queue,
        &wgpu::TextureDescriptor {
            label: Some(label),
            size: wgpu::Extent3d { width, height, depth_or_array_layers: 1 },
            mip_level_count: levels,
            sample_count: 1,
            dimension: wgpu::TextureDimension::D2,
            format,
            usage: wgpu::TextureUsages::TEXTURE_BINDING,
            view_formats: &[],
        },
        wgpu::wgt::TextureDataOrder::LayerMajor,
        &bytes,
    );
    texture.create_view(&wgpu::TextureViewDescriptor { label: Some(label), ..Default::default() })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mip_counts() {
        assert_eq!(mip_level_count(1, 1), 1);
        assert_eq!(mip_level_count(2, 1), 2);
        assert_eq!(mip_level_count(5196, 3462), 13);
    }

    #[test]
    fn downsample_preserves_mean_on_odd_sizes() {
        let (w, h) = (5, 3);
        let src: Vec<f32> = (0..w * h).map(|i| i as f32).collect();
        let (dst, nw, nh) = downsample(&src, w, h);
        assert_eq!((nw, nh), (2, 1));
        let mean_src = src.iter().sum::<f32>() / src.len() as f32;
        // columns 0..2 and 2..5, rows 0..3: equal-area halves, so the means average to the source mean
        let mean_dst = (dst[0] * 2.0 + dst[1] * 3.0) / 5.0;
        assert!((mean_src - mean_dst).abs() < 1e-5);
    }
}
