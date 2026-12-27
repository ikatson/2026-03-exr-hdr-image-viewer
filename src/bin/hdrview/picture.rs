//! The picture to show, before it is on the graphics card.

use std::path::{Path, PathBuf};
#[cfg(not(target_os = "macos"))]
use std::thread;

use anyhow::{Context, Result, ensure};
#[cfg(target_os = "macos")]
use dispatch2::{DispatchQoS, DispatchQueue, GlobalQueueIdentifier};
use hdr_toolbox::input::{self, RawOptions};

use crate::stats::print_channel_stats;
use crate::texture::create_channel_view;

/// One color channel.
struct Plane {
    width: u32,
    height: u32,
    values: Vec<f32>,
}

/// R, G, B in linear light, or Y, Cb, Cr as the 10-bit codes of the file.
pub struct Picture {
    planes: [Plane; 3],
    pub is_yuv: bool,
}

impl Picture {
    /// Opens one file, or merges several raw files.
    pub fn open(paths: &[PathBuf]) -> Result<Self> {
        match paths {
            [path] if path.extension().is_some_and(|ext| ext == "yuv") => {
                Self::open_yuv(path, 3840, 2160)
            }
            _ => Self::open_rgb(paths),
        }
    }

    fn open_rgb(paths: &[PathBuf]) -> Result<Self> {
        let image = input::load(paths, &RawOptions::default())?;
        let planes = [0, 1, 2].map(|c| Plane {
            width: image.width as u32,
            height: image.height as u32,
            values: image.pixels.iter().map(|p| p[c]).collect(),
        });
        Ok(Self { planes, is_yuv: false })
    }

    /// Raw 4:2:0 video frame: 10-bit values in 16-bit little-endian words, Y then Cb then Cr.
    fn open_yuv(path: &Path, width: u32, height: u32) -> Result<Self> {
        let data = std::fs::read(path).with_context(|| format!("reading {}", path.display()))?;
        let luma = (width * height) as usize;
        let chroma = luma / 4;
        ensure!(
            data.len() == 2 * (luma + 2 * chroma),
            "{} is not a {width}x{height} 4:2:0 picture with 16 bits per value",
            path.display()
        );

        let (y, cb_cr) = data.as_chunks::<2>().0.split_at(luma);
        let (cb, cr) = cb_cr.split_at(chroma);
        let plane = |width, height, words: &[[u8; 2]]| Plane {
            width,
            height,
            values: words.iter().map(|w| u16::from_le_bytes(*w) as f32).collect(),
        };
        let planes = [
            plane(width, height, y),
            plane(width / 2, height / 2, cb),
            plane(width / 2, height / 2, cr),
        ];
        Ok(Self { planes, is_yuv: true })
    }

    /// Width and height in pixels.
    pub fn size(&self) -> [u32; 2] {
        [self.planes[0].width, self.planes[0].height]
    }

    /// Uploads the channels, and prints their statistics in the background.
    pub fn upload(self, device: &wgpu::Device, queue: &wgpu::Queue) -> [wgpu::TextureView; 3] {
        let views = self.planes.each_ref().map(|p| {
            create_channel_view(device, queue, "image-channel", p.width, p.height, &p.values)
        });
        let [r, g, b] = self.planes.map(|p| p.values);
        spawn_channel_stats_thread(r, g, b);
        views
    }
}

fn spawn_channel_stats_thread(channel_r: Vec<f32>, channel_g: Vec<f32>, channel_b: Vec<f32>) {
    #[cfg(target_os = "macos")]
    {
        let queue = DispatchQueue::global_queue(GlobalQueueIdentifier::QualityOfService(
            DispatchQoS::Background,
        ));
        queue.exec_async(move || {
            print_channel_stats("R/Y", &channel_r);
            print_channel_stats("G/Cb", &channel_g);
            print_channel_stats("B/Cr", &channel_b);
        });
    }

    #[cfg(not(target_os = "macos"))]
    thread::spawn(move || {
        print_channel_stats("R", &channel_r);
        print_channel_stats("G", &channel_g);
        print_channel_stats("B", &channel_b);
    });
}
