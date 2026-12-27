//! hdrview: shows pictures and camera raw files on an HDR screen.

use std::path::PathBuf;

use anyhow::Result;
use clap::Parser;
use hdr_toolbox::input;
use winit::event_loop::{ControlFlow, EventLoop};

mod app;
mod blit;
mod display_hdr;
mod picker;
mod picture;
mod platform;
mod renderer;
mod stats;
mod text_overlay;
mod texture;

/// Show a picture on an HDR screen
#[derive(Parser)]
#[command(version)]
struct Args {
    /// A picture (EXR, PNG, ...), a camera raw file, or several raw files to merge. Wildcards allowed.
    #[arg(required = true)]
    inputs: Vec<PathBuf>,
}

fn main() -> Result<()> {
    env_logger::init();
    let args = Args::parse();
    let picture = picture::Picture::open(&input::expand_wildcards(&args.inputs)?)?;

    let event_loop = EventLoop::new()?;
    event_loop.set_control_flow(ControlFlow::Poll);
    event_loop.run_app(&mut app::App::new(picture))?;
    Ok(())
}
