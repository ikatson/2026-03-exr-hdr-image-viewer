/* Runs in a worker: nits in, one-frame HDR video out. */
// An AV1 frame (as aom writes it) in the smallest MP4 file that browsers play: one sample, 1/25 s,
// PQ BT.2020, with the brightest value of the picture in clli.
function mp4(frame, w, h, maxNits) {
  const cat = l => { const o = new Uint8Array(l.reduce((n, a) => n + a.length, 0)); let i = 0;
    for (const a of l) { o.set(a, i); i += a.length; } return o; };
  const n = (v, bytes) => Uint8Array.from({ length: bytes }, (_, i) => Math.floor(v / 256 ** (bytes - 1 - i)) & 255);
  const u8 = (...a) => Uint8Array.from(a), u16 = (...a) => cat(a.map(v => n(v, 2))), u32 = (...a) => cat(a.map(v => n(v, 4)));
  const s = t => Uint8Array.from(t, c => c.charCodeAt());
  const box = (t, ...c) => { const b = cat(c); return cat([u32(b.length + 8), s(t), b]); };
  const full = (t, flags, ...c) => box(t, u32(flags), ...c);
  // OBUs: skip the temporal delimiter; the sequence header also goes into av1C.
  let i = 0, seq = null; const obus = [];
  while (i < frame.length) {
    const type = frame[i] >> 3 & 15; let j = i + 1 + (frame[i] >> 2 & 1), size = 0, k = 0, b;
    do { b = frame[j++]; size += (b & 127) * 128 ** k++; } while (b & 128);
    const obu = frame.subarray(i, j + size); i = j + size;
    if (type === 1) seq = obu; if (type !== 2) obus.push(obu);
  }
  const sample = cat(obus), matrix = u32(65536, 0, 0, 0, 65536, 0, 0, 0, 1 << 30);
  const max = Math.max(1, Math.min(10000, Math.round(maxNits)));
  const entry = box("av01", u32(0), u16(0, 1), u32(0, 0, 0, 0), u16(w, h), u32(0x480000, 0x480000, 0), u16(1), new Uint8Array(32), u16(24, 65535),
    box("av1C", u8(0x81, 0x08, 0x4c, 0), seq),
    box("colr", s("nclx"), u16(9, 16, 9), u8(0)),
    box("mdcv", u16(8500, 39850, 6550, 2300, 35400, 14600, 15635, 16450), u32(max * 10000, 0)),
    box("clli", u16(max, max)));
  const file = at => cat([box("ftyp", s("isom"), u32(512), s("isomav01iso2mp41")),
    box("moov", full("mvhd", 0, u32(0, 0, 1000, 40, 65536), u16(256, 0), u32(0, 0), matrix, u32(0, 0, 0, 0, 0, 0, 2)),
      box("trak", full("tkhd", 3, u32(0, 0, 1, 0, 40, 0, 0), u16(0, 0, 0, 0), matrix, u32(w * 65536, h * 65536)),
        box("mdia", full("mdhd", 0, u32(0, 0, 1000, 40), u16(0x55c4, 0)), full("hdlr", 0, u32(0), s("vide"), u32(0, 0, 0), u8(0)),
          box("minf", full("vmhd", 1, u16(0, 0, 0, 0)), box("dinf", full("dref", 0, u32(1), full("url ", 1))),
            box("stbl", full("stsd", 0, u32(1), entry), full("stts", 0, u32(1, 1, 40)), full("stsc", 0, u32(1, 1, 1, 1)),
              full("stsz", 0, u32(sample.length, 1)), full("stco", 0, u32(1, at))))))),
    box("mdat", sample)]);
  return file(file(0).length - sample.length);
}
let encoder;
onmessage = async ({ data: { id, wasm, w, h, quality, max, light } }) => {
  try {
    encoder ??= makeEncoder({ wasmBinary: wasm });
    const m = await encoder;
    m.HEAPF32.set(light, m._input(w, h) >> 2);
    const n = m._encode(w, h, quality);
    if (n <= 0) throw Error("the encoder failed with " + n);
    const file = mp4(m.HEAPU8.slice(m._output(), m._output() + n), w, h, max);
    postMessage({ id, file }, [file.buffer]);
  } catch (e) { postMessage({ id, error: String(e.message || e) }); }
};
