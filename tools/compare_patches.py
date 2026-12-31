#!/usr/bin/env python3
"""Compara dos IPS aplicándolos al mismo ROM limpio, sin cambiar los gates M0."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

try:
    from .ips import IpsError, apply_ips, parse_ips
    from .verify_base import CLEAN_CRC32, CLEAN_SHA1, crc32, sha1
except ImportError:  # ejecución como script
    from ips import IpsError, apply_ips, parse_ips
    from verify_base import CLEAN_CRC32, CLEAN_SHA1, crc32, sha1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=Path("Mega Man Zero 3 (USA).gba"))
    parser.add_argument("--local-patch", type=Path, default=Path("z3-ex.ips"))
    parser.add_argument("--candidate-patch", type=Path, default=Path("rom/in/mmz3ex.ips"))
    parser.add_argument(
        "--strict",
        action="store_true",
        help="devuelve 1 si los parches o los ROM resultantes difieren",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        clean = args.rom.read_bytes()
        if crc32(clean) != CLEAN_CRC32 or sha1(clean) != CLEAN_SHA1:
            raise ValueError("el ROM limpio no coincide con CRC32/SHA-1 canónicos")
        local_bytes = args.local_patch.read_bytes()
        candidate_bytes = args.candidate_patch.read_bytes()
        local_records = parse_ips(local_bytes)
        candidate_records = parse_ips(candidate_bytes)
        local_rom = apply_ips(clean, local_records)
        candidate_rom = apply_ips(clean, candidate_records)
    except (OSError, ValueError, IpsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    records_equal = local_records == candidate_records
    rom_equal = local_rom == candidate_rom
    print(f"local: sha1={sha1(local_bytes)} records={len(local_records)}")
    print(f"candidate: sha1={sha1(candidate_bytes)} records={len(candidate_records)}")
    print(f"records_identical: {str(records_equal).lower()}")
    print(f"patched_rom_identical: {str(rom_equal).lower()}")
    print(f"local_rom_sha1: {sha1(local_rom)}")
    print(f"candidate_rom_sha1: {sha1(candidate_rom)}")
    if not rom_equal:
        limit = min(len(local_rom), len(candidate_rom))
        difference = next((i for i in range(limit) if local_rom[i] != candidate_rom[i]), limit)
        print(f"first_difference: 0x{difference:08X}")
        print(f"sizes: local={len(local_rom)} candidate={len(candidate_rom)}")
    return 1 if args.strict and not (records_equal and rom_equal) else 0


if __name__ == "__main__":
    raise SystemExit(main())
