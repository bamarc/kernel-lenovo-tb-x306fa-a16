#!/usr/bin/env python3
"""Verify ELF __versions symbol CRCs of stock vendor .ko modules against Module.symvers.

Checks all vendor .ko modules in <vendor_kos_dir> against <Module.symvers> plus
cross-module exports (e.g., symbols exported by wmt_drv.ko for wlan_drv_gen4m.ko,
bt_drv.ko, gps_drv.ko, fmradio_drv.ko, wmt_chrdev_wifi.ko).

Usage:
  ./check_ko_abi.py /path/to/out/Module.symvers /path/to/vendor_kos_dir
"""
import glob
import os
import struct
import sys


def parse_elf_sections(data: bytes) -> dict[str, bytes]:
    e_shoff, = struct.unpack_from("<Q", data, 40)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 58)
    str_off, str_size = struct.unpack_from("<QQ", data, e_shoff + e_shstrndx * e_shentsize + 24)
    shstr = data[str_off : str_off + str_size]
    sections: dict[str, bytes] = {}
    for i in range(e_shnum):
        sh_name, _, _, _, sh_offset, sh_size = struct.unpack_from(
            "<IIQQQQ", data, e_shoff + i * e_shentsize
        )
        name = shstr[sh_name:].split(b"\x00", 1)[0].decode("utf-8", "replace")
        sections[name] = data[sh_offset : sh_offset + sh_size]
    return sections


def main() -> int:
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <Module.symvers> <vendor_kos_dir>", file=sys.stderr)
        return 1

    symvers_path, kos_dir = sys.argv[1], sys.argv[2]
    symvers: dict[str, int] = {}
    with open(symvers_path, "r", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) >= 2:
                symvers[parts[1]] = int(parts[0], 16)

    kos = sorted(glob.glob(os.path.join(kos_dir, "*.ko")))
    if not kos:
        print(f"No .ko files found in {kos_dir}", file=sys.stderr)
        return 1

    ko_exports: dict[str, str] = {}
    parsed: list[tuple[str, dict[str, bytes]]] = []
    for ko in kos:
        secs = parse_elf_sections(open(ko, "rb").read())
        parsed.append((os.path.basename(ko), secs))
        if "__ksymtab_strings" in secs:
            for s in secs["__ksymtab_strings"].split(b"\x00"):
                if s:
                    ko_exports[s.decode("utf-8", "replace")] = os.path.basename(ko)

    total = kernel_matched = ko_resolved = mismatch = missing = 0
    for name, secs in parsed:
        ver_data = secs.get("__versions")
        if ver_data is None:
            print(f"WARNING: no __versions section in {name}")
            continue
        for off in range(0, len(ver_data), 64):
            crc, = struct.unpack_from("<Q", ver_data, off)
            sym = ver_data[off + 8 : off + 64].split(b"\x00", 1)[0].decode("utf-8", "replace")
            if not sym:
                continue
            total += 1
            if sym in symvers:
                if symvers[sym] != crc:
                    print(f"MISMATCH: {name} -> {sym}: ko=0x{crc:08x} kernel=0x{symvers[sym]:08x}")
                    mismatch += 1
                else:
                    kernel_matched += 1
            elif sym in ko_exports:
                ko_resolved += 1
            else:
                print(f"MISSING: {name} -> {sym}")
                missing += 1

    print(
        f"TOTAL symbols={total} kernel_matched={kernel_matched} "
        f"ko_resolved={ko_resolved} mismatch={mismatch} missing={missing}"
    )
    return 0 if (mismatch == 0 and missing == 0) else 2


if __name__ == "__main__":
    raise SystemExit(main())
