#!/usr/bin/env bash
# Build ABI-compatible 4.19.127 kernel Image.gz for Lenovo Tab M10 HD 2nd Gen (TB-X306F/FA)
#
# Required toolchains (AOSP prebuilts):
#   CLANG_DIR : clang-r383902 (Clang 11.0.1 + ld.lld + llvm binutils)
#   GCC64_DIR : aarch64-linux-android-4.9
#   GCC32_DIR : arm-linux-androideabi-4.9
#
# Usage:
#   CLANG_DIR=/path/to/clang-r383902 \
#   GCC64_DIR=/path/to/gcc64 \
#   GCC32_DIR=/path/to/gcc32 \
#   ./tb-x306fa/scripts/build_kernel.sh [out_dir]
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT_DIR="${1:-$REPO_ROOT/../out}"

: "${CLANG_DIR:?Set CLANG_DIR to AOSP clang-r383902 root}"
: "${GCC64_DIR:?Set GCC64_DIR to aarch64-linux-android-4.9 root}"
: "${GCC32_DIR:?Set GCC32_DIR to arm-linux-androideabi-4.9 root}"

export PATH="$CLANG_DIR/bin:$GCC64_DIR/bin:$GCC32_DIR/bin:$PATH"
mkdir -p "$OUT_DIR"

# Start from stock Android 11 IKCONFIG and apply our Android 16 fragment
cp "$REPO_ROOT/tb-x306fa/kernel/stock.config" "$OUT_DIR/.config"
"$REPO_ROOT/scripts/config" --file "$OUT_DIR/.config" \
  --set-str LOCALVERSION "-ga63c3b6b0b15" \
  --disable LOCALVERSION_AUTO \
  --enable NET_ACT_BPF \
  --enable EROFS_FS \
  --disable EROFS_FS_DEBUG \
  --enable EROFS_FS_XATTR \
  --enable EROFS_FS_POSIX_ACL \
  --enable EROFS_FS_SECURITY \
  --disable EROFS_FS_USE_VM_MAP_RAM \
  --disable EROFS_FAULT_INJECTION \
  --enable EROFS_FS_ZIP \
  --set-val EROFS_FS_CLUSTER_PAGE_LIMIT 1 \
  --disable EROFS_FS_ZIP_NO_CACHE \
  --disable EROFS_FS_ZIP_CACHE_UNIPOLAR \
  --enable EROFS_FS_ZIP_CACHE_BIPOLAR

MAKE_FLAGS=(
  -C "$REPO_ROOT"
  O="$OUT_DIR"
  ARCH=arm64
  CC=clang
  LD=ld.lld
  AR=llvm-ar
  NM=llvm-nm
  OBJCOPY=llvm-objcopy
  OBJDUMP=llvm-objdump
  STRIP=llvm-strip
  CLANG_TRIPLE=aarch64-linux-gnu-
  CROSS_COMPILE=aarch64-linux-android-
  CROSS_COMPILE_ARM32=arm-linux-androideabi-
)

make "${MAKE_FLAGS[@]}" olddefconfig

# Guard: LD=ld.lld must keep CONFIG_LD_IS_LLD=y and CONFIG_RELR=y enabled;
# otherwise uncompressed Image bloats by ~5 MB and fails to boot on MTK lk.
grep -q '^CONFIG_LD_IS_LLD=y$' "$OUT_DIR/.config"
grep -q '^CONFIG_RELR=y$' "$OUT_DIR/.config"

make "${MAKE_FLAGS[@]}" -j"$(nproc)" Image.gz

RAW_SIZE="$(stat -c %s "$OUT_DIR/arch/arm64/boot/Image")"
echo "Built Image ($RAW_SIZE bytes) and Image.gz ($(stat -c %s "$OUT_DIR/arch/arm64/boot/Image.gz") bytes)"
cat "$OUT_DIR/include/generated/utsrelease.h"
