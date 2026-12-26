// One picture in, one AV1 frame out: BT.709 linear light in nits -> BT.2020, PQ, 10 bit, 4:2:0.
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "aom/aom_encoder.h"
#include "aom/aomcx.h"
#define KEEP __attribute__((used, visibility("default")))

static float *in;
static size_t in_size;
static uint8_t *out;
static size_t out_size;

// PQ (SMPTE ST 2084) by table: 1024 steps per doubling, from 2^-10 to 2^14 nits.
#define LOW ((127 - 10) << 10)
#define STEPS (24 << 10)
static float table[STEPS + 1];
static void fill_table(void) {
  if (table[STEPS]) return;
  for (int i = 0; i <= STEPS; i++) {
    union { uint32_t u; float f; } v = { .u = (uint32_t)(i + LOW) << 13 };
    double x = v.f / 10000.0;
    if (x > 1) x = 1;
    double p = pow(x, 0.1593017578125);
    table[i] = (float)pow((0.8359375 + 18.8515625 * p) / (1 + 18.6875 * p), 78.84375);
  }
}
static inline float pq(float nits) {
  union { float f; uint32_t u; } v = { .f = nits };
  int i = (int)((v.u + 4096) >> 13) - LOW;
  if (nits <= 0 || i < 0) return 0;
  return table[i > STEPS ? STEPS : i];
}

KEEP float *input(int w, int h) {
  size_t n = (size_t)w * h * 3 * sizeof(float);
  if (n > in_size) { free(in); in = malloc(n); in_size = in ? n : 0; }
  return in;
}
KEEP uint8_t *output(void) { return out; }

static int keep(const void *data, size_t n) {
  if (n > out_size) { free(out); out = malloc(n); out_size = out ? n : 0; }
  if (!out) return -1;
  memcpy(out, data, n);
  return (int)n;
}

// Returns the number of bytes at output(), or a negative number. Width and height must be even.
KEEP int encode(int w, int h, int quality) {
  aom_codec_enc_cfg_t cfg;
  aom_codec_ctx_t ctx;
  aom_codec_iface_t *av1 = aom_codec_av1_cx();
  if (aom_codec_enc_config_default(av1, &cfg, AOM_USAGE_REALTIME)) return -2;
  cfg.g_w = w; cfg.g_h = h;
  cfg.g_bit_depth = AOM_BITS_10; cfg.g_input_bit_depth = 10;
  cfg.g_limit = 1; cfg.g_lag_in_frames = 0; cfg.g_threads = 1;
  cfg.rc_end_usage = AOM_Q;
  cfg.rc_min_quantizer = 0; cfg.rc_max_quantizer = 63;
  if (aom_codec_enc_init(&ctx, av1, &cfg, AOM_CODEC_USE_HIGHBITDEPTH)) return -3;
  aom_codec_control(&ctx, AOME_SET_CPUUSED, 10);
  aom_codec_control(&ctx, AOME_SET_CQ_LEVEL, quality);
  aom_codec_control(&ctx, AV1E_SET_COLOR_PRIMARIES, AOM_CICP_CP_BT_2020);
  aom_codec_control(&ctx, AV1E_SET_TRANSFER_CHARACTERISTICS, AOM_CICP_TC_SMPTE_2084);
  aom_codec_control(&ctx, AV1E_SET_MATRIX_COEFFICIENTS, AOM_CICP_MC_BT_2020_NCL);
  aom_codec_control(&ctx, AV1E_SET_COLOR_RANGE, AOM_CR_STUDIO_RANGE);
  aom_codec_control(&ctx, AV1E_SET_AQ_MODE, 0);

  aom_image_t img;
  if (!aom_img_alloc(&img, AOM_IMG_FMT_I42016, w, h, 32)) { aom_codec_destroy(&ctx); return -4; }
  img.bit_depth = 10; img.range = AOM_CR_STUDIO_RANGE;
  img.cp = AOM_CICP_CP_BT_2020; img.tc = AOM_CICP_TC_SMPTE_2084; img.mc = AOM_CICP_MC_BT_2020_NCL;
  fill_table();
  for (int y = 0; y < h; y += 2) {
    uint16_t *u = (uint16_t *)(img.planes[1] + (y / 2) * img.stride[1]);
    uint16_t *v = (uint16_t *)(img.planes[2] + (y / 2) * img.stride[2]);
    for (int x = 0; x < w; x += 2) {
      float cb = 0, cr = 0;
      for (int k = 0; k < 4; k++) {
        const float *p = in + 3 * ((size_t)(y + (k >> 1)) * w + x + (k & 1));
        float r = pq(.627404f * p[0] + .329283f * p[1] + .043313f * p[2]);
        float g = pq(.069097f * p[0] + .919540f * p[1] + .011362f * p[2]);
        float b = pq(.016391f * p[0] + .088013f * p[1] + .895595f * p[2]);
        float l = .2627f * r + .6780f * g + .0593f * b;
        ((uint16_t *)(img.planes[0] + (y + (k >> 1)) * img.stride[0]))[x + (k & 1)] = (uint16_t)(64.5f + 876 * l);
        cb += (b - l) * (1 / 1.8814f); cr += (r - l) * (1 / 1.4746f);
      }
      u[x / 2] = (uint16_t)(512.5f + 224 * cb);
      v[x / 2] = (uint16_t)(512.5f + 224 * cr);
    }
  }
  int n = -5;
  if (!aom_codec_encode(&ctx, &img, 0, 1, AOM_EFLAG_FORCE_KF)) {
    aom_codec_iter_t it = NULL;
    const aom_codec_cx_pkt_t *p;
    while ((p = aom_codec_get_cx_data(&ctx, &it)))
      if (p->kind == AOM_CODEC_CX_FRAME_PKT) { n = keep(p->data.frame.buf, p->data.frame.sz); break; }
  }
  aom_img_free(&img);
  aom_codec_destroy(&ctx);
  return n;
}
