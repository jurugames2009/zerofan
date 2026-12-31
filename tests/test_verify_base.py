import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tools import verify_base
from tools.ips import IpsError


def literal_patch(records):
    blob = bytearray(b"PATCH")
    for offset, data in records:
        blob.extend(offset.to_bytes(3, "big"))
        blob.extend(len(data).to_bytes(2, "big"))
        blob.extend(data)
    blob.extend(b"EOF")
    return bytes(blob)


class VerifyBaseTests(unittest.TestCase):
    def setUp(self):
        self.clean = b"ABCDEF"
        self.patch = literal_patch([(1, b"xy")])
        self.patched = b"AxyDEF"
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.rom = self.root / "clean.gba"
        self.patch_path = self.root / "patch.ips"
        self.base_hash = self.root / "base.sha1"
        self.patch_hash = self.root / "patch.sha1"
        self.output = self.root / "out.gba"
        self.rom.write_bytes(self.clean)
        self.patch_path.write_bytes(self.patch)
        self.base_hash.write_text(verify_base.sha1(self.patched) + "  out.gba\n")
        self.patch_hash.write_text(verify_base.sha1(self.patch) + "  patch.ips\n")

    def tearDown(self):
        self.temp.cleanup()

    def args(self, *extra):
        return [
            "--rom", str(self.rom),
            "--patch", str(self.patch_path),
            "--base-sha1", str(self.base_hash),
            "--patch-sha1", str(self.patch_hash),
            "--output", str(self.output),
            *extra,
        ]

    def run_main(self, *extra):
        with mock.patch.object(verify_base, "CLEAN_CRC32", verify_base.crc32(self.clean)), \
             mock.patch.object(verify_base, "CLEAN_SHA1", verify_base.sha1(self.clean)), \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return verify_base.main(self.args(*extra))

    def test_reconstructs_and_verifies_output(self):
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(self.output.read_bytes(), self.patched)

    def test_no_write_still_checks_reconstruction(self):
        self.assertEqual(self.run_main("--no-write"), 0)
        self.assertFalse(self.output.exists())

    def test_bad_clean_base_is_rejected_before_patch(self):
        self.rom.write_bytes(b"ABCDEG")
        with mock.patch.object(verify_base, "CLEAN_CRC32", verify_base.crc32(self.clean)), \
             mock.patch.object(verify_base, "CLEAN_SHA1", verify_base.sha1(self.clean)):
            with self.assertRaises(verify_base.VerificationError):
                verify_base.main(self.args())
        self.assertFalse(self.output.exists())

    def test_patch_hash_mismatch_is_rejected(self):
        self.patch_hash.write_text("0" * 40 + "\n")
        with self.assertRaises(verify_base.VerificationError):
            self.run_main()
        self.assertFalse(self.output.exists())

    def test_corrupt_and_partial_ips_do_not_write_output(self):
        for malformed in (b"PATCH\x00\x00", self.patch[:-1], self.patch + b"trailing"):
            with self.subTest(malformed=malformed):
                self.patch_path.write_bytes(malformed)
                self.patch_hash.write_text(verify_base.sha1(malformed) + "\n")
                with self.assertRaises(IpsError):
                    self.run_main()
                self.assertFalse(self.output.exists())

    def test_rom_in_inputs_are_preferred(self):
        old_cwd = Path.cwd()
        try:
            os.chdir(self.root)
            (self.root / "rom" / "in").mkdir(parents=True)
            (self.root / "rom" / "in" / "base.gba").write_bytes(b"rom-in")
            (self.root / "rom" / "in" / "mmz3ex.ips").write_bytes(b"patch-in")
            (self.root / "Mega Man Zero 3 (USA).gba").write_bytes(b"root")
            (self.root / "z3-ex.ips").write_bytes(b"root-patch")
            args = verify_base.parse_args([])
            self.assertEqual(args.rom, Path("rom/in/base.gba"))
            self.assertEqual(args.patch, Path("rom/in/mmz3ex.ips"))
        finally:
            os.chdir(old_cwd)


if __name__ == "__main__":
    unittest.main()
