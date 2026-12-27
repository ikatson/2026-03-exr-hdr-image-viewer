//! Reading "linear" DNGs (already demosaiced, three values per pixel), which rawloader doesn't
//! decode: Apple ProRAW. Tiles are lossless JPEG or JPEG XL.

use super::ljpeg;
use anyhow::{anyhow, bail, ensure, Context, Result};
use jxl_oxide::JxlImage;
use rayon::prelude::*;
use std::collections::HashMap;
use std::path::Path;

const IMAGE_WIDTH: u16 = 256;
const IMAGE_HEIGHT: u16 = 257;
const BITS_PER_SAMPLE: u16 = 258;
const COMPRESSION: u16 = 259;
const PHOTOMETRIC: u16 = 262;
const MODEL: u16 = 272;
const ORIENTATION: u16 = 274;
const TILE_WIDTH: u16 = 322;
const TILE_HEIGHT: u16 = 323;
const TILE_OFFSETS: u16 = 324;
const TILE_BYTE_COUNTS: u16 = 325;
const SUB_IFDS: u16 = 330;
const DNG_VERSION: u16 = 50706;
const LINEARIZATION_TABLE: u16 = 50712;
const BLACK_LEVEL: u16 = 50714;
const WHITE_LEVEL: u16 = 50717;
const COLOR_MATRIX_1: u16 = 50721;
const COLOR_MATRIX_2: u16 = 50722;
const ANALOG_BALANCE: u16 = 50727;
const AS_SHOT_NEUTRAL: u16 = 50728;
const BASELINE_EXPOSURE: u16 = 50730;
const PROFILE_TONE_CURVE: u16 = 50940;
const PROFILE_GAIN_TABLE_MAP: u16 = 52525;

const LINEAR_RAW: f64 = 34892.0;
const LOSSLESS_JPEG: f64 = 7.0;
const JPEG_XL: f64 = 52546.0;

/// A decoded linear DNG and the metadata needed to render it.
pub struct LinearDng {
    pub model: String,
    pub width: usize,
    pub height: usize,
    /// Linear camera RGB, 1.0 = the file's white level.
    pub pixels: Vec<[f32; 3]>,
    pub compression: &'static str,
    pub orientation: u16,
    /// XYZ -> camera for illuminant A and for D65.
    pub color_matrices: [[[f32; 3]; 3]; 2],
    pub as_shot_neutral: [f32; 3],
    /// Stops to add so that 1.0 = SDR white as the camera intended.
    pub baseline_exposure: f32,
    pub tone_curve: Option<Vec<[f32; 2]>>,
    pub gain_map: Option<GainMap>,
}

/// The DNG's ProfileGainTableMap: a coarse grid over the image, each cell holding a gain curve.
pub struct GainMap {
    pub rows: usize,
    pub cols: usize,
    /// Entries in each cell's gain curve.
    pub points: usize,
    pub spacing: [f64; 2],
    pub origin: [f64; 2],
    /// Weights of R, G, B, min, max that give the position in the gain curve (0..1).
    pub weights: [f32; 5],
    pub gains: Vec<f32>,
}

/// Loads a linear DNG. `None` if the file is something else.
pub fn load(path: &Path) -> Result<Option<LinearDng>> {
    let data = std::fs::read(path).with_context(|| format!("reading {}", path.display()))?;
    let Some((tiff, main, raw)) = find_linear_raw(&data) else { return Ok(None) };
    decode(&tiff, &main, &raw).with_context(|| format!("decoding {}", path.display())).map(Some)
}

fn find_linear_raw(data: &[u8]) -> Option<(Tiff<'_>, Ifd<'_>, Ifd<'_>)> {
    let tiff = Tiff::new(data)?;
    let main = tiff.ifd(tiff.u32(4)? as usize)?;
    main.get(&DNG_VERSION)?;
    let raw = tiff
        .numbers(main.get(&SUB_IFDS)?)?
        .into_iter()
        .filter_map(|offset| tiff.ifd(offset as usize))
        .find(|ifd| tiff.number(ifd, PHOTOMETRIC) == Some(LINEAR_RAW))?;
    Some((tiff, main, raw))
}

fn decode(tiff: &Tiff, main: &Ifd, raw: &Ifd) -> Result<LinearDng> {
    let size = |tag| tiff.number(raw, tag).map(|v| v as usize).ok_or_else(|| anyhow!("tag {tag} is missing"));
    let (width, height) = (size(IMAGE_WIDTH)?, size(IMAGE_HEIGHT)?);
    let (tile_w, tile_h) = (size(TILE_WIDTH)?, size(TILE_HEIGHT)?);
    ensure!(width > 0 && height > 0 && tile_w > 0 && tile_h > 0, "empty image");
    ensure!(width.max(height).max(tile_w).max(tile_h) <= 65535, "unreasonable image size");
    let bits = size(BITS_PER_SAMPLE)?;
    ensure!((8..=16).contains(&bits), "{bits} bits per sample is not supported");

    let list = |ifd: &Ifd, tag| ifd.get(&tag).and_then(|e| tiff.numbers(e));
    let offsets = list(raw, TILE_OFFSETS).context("no tile offsets")?;
    let lengths = list(raw, TILE_BYTE_COUNTS).context("no tile sizes")?;
    let tiles_per_row = width.div_ceil(tile_w);
    ensure!(
        offsets.len() == tiles_per_row * height.div_ceil(tile_h) && lengths.len() == offsets.len(),
        "unexpected number of tiles"
    );
    let compression = match tiff.number(raw, COMPRESSION) {
        Some(LOSSLESS_JPEG) => "lossless JPEG",
        Some(JPEG_XL) => "JPEG XL",
        c => bail!("compression {c:?} is not supported"),
    };

    // stored code -> linear 0..1
    let black = list(raw, BLACK_LEVEL).and_then(|v| v.first().copied()).unwrap_or(0.0) as f32;
    let white = list(raw, WHITE_LEVEL).and_then(|v| v.first().copied()).unwrap_or(((1u32 << bits) - 1) as f64) as f32;
    ensure!(white > black, "bad black/white level");
    let table: Vec<f32> = match list(raw, LINEARIZATION_TABLE) {
        Some(t) if !t.is_empty() => t.iter().map(|&v| v as f32).collect(),
        _ => (0..1u32 << bits).map(|v| v as f32).collect(),
    };
    // JPEG XL gives fractional codes, so interpolate
    let linear = |code: f32| {
        let i = (code.max(0.0) as usize).min(table.len() - 1);
        let j = (i + 1).min(table.len() - 1);
        let v = table[i] + (table[j] - table[i]) * (code - i as f32).clamp(0.0, 1.0);
        (v - black) / (white - black)
    };

    let decode_tile = |i: usize| -> Result<Vec<[f32; 3]>> {
        let bytes = tiff.bytes(offsets[i] as usize, lengths[i] as usize).context("the file is cut short")?;
        let (w, h, mut px) = if compression == "JPEG XL" { decode_jxl(bytes)? } else { ljpeg::decode_rgb(bytes)? };
        ensure!((w, h) == (tile_w, tile_h), "tile is {w}x{h}, expected {tile_w}x{tile_h}");
        px.iter_mut().for_each(|p| *p = p.map(linear));
        Ok(px)
    };

    let mut pixels = vec![[0f32; 3]; width * height];
    pixels.par_chunks_mut(width * tile_h).enumerate().try_for_each(|(row, strip)| -> Result<()> {
        let tiles: Vec<_> = (0..tiles_per_row).into_par_iter().map(|c| decode_tile(row * tiles_per_row + c)).collect::<Result<_>>()?;
        for (y, line) in strip.chunks_mut(width).enumerate() {
            for (part, tile) in line.chunks_mut(tile_w).zip(&tiles) {
                part.copy_from_slice(&tile[y * tile_w..][..part.len()]);
            }
        }
        Ok(())
    })?;

    let floats = |tag| list(main, tag).map(|v| v.iter().map(|&x| x as f32).collect::<Vec<f32>>());
    let triple = |tag| floats(tag).filter(|v| v.len() == 3).map(|v| [v[0], v[1], v[2]]);
    let balance = triple(ANALOG_BALANCE).unwrap_or([1.0; 3]);
    let matrix = |tag| {
        floats(tag)
            .filter(|m| m.len() == 9)
            .map(|m| [0, 1, 2].map(|r| [0, 1, 2].map(|c| m[r * 3 + c] * balance[r])))
    };
    let a = matrix(COLOR_MATRIX_1).context("no color matrix")?;
    let gain_map = match raw.get(&PROFILE_GAIN_TABLE_MAP).or(main.get(&PROFILE_GAIN_TABLE_MAP)) {
        Some(e) => Some(GainMap::parse(tiff.value(e).context("bad gain map")?).context("bad gain map")?),
        None => None,
    };
    let tone_curve = floats(PROFILE_TONE_CURVE)
        .filter(|v| v.len() >= 4 && v.len() % 2 == 0)
        .map(|v| v.chunks(2).map(|p| [p[0], p[1]]).collect::<Vec<_>>());
    if let Some(c) = &tone_curve {
        ensure!(c.windows(2).all(|p| p[1][0] > p[0][0]), "bad tone curve");
    }

    Ok(LinearDng {
        model: main.get(&MODEL).and_then(|e| tiff.value(e)).map(ascii).unwrap_or_default(),
        width,
        height,
        pixels,
        compression,
        orientation: tiff.number(main, ORIENTATION).unwrap_or(1.0) as u16,
        color_matrices: [a, matrix(COLOR_MATRIX_2).unwrap_or(a)],
        as_shot_neutral: triple(AS_SHOT_NEUTRAL).filter(|n| n.iter().all(|v| *v > 0.0)).context("no white balance")?,
        baseline_exposure: floats(BASELINE_EXPOSURE).and_then(|v| v.first().copied()).unwrap_or(0.0),
        tone_curve,
        gain_map,
    })
}

fn ascii(bytes: &[u8]) -> String {
    String::from_utf8_lossy(bytes).trim_end_matches('\0').trim().to_string()
}

/// Pixels as (fractional) integer codes.
fn decode_jxl(bytes: &[u8]) -> Result<(usize, usize, Vec<[f32; 3]>)> {
    let image = JxlImage::builder().read(bytes).map_err(|e| anyhow!("JPEG XL: {e}"))?;
    // not the DNG's bits per sample: Apple keeps 10-bit codes in a 16-bit JPEG XL
    let max_code = (2f64.powi(image.image_header().metadata.bit_depth.bits_per_sample() as i32) - 1.0) as f32;
    let frame = image.render_frame(0).map_err(|e| anyhow!("JPEG XL: {e}"))?.image_all_channels();
    let n = frame.channels();
    ensure!(n >= 3, "JPEG XL: {n} channel(s), expected 3");
    let px = frame.buf().chunks_exact(n).map(|p| [p[0], p[1], p[2]].map(|v| v * max_code)).collect();
    Ok((frame.width(), frame.height(), px))
}

impl GainMap {
    /// The tag's contents are big-endian whatever the byte order of the file.
    fn parse(b: &[u8]) -> Option<GainMap> {
        let u32_at = |i: usize| Some(u32::from_be_bytes(b.get(i..i + 4)?.try_into().ok()?));
        let f32_at = |i: usize| u32_at(i).map(f32::from_bits);
        let f64_at = |i: usize| Some(f64::from_be_bytes(b.get(i..i + 8)?.try_into().ok()?));
        let (rows, cols, points) = (u32_at(0)? as usize, u32_at(4)? as usize, u32_at(40)? as usize);
        let count = rows.checked_mul(cols)?.checked_mul(points)?;
        if count == 0 || b.len() < 64 || (b.len() - 64) / 4 < count {
            return None;
        }
        Some(GainMap {
            rows,
            cols,
            points,
            spacing: [f64_at(8)?, f64_at(16)?],
            origin: [f64_at(24)?, f64_at(32)?],
            weights: [f32_at(44)?, f32_at(48)?, f32_at(52)?, f32_at(56)?, f32_at(60)?],
            gains: (0..count).map(|i| f32_at(64 + i * 4)).collect::<Option<_>>()?,
        })
    }
}

struct Entry<'a> {
    kind: u16,
    data: &'a [u8],
}

type Ifd<'a> = HashMap<u16, Entry<'a>>;

/// Just enough TIFF to find tags. Every read is bounds-checked.
struct Tiff<'a> {
    data: &'a [u8],
    big_endian: bool,
}

impl<'a> Tiff<'a> {
    fn new(data: &'a [u8]) -> Option<Self> {
        match data.get(..4)? {
            b"MM\0*" => Some(Tiff { data, big_endian: true }),
            b"II*\0" => Some(Tiff { data, big_endian: false }),
            _ => None,
        }
    }

    fn bytes(&self, offset: usize, len: usize) -> Option<&'a [u8]> {
        self.data.get(offset..offset.checked_add(len)?)
    }

    fn uint(&self, b: &[u8]) -> u64 {
        let add = |v: u64, b: &u8| v << 8 | *b as u64;
        if self.big_endian { b.iter().fold(0, add) } else { b.iter().rev().fold(0, add) }
    }

    fn u32(&self, offset: usize) -> Option<u32> {
        self.bytes(offset, 4).map(|b| self.uint(b) as u32)
    }

    fn ifd(&self, offset: usize) -> Option<Ifd<'a>> {
        let count = self.uint(self.bytes(offset, 2)?) as usize;
        let mut ifd = Ifd::new();
        for i in 0..count {
            let e = self.bytes(offset + 2 + i * 12, 12)?;
            let kind = self.uint(&e[2..4]) as u16;
            let len = (self.uint(&e[4..8]) as usize).checked_mul(type_size(kind))?;
            let data = if len <= 4 { &e[8..8 + len] } else { self.bytes(self.uint(&e[8..12]) as usize, len)? };
            ifd.insert(self.uint(&e[..2]) as u16, Entry { kind, data });
        }
        Some(ifd)
    }

    fn value(&self, e: &Entry<'a>) -> Option<&'a [u8]> {
        (!e.data.is_empty()).then_some(e.data)
    }

    /// All values of a numeric tag.
    fn numbers(&self, e: &Entry) -> Option<Vec<f64>> {
        let int = |b: &[u8]| self.uint(b);
        let one = |b: &[u8]| {
            Some(match e.kind {
                1 | 3 | 4 | 13 => int(b) as f64,
                5 => int(&b[..4]) as f64 / int(&b[4..]) as f64,
                8 => int(b) as u16 as i16 as f64,
                9 => int(b) as u32 as i32 as f64,
                10 => int(&b[..4]) as u32 as i32 as f64 / int(&b[4..]) as u32 as i32 as f64,
                11 => f32::from_bits(int(b) as u32) as f64,
                12 => f64::from_bits(int(b)),
                _ => return None,
            })
        };
        e.data.chunks_exact(type_size(e.kind)).map(one).collect::<Option<Vec<_>>>().filter(|v| v.iter().all(|x| x.is_finite()))
    }

    fn number(&self, ifd: &Ifd, tag: u16) -> Option<f64> {
        self.numbers(ifd.get(&tag)?)?.first().copied()
    }
}

fn type_size(kind: u16) -> usize {
    match kind {
        3 | 8 => 2,
        4 | 9 | 11 | 13 => 4,
        5 | 10 | 12 => 8,
        _ => 1,
    }
}
