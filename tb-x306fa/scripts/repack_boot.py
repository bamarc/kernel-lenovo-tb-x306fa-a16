#!/usr/bin/env python3
"""Repack an Android boot.img (header v2) with a newly built Image.gz.

Preserves the stock boot.img header fields, ramdisk, and DTB, updates kernel
size and SHA-1 ID, and optionally overrides the kernel cmdline.

Usage:
  ./repack_boot.py <stock_boot.img> <Image.gz> <output_boot.img> [--cmdline "..."]
"""
import argparse
import hashlib
import struct


def align(x: int, page_size: int) -> int:
    return ((x + page_size - 1) // page_size) * page_size


def pad(buf: bytes, page_size: int) -> bytes:
    rem = len(buf) % page_size
    return buf if rem == 0 else buf + b"\x00" * (page_size - rem)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("stock_boot", help="Stock Android 11 boot.img (header v2)")
    ap.add_argument("image_gz", help="Newly built arch/arm64/boot/Image.gz")
    ap.add_argument("output_boot", help="Output repacked boot.img")
    ap.add_argument("--cmdline", default=None, help="Optional replacement kernel cmdline")
    args = ap.parse_args()

    orig = open(args.stock_boot, "rb").read()
    hdr = bytearray(orig[:2048])
    magic, ksize, kaddr, rsize, raddr, ssize, saddr, taddr, psize, hvers, osver = struct.unpack(
        "<8s10I", hdr[:48]
    )
    assert magic == b"ANDROID!", f"Unexpected boot magic: {magic!r}"
    assert hvers == 2, f"Expected boot header v2, got v{hvers}"
    rec_dtbo_size, rec_dtbo_off, hdr_size, dtb_size, dtb_addr = struct.unpack(
        "<IQIIQ", hdr[1632 : 1632 + 28]
    )

    roff = psize + align(ksize, psize)
    ramdisk = orig[roff : roff + rsize]
    soff = roff + align(rsize, psize)
    second = orig[soff : soff + ssize]
    dtboff = soff + align(ssize, psize)
    dtb = orig[dtboff : dtboff + dtb_size]

    new_kern = open(args.image_gz, "rb").read()
    new_ksize = len(new_kern)
    struct.pack_into("<I", hdr, 8, new_ksize)

    if args.cmdline is not None:
        cmd_bytes = args.cmdline.encode("ascii")
        assert len(cmd_bytes) < 512, "cmdline exceeds 511 bytes"
        hdr[64 : 64 + 512] = cmd_bytes + b"\x00" * (512 - len(cmd_bytes))

    h = hashlib.sha1()
    h.update(new_kern)
    h.update(struct.pack("<I", new_ksize))
    h.update(ramdisk)
    h.update(struct.pack("<I", rsize))
    h.update(second)
    h.update(struct.pack("<I", ssize))
    h.update(dtb)
    h.update(struct.pack("<I", dtb_size))
    hdr[576:608] = h.digest() + b"\x00" * 12

    out = bytes(hdr) + pad(new_kern, psize) + pad(ramdisk, psize) + pad(second, psize) + pad(dtb, psize)
    with open(args.output_boot, "wb") as f:
        f.write(out)

    final_cmd = hdr[64 : 64 + 512].split(b"\x00", 1)[0].decode("ascii", "replace")
    print(f"Wrote {args.output_boot}: total={len(out)} ksize={new_ksize} rsize={rsize} dtb={dtb_size}")
    print(f"cmdline={final_cmd!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
