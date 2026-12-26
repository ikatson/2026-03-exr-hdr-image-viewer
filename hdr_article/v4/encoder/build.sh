#!/bin/sh
# Builds encoder.js and encoder.wasm.gz, the AV1 encoder of the playground. Usage: sh build.sh
# Needs Emscripten (made with 7.0.5), cmake, perl and curl.
set -e
cd "$(dirname "$0")"; here=$PWD; work=${WORK:-/tmp/hdr-encoder}; v=3.13.1
mkdir -p "$work"; cd "$work"
[ -d libaom-$v ] || curl -sSL https://storage.googleapis.com/aom-releases/libaom-$v.tar.gz | tar xz
emcmake cmake -S libaom-$v -B build -DCMAKE_BUILD_TYPE=Release -DAOM_TARGET_CPU=generic -DCONFIG_AV1_DECODER=0 \
  -DCONFIG_AV1_HIGHBITDEPTH=1 -DCONFIG_REALTIME_ONLY=1 -DCONFIG_MULTITHREAD=0 -DCONFIG_RUNTIME_CPU_DETECT=0 \
  -DCONFIG_WEBM_IO=0 -DCONFIG_LIBYUV=0 -DENABLE_TESTS=0 -DENABLE_EXAMPLES=0 -DENABLE_TOOLS=0 -DENABLE_DOCS=0 \
  -DCONFIG_AV1_TEMPORAL_DENOISING=0 -DCMAKE_C_FLAGS="-O3 -msimd128 -ffast-math" -DCMAKE_CXX_FLAGS="-O3 -msimd128"
cmake --build build --target aom -j4
emcc -O3 -msimd128 -ffast-math -Ilibaom-$v "$here/onevideo.c" build/libaom.a -o encoder.js -sMODULARIZE=1 \
  -sEXPORT_NAME=makeEncoder -sENVIRONMENT=worker,node -sALLOW_MEMORY_GROWTH=1 -sINITIAL_MEMORY=67108864 \
  -sSTACK_SIZE=1048576 -sFILESYSTEM=0 -sEXPORTED_RUNTIME_METHODS=HEAPF32,HEAPU8 \
  -sINCOMING_MODULE_JS_API=wasmBinary
cp encoder.js "$here/"; gzip -9nc encoder.wasm > "$here/encoder.wasm.gz"; cp libaom-$v/LICENSE "$here/LICENSE.libaom"; cp libaom-$v/PATENTS "$here/PATENTS.libaom"
