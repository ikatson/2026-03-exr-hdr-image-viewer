//! toexr: camera raw files or ordinary pictures -> linear OpenEXR.

use anyhow::{ensure, Result};
use clap::Parser;
use hdr_toolbox::exr_file;
use hdr_toolbox::input::{self, RawOptions};
use std::path::{Path, PathBuf};
use std::time::Instant;

/// Convert a raw file or a picture to linear EXR, or merge an exposure bracket into one HDR EXR
#[derive(Parser)]
#[command(version)]
struct Args {
    /// Raw files (CR2, ProRAW DNG, ...) or a picture (PNG, JPEG, ...). Several raw files are merged. Wildcards allowed.
    #[arg(required = true)]
    inputs: Vec<PathBuf>,
    /// Output EXR. Default: next to the first input, e.g. IMG_9200.exr or IMG_9200-9209.exr
    #[arg(short, long)]
    output: Option<PathBuf>,
    /// Exposure shift in stops applied to the output
    #[arg(long, default_value_t = 0.0, allow_hyphen_values = true)]
    ev: f32,
    /// Write 32-bit float instead of half float
    #[arg(long)]
    float32: bool,
    #[command(flatten)]
    raw: RawOptions,
}

fn main() -> Result<()> {
    let args = Args::parse();
    let started = Instant::now();
    let inputs = input::expand_wildcards(&args.inputs)?;
    let output = args.output.unwrap_or_else(|| default_output(&inputs));
    ensure!(!inputs.contains(&output), "this would overwrite {}, choose another name with -o", output.display());

    let mut image = input::load(&inputs, &args.raw)?;
    if args.ev != 0.0 {
        image.expose(args.ev);
    }
    image.print_stats();
    exr_file::write(&output, &image, args.float32)?;
    println!(
        "wrote {} ({}x{}, {}, linear Rec.709) in {:.1}s",
        output.display(),
        image.width,
        image.height,
        if args.float32 { "float32" } else { "half" },
        started.elapsed().as_secs_f32()
    );
    Ok(())
}

/// `IMG_9205.CR2` -> `IMG_9205.exr`; `IMG_9200.CR2 .. IMG_9209.CR2` -> `IMG_9200-9209.exr`.
fn default_output(inputs: &[PathBuf]) -> PathBuf {
    let stem = |p: &Path| p.file_stem().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
    let first = stem(&inputs[0]);
    let name = if inputs.len() == 1 {
        first
    } else {
        let last = stem(&inputs[inputs.len() - 1]);
        let (first_prefix, _) = split_trailing_digits(&first);
        let (last_prefix, last_digits) = split_trailing_digits(&last);
        if first_prefix == last_prefix && !last_digits.is_empty() {
            format!("{first}-{last_digits}")
        } else {
            format!("{first}-{last}")
        }
    };
    inputs[0].with_file_name(format!("{name}.exr"))
}

fn split_trailing_digits(s: &str) -> (&str, &str) {
    let digits = s.chars().rev().take_while(|c| c.is_ascii_digit()).count();
    s.split_at(s.len() - digits)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn output_names() {
        let name = |inputs: &[&str]| default_output(&inputs.iter().map(PathBuf::from).collect::<Vec<_>>());
        assert_eq!(name(&["a/IMG_9205.CR2"]), Path::new("a/IMG_9205.exr"));
        assert_eq!(name(&["IMG_9200.CR2", "IMG_9201.CR2", "IMG_9209.CR2"]), Path::new("IMG_9200-9209.exr"));
        assert_eq!(name(&["dark.CR2", "bright.CR2"]), Path::new("dark-bright.exr"));
    }
}
