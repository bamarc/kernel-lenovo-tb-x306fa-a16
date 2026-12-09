#!/usr/bin/env bash
# Patch a stock Android 11 TB-X306F/FA raw vendor.img for Android 16 GSI:
#   1. Append persist.vendor.dspg.low_power_mode=1 to /vendor/build.prop
#   2. Replace /vendor/etc/fstab.enableswap (zramsize=80% -> ~3.0 GiB zRAM)
#   3. Replace /vendor/etc/media_codecs_mediatek_audio.xml (fixes A16 UBSan bootloop)
#
# Usage:
#   ./patch_vendor.sh /path/to/stock_vendor.img /path/to/vendor_patched_a16.img
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "Usage: $0 <stock_vendor.img> <output_vendor.img>" >&2
  exit 1
fi

SRC_IMG="$1"
DST_IMG="$2"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEBUGFS="${DEBUGFS:-/usr/sbin/debugfs}"
E2FSCK="${E2FSCK:-/usr/sbin/e2fsck}"

TMPDIR="$(mktemp -d)"
trap 'rm -rf "$TMPDIR"' EXIT

cp "$SRC_IMG" "$DST_IMG"

# 1. Extract and patch /vendor/build.prop (preserve existing content)
"$DEBUGFS" -R "dump build.prop $TMPDIR/build.prop" "$DST_IMG"
if ! grep -q '^persist\.vendor\.dspg\.low_power_mode=1$' "$TMPDIR/build.prop"; then
  printf '\npersist.vendor.dspg.low_power_mode=1\n' >> "$TMPDIR/build.prop"
fi

# 2. Apply all three files with exact Android mode/uid/gid/SELinux xattrs
"$DEBUGFS" -w "$DST_IMG" <<EOF
rm build.prop
write $TMPDIR/build.prop build.prop
sif build.prop mode 0100644
sif build.prop uid 0
sif build.prop gid 0
ea_set build.prop security.selinux "u:object_r:vendor_file:s0\000"

rm etc/fstab.enableswap
write $SCRIPT_DIR/fstab.enableswap etc/fstab.enableswap
sif etc/fstab.enableswap mode 0100644
sif etc/fstab.enableswap uid 0
sif etc/fstab.enableswap gid 0
ea_set etc/fstab.enableswap security.selinux "u:object_r:vendor_configs_file:s0\000"

rm etc/media_codecs_mediatek_audio.xml
write $SCRIPT_DIR/media_codecs_mediatek_audio.xml etc/media_codecs_mediatek_audio.xml
sif etc/media_codecs_mediatek_audio.xml mode 0100644
sif etc/media_codecs_mediatek_audio.xml uid 0
sif etc/media_codecs_mediatek_audio.xml gid 0
ea_set etc/media_codecs_mediatek_audio.xml security.selinux "u:object_r:vendor_configs_file:s0\000"
EOF

# 3. Verify filesystem integrity and exact partition size
"$E2FSCK" -fn "$DST_IMG"
echo "Patched vendor image ready: $DST_IMG ($(stat -c %s "$DST_IMG") bytes)"
