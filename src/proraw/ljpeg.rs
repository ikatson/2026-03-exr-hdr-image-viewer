//! Lossless JPEG (ITU T.81 process 14), three interleaved components, as used in DNG tiles.

use anyhow::{bail, ensure, Context, Result};

/// Huffman codes looked up by the next 16 bits: (code length, number of difference bits).
type Huffman = Vec<(u8, u8)>;

/// Returns width, height and the pixels as integer codes.
pub fn decode_rgb(data: &[u8]) -> Result<(usize, usize, Vec<[f32; 3]>)> {
    ensure!(data.starts_with(&[0xff, 0xd8]), "not a JPEG");
    let mut tables: [Option<Huffman>; 4] = Default::default();
    let mut frame = None; // precision, height, width
    let mut pos = 2;
    loop {
        let head = data.get(pos..pos + 4).context("lossless JPEG is cut short")?;
        ensure!(head[0] == 0xff, "bad lossless JPEG marker");
        let len = u16::from_be_bytes([head[2], head[3]]) as usize;
        ensure!(len >= 2, "bad lossless JPEG segment");
        let seg = data.get(pos + 4..pos + 2 + len).context("lossless JPEG is cut short")?;
        pos += 2 + len;
        match head[1] {
            0xc3 => {
                ensure!(seg.len() == 15 && seg[5] == 3, "lossless JPEG: expected 3 components");
                ensure!(seg[7] == 0x11 && seg[10] == 0x11 && seg[13] == 0x11, "lossless JPEG: subsampling is not supported");
                let be = |i: usize| u16::from_be_bytes([seg[i], seg[i + 1]]) as usize;
                frame = Some((seg[0], be(1), be(3)));
            }
            0xc4 => read_tables(seg, &mut tables)?,
            0xda => {
                let (precision, h, w) = frame.context("lossless JPEG: no frame header")?;
                ensure!((2..=16).contains(&precision) && w > 0 && h > 0, "lossless JPEG: bad frame header");
                ensure!(seg.len() == 10 && seg[0] == 3, "lossless JPEG: expected one interleaved scan");
                let (predictor, point_transform) = (seg[7], seg[9] & 15);
                ensure!((1..=7).contains(&predictor) && point_transform == 0, "lossless JPEG: unsupported scan");
                let table = |i: usize| {
                    tables.get((seg[i] >> 4) as usize).and_then(|t| t.as_ref()).context("lossless JPEG: missing Huffman table")
                };
                return Ok((w, h, scan(&data[pos..], w, h, precision, predictor, [table(2)?, table(4)?, table(6)?])?));
            }
            0xdd => ensure!(seg.iter().all(|b| *b == 0), "lossless JPEG: restart intervals are not supported"),
            0xe0..=0xef | 0xfe => {}
            m => bail!("lossless JPEG: unexpected marker {m:02x}"),
        }
    }
}

fn read_tables(mut seg: &[u8], tables: &mut [Option<Huffman>; 4]) -> Result<()> {
    while !seg.is_empty() {
        ensure!(seg.len() >= 17 && seg[0] < 4, "bad Huffman table");
        let total: usize = seg[1..17].iter().map(|&n| n as usize).sum();
        let mut symbols = seg.get(17..17 + total).context("bad Huffman table")?.iter();
        let mut table = Vec::with_capacity(1 << 16);
        for (i, &count) in seg[1..17].iter().enumerate() {
            for &bits in symbols.by_ref().take(count as usize) {
                ensure!(bits <= 16, "bad Huffman table");
                table.resize(table.len() + (1 << (15 - i)), (i as u8 + 1, bits));
            }
        }
        ensure!(table.len() <= 1 << 16, "bad Huffman table");
        table.resize(1 << 16, (0, 0)); // length 0 = no such code
        tables[seg[0] as usize] = Some(table);
        seg = &seg[17 + total..];
    }
    Ok(())
}

fn scan(data: &[u8], w: usize, h: usize, precision: u8, predictor: u8, tables: [&Huffman; 3]) -> Result<Vec<[f32; 3]>> {
    let mut bits = Bits { data, pos: 0, buf: 0, count: 0 };
    let mut out = Vec::with_capacity(w * h);
    let mut above = vec![[0i32; 3]; w];
    for y in 0..h {
        let mut left = [0i32; 3];
        let mut above_left = [0i32; 3];
        for x in 0..w {
            let mut px = [0i32; 3];
            for c in 0..3 {
                let (a, b, d) = (left[c], above[x][c], above_left[c]);
                let predicted = match (x, y) {
                    (0, 0) => 1 << (precision - 1),
                    (_, 0) => a,
                    (0, _) => b,
                    _ => match predictor {
                        1 => a,
                        2 => b,
                        3 => d,
                        4 => a + b - d,
                        5 => a + ((b - d) >> 1),
                        6 => b + ((a - d) >> 1),
                        _ => (a + b) >> 1,
                    },
                };
                px[c] = (predicted + bits.difference(tables[c])?) & 0xffff;
            }
            above_left = above[x];
            above[x] = px;
            left = px;
            out.push(px.map(|v| v as f32));
        }
    }
    ensure!(!bits.overrun(), "lossless JPEG is cut short");
    Ok(out)
}

struct Bits<'a> {
    data: &'a [u8],
    pos: usize,
    buf: u64,
    count: u32,
}

impl Bits<'_> {
    /// Makes at least 32 bits available; zeros past the end of the data.
    fn fill(&mut self) {
        while self.count <= 56 {
            let byte = match self.data.get(self.pos) {
                // ff 00 is a stuffed ff; ff + anything else is a marker, the end of the data
                Some(0xff) if self.data.get(self.pos + 1) == Some(&0) => {
                    self.pos += 1;
                    0xff
                }
                Some(0xff) | None => {
                    self.data = &self.data[..self.pos.min(self.data.len())];
                    0
                }
                Some(b) => *b,
            };
            self.pos += 1;
            self.buf = self.buf << 8 | byte as u64;
            self.count += 8;
        }
    }

    /// True if more bits were used than the data had.
    fn overrun(&self) -> bool {
        self.pos.saturating_sub(self.data.len()) * 8 > self.count as usize
    }

    fn difference(&mut self, table: &Huffman) -> Result<i32> {
        if self.count < 32 {
            self.fill();
        }
        let (len, bits) = table[(self.buf >> (self.count - 16)) as usize & 0xffff];
        ensure!(len > 0, "lossless JPEG: bad code");
        self.count -= len as u32;
        match bits {
            0 => Ok(0),
            16 => Ok(32768),
            n => {
                self.count -= n as u32;
                let v = (self.buf >> self.count) as i32 & ((1 << n) - 1);
                Ok(if v < 1 << (n - 1) { v - (1 << n) + 1 } else { v })
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 2x2 image, predictor 1, one table for all components with codes 0 -> 0 bits, 10 -> 1 bit, 110 -> 2 bits.
    fn jpeg(scan: &[u8]) -> Vec<u8> {
        let mut j = vec![0xff, 0xd8, 0xff, 0xc3, 0, 17, 10, 0, 2, 0, 2, 3, 0, 0x11, 0, 1, 0x11, 0, 2, 0x11, 0];
        j.extend([0xff, 0xc4, 0, 22, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 2]);
        j.extend([0xff, 0xda, 0, 12, 3, 0, 0, 1, 0, 2, 0, 1, 0, 0]);
        j.extend(scan);
        j.extend([0xff, 0xd9]);
        j
    }

    #[test]
    fn decodes_differences() {
        // pixel 1: +1, -1, +3 | pixel 2: 0, 0, -3 | row 2 pixel 1 (predicted from above): 0, +2, 0 | last: 0, 0, 0
        // 10 1  10 0  110 11 | 0 0 110 00 | 0 110 10 0 | 0 0 0
        let (w, h, px) = decode_rgb(&jpeg(&[0b10110011, 0b01100110, 0b00011010, 0b00000000])).unwrap();
        assert_eq!((w, h), (2, 2));
        assert_eq!(px, [[513.0, 511.0, 515.0], [513.0, 511.0, 512.0], [513.0, 513.0, 515.0], [513.0, 513.0, 515.0]]);
    }

    #[test]
    fn rejects_truncated_data() {
        assert!(decode_rgb(&jpeg(&[0b10110011])).is_err());
        let whole = jpeg(&[0b10110011, 0b01100110, 0b00011010, 0]);
        for n in 0..whole.len() - 5 {
            assert!(decode_rgb(&whole[..n]).is_err(), "{n} bytes");
        }
    }
}
