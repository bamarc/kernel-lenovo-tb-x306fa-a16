# Lenovo Tab M10 HD 2nd Gen (`TB-X306F` / `TB-X306FA`) — Android 16 GSI Kernel & Vendor Fixes

Custom ABI-compatible **Linux `4.19.127`** kernel, vendor patches, and build/flashing scripts to run **Android 16 GSI** (`ponces/treble_aosp v2025.06.25`, `aosp-arm64-ab-gapps-16.0-20250625.img`) cleanly with **SELinux Enforcing**, working Wi-Fi & Google Play Services, audio, and 3.0 GiB `zstd` zRAM on the **Lenovo Smart Tab M10 HD 2nd Gen** (`amar_row_wifi`, MT6765/MT8768t, 4 GB RAM / 64 GB eMMC).

Based on the Android 11 stock firmware (`TB_X306F_S230626_230530_BMP`, VNDK 30) and the upstream [`kernel-lenovo-amar`](https://gitlab.com/ubports/porting/community-ports/android11/lenovo-tab-m10-hd/kernel-lenovo-amar) `4.19.127` source tree (commit `290f6babd`).

---

## Summary of Fixes

### 1. Kernel Fixes (this repository)
| Change | File | Why it is needed |
| --- | --- | --- |
| **Fix broken MediaTek BPF array bounds check** | `kernel/bpf/arraymap.c` | MediaTek's 4.19 tree had `if (unlikely(sizeof(array->value) < array->elem_size * (index & array->index_mask))) return -EINVAL;` inside `array_map_update_elem()`. Because `array->value` is a zero-length flexible array (`char value[0]`, `sizeof == 0`), **every** `BPF_MAP_TYPE_ARRAY` write with `index >= 1` returned `-EINVAL`. That broke Android 16's `BpfNetMaps.initBpfMaps()` (`CURRENT_STATS_MAP_CONFIGURATION_KEY = 1`), leaving all app UIDs blocked (`blockedReasons=40`) — Wi-Fi connected and `adb shell ping` worked, while Google login and all apps had no internet. Removing that bogus check (while keeping the upstream `index >= array->map.max_entries` check) fixes `BpfNetMaps` completely. |
| **Default zRAM compressor to `zstd`** | `drivers/block/zram/zram_drv.c` | Improves compression ratio on the 4 GB RAM tablet (`CONFIG_CRYPTO_ZSTD=y` is already present in `stock.config`). |
| **Preserve exact vendor `.ko` ABI (`842/842` symbols)** | `.scmversion` + `tb-x306fa/kernel/android16.config.fragment` | Keeps `UTS_RELEASE="4.19.127-ga63c3b6b0b15"` and `CONFIG_LD_IS_LLD=y` / `CONFIG_RELR=y` so all 9 stock vendor `.ko` modules (`wlan_drv_gen4m.ko`, `wmt_drv.ko`, `bt_drv.ko`, `gps_drv.ko`, `fmradio_drv.ko`, `wmt_chrdev_wifi.ko`, `fpsgo.ko`, `kheaders.ko`, `met.ko`) load with **0 mismatches and 0 missing symbols**. |
| **Enable EROFS + `CONFIG_NET_ACT_BPF`** | `tb-x306fa/kernel/android16.config.fragment` | Adds `CONFIG_EROFS_FS=y` (`XATTR`, `POSIX_ACL`, `SECURITY`, `ZIP`, `ZIP_CACHE_BIPOLAR`) and `CONFIG_NET_ACT_BPF=y` for modern GSI/APEX compatibility. |

### 2. Vendor Partition Fixes (`tb-x306fa/vendor/`)
| Change | File | Why it is needed |
| --- | --- | --- |
| **Fix Android 16 `MediaCodecList` UBSan bootloop** | `tb-x306fa/vendor/media_codecs_mediatek_audio.xml` | Stock `/vendor/etc/media_codecs_mediatek_audio.xml` declares legacy MTK OMX audio decoders (`MP2` / `audio/mpeg-L2`, `ADPCM.MS`, `ADPCM.DVI`, `WMA`, `WMAPRO`, `ALAC`) without `<Limit name="channel-count" .../>`. Android 16's `libmedia_codeclist_capabilities.so` (`AudioCapabilities::initWithPlatformLimits()`) does not recognize those MIME types, leaving `mInputChannelRanges` empty and hitting an unsigned `0 - 1` `sub-overflow` (`__ubsan_handle_sub_overflow_minimal_abort`) in `AudioCapabilities::getDefaultFormat()`, which crash-loops both `mediaserver32` and `system_server` (`StorageManagerService`). Keeping only `OMX.MTK.AUDIO.DECODER.MP3` (`channel-count max="2"`) and `OMX.MTK.AUDIO.DECODER.GSM` (`channel-count max="1"`) resolves the bootloop cleanly. |
| **Eliminate screen-off DBMDX DSP screech** | `tb-x306fa/vendor/build.prop.additions` | Adds `persist.vendor.dspg.low_power_mode=1` to `/vendor/build.prop`. |
| **Increase zRAM swap to 3.0 GiB** | `tb-x306fa/vendor/fstab.enableswap` | Sets `zramsize=80%` on `/dev/block/zram0` (~3.0 GiB swap on 4 GB RAM). |

### 3. Audio Effects Note (Android 16)
In `/vendor/etc/audio_effects.xml`, the AOSP `Dynamics Processing` effect (`libdynproc.so` / `EffectDP`) fails initialization on this vendor (`DP_reset: null DynamicsProcessing`, `EFFECT_CMD_SET_VOLUME invalid channel 0`) and silences media playback if enabled.
- **Leave `Dynamics Processing` disabled.**
- Working effects (**Equalizer**, **Dynamic Bass Boost**, **Loudness Enhancer**, **Volume**) work fine alongside MediaTek's built-in `BesLoudness` (`persist.vendor.audiohal.besloudness_state=1`).
- If sound ever goes silent due to an app attaching `EffectDP`, toggling **Settings → Phh Treble Settings → Misc features → Disable audio effects** resets `audioserver`.

---

## Repository Layout

```text
.
├── drivers/block/zram/zram_drv.c           # zstd default zRAM compressor
├── kernel/bpf/arraymap.c                   # Fixed bogus sizeof(array->value) -EINVAL check
├── .scmversion                             # Keeps stock UTS_RELEASE without -dirty/+
└── tb-x306fa/
    ├── kernel/
    │   ├── stock.config                    # Extracted from stock Android 11 boot.img IKCONFIG
    │   └── android16.config.fragment       # Config additions over stock.config
    ├── vendor/
    │   ├── media_codecs_mediatek_audio.xml # Patched MTK audio codecs XML for Android 16
    │   ├── fstab.enableswap                # zramsize=80% (3.0 GiB zRAM)
    │   ├── build.prop.additions            # persist.vendor.dspg.low_power_mode=1
    │   └── patch_vendor.sh                 # Applies all 3 vendor edits via debugfs + e2fsck
    └── scripts/
        ├── build_kernel.sh                 # Builds Image.gz with clang-r383902 + ld.lld
        ├── check_ko_abi.py                 # Verifies 842 vendor .ko symbol CRCs vs Module.symvers
        └── repack_boot.py                  # Repacks stock boot.img (v2) with new Image.gz
```

---

## Build Instructions

### Prerequisites
- AOSP prebuilt toolchains:
  - `clang-r383902` (Clang 11.0.1 + `ld.lld` + LLVM binutils)
  - `aarch64-linux-android-4.9` (`gcc64`)
  - `arm-linux-androideabi-4.9` (`gcc32`)
- `e2fsprogs` (`debugfs`, `e2fsck`), `python3`, Android `platform-tools` (`adb`, `fastboot`)
- Stock Android 11 `TB_X306F_S230626_230530_BMP` images: `boot.img`, `vendor.img`, `vbmeta.img`, `vbmeta_vendor.img`

### 1. Build the Kernel
```bash
CLANG_DIR=/path/to/clang-r383902 \
GCC64_DIR=/path/to/gcc64 \
GCC32_DIR=/path/to/gcc32 \
./tb-x306fa/scripts/build_kernel.sh ./out
```

> **Important:** Always link with `LD=ld.lld` and LLVM binutils (as `build_kernel.sh` does). Omitting `LD=ld.lld` causes `olddefconfig` to drop `CONFIG_LD_IS_LLD=y` and `CONFIG_RELR=y`, bloating uncompressed `Image` from ~25.0 MB to ~29.9 MB.

### 2. Verify Vendor `.ko` Module ABI (Optional, Recommended)
Extract `/vendor/lib/modules/*.ko` from stock `vendor.img` into `./vendor_kos` and run:
```bash
./tb-x306fa/scripts/check_ko_abi.py ./out/Module.symvers ./vendor_kos
```
Expected output:
```text
TOTAL symbols=842 kernel_matched=771 ko_resolved=71 mismatch=0 missing=0
```

### 3. Repack `boot.img`
```bash
./tb-x306fa/scripts/repack_boot.py \
  /path/to/stock_boot.img \
  ./out/arch/arm64/boot/Image.gz \
  ./boot_custom_erofs_zstd_bpf.img
```

### 4. Patch `vendor.img`
```bash
./tb-x306fa/vendor/patch_vendor.sh \
  /path/to/stock_vendor.img \
  ./vendor_lowpower_zram3g_a16.img
```

---

## Flashing Guide (Android 16 GSI)

> **Back up your tablet first** (e.g. via `mtkclient` in BROM mode) before flashing.

### Hardware-Specific Pitfalls on `TB-X306F/FA`
- **Do NOT use `fastboot boot`:** MediaTek `lk` on this tablet fails with `usb_read failed` and reboots into the flashed `boot` partition instead. Always use `fastboot flash boot`.
- **Do NOT flash an empty `vbmeta_disabled.img`:** Flashing an empty vbmeta stalls early boot on this bootloader. Instead, flash **stock** `vbmeta.img` with `--disable-verity --disable-verification` plus stock `vbmeta_vendor.img`.
- **`super` partition layout:** `super` is `4,731,174,912` bytes (`0x11A000000`) and contains `vendor` (`318,464,000` bytes) + `system` (leaving `~4,405,000,000` bytes for `system`). Delete `product` if present; `aosp-arm64-ab-gapps-16.0-20250625.img` is `4,089,769,984` bytes and fits cleanly.

### Flashing Steps
1. **In bootloader `fastboot` (`is-userspace: no`):**
   ```bash
   fastboot --disable-verity --disable-verification flash vbmeta stock_vbmeta.img
   fastboot --disable-verity --disable-verification flash vbmeta_vendor stock_vbmeta_vendor.img
   fastboot flash boot boot_custom_erofs_zstd_bpf.img
   ```
2. **Reboot to `fastbootd` (`is-userspace: yes`) and flash `vendor` + `system`:**
   ```bash
   fastboot reboot fastboot
   fastboot flash vendor vendor_lowpower_zram3g_a16.img
   fastboot flash system aosp-arm64-ab-gapps-16.0-20250625.img
   ```
3. **Return to bootloader `fastboot`, wipe cleanly, and reboot:**
   ```bash
   fastboot reboot bootloader
   fastboot erase md_udc
   fastboot erase metadata
   fastboot erase cache
   fastboot erase userdata
   fastboot reboot
   ```
   *(First boot takes ~2–3 minutes while `/data` formats and APEXes decompress.)*

---

## Verified Working State
- **OS:** Android 16 (`ponces/treble_aosp v2025.06.25`, GApps)
- **SELinux:** `Enforcing`
- **Kernel:** `4.19.127-ga63c3b6b0b15`, `erofs` + `zstd` zRAM (`3.0G` swap)
- **Networking:** Wi-Fi (2.4/5 GHz), `BpfNetMaps` initialized cleanly (zero `EINVAL` / firewall errors), Google sign-in & Play Store working
- **Audio & Media:** Speakers, MediaTek audio HAL, `persist.vendor.dspg.low_power_mode=1` (no screen-off screech), hardware & software codecs
