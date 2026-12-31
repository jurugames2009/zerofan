import struct
import tempfile
import unittest
from pathlib import Path

from tools.verify_copyx import (
    ANIMATION_COUNT,
    METASPRITE_COUNT,
    ActorTemplate,
    CameraTemplate,
    CopyXVerificationError,
    hitbox_blob,
    parse_actor_template,
    parse_animation_source,
    parse_camera_template,
    parse_graphic_record,
    parse_metasprite_source,
    parse_script_commands,
)


class CopyXStructureTests(unittest.TestCase):
    def test_graphic_record_uses_self_relative_pointers(self):
        offset = 0x1000
        data = bytearray(offset + 20)
        struct.pack_into("<i", data, offset, 0x20)
        struct.pack_into("<I", data, offset + 4, 0x1234 | (512 << 22))
        struct.pack_into("<HH", data, offset + 8, 0x56, 0x20)
        struct.pack_into("<i", data, offset + 12, -4)
        struct.pack_into("<HBB", data, offset + 16, 32, 0, 4)
        record = parse_graphic_record(bytes(data), offset)
        self.assertEqual((record.size, record.tile_id, record.rowsize, record.props), (0x1234, 512, 0x56, 0x20))
        self.assertEqual(record.tile_offset, 0x1020)
        self.assertEqual(record.palette_offset, 0x1008)
        self.assertEqual((record.palette_size, record.palette_lz, record.palette_dst), (32, 0, 4))

    def test_hitbox_no_damage_is_only_on_metal_hurt_records(self):
        blob = hitbox_blob()
        self.assertEqual(len(blob), 10 * 24)
        for index in (1, 3, 9):
            self.assertEqual(struct.unpack_from("<I", blob, index * 24 + 12)[0], 0)
        for index in (5, 7):
            self.assertEqual(struct.unpack_from("<I", blob, index * 24 + 12)[0], 0xFFFFFFFF)

    def test_animation_source_reconstructs_all_commands(self):
        lines = [f"\t.4byte .Lcopy_x_anim{i}" for i in range(ANIMATION_COUNT)]
        for i in range(ANIMATION_COUNT):
            lines.extend((f".Lcopy_x_anim{i}:", f"\tac_frame idx={i}, duration=1", "\tac_end"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "animations.inc"
            path.write_text("\n".join(lines), encoding="utf-8")
            commands = parse_animation_source(path)
        self.assertEqual(len(commands), ANIMATION_COUNT)
        self.assertEqual(commands[0], bytes((0, 1, 0, 0xFF)))
        self.assertEqual(commands[30], bytes((30, 1, 0, 0xFF)))

    def test_metasprite_source_reconstructs_relative_offsets(self):
        lines = ["\tmetasprites gCharaMetasprite_copy_x"]
        for i in range(METASPRITE_COUNT):
            lines.append(f"\tmetasprite .Lcopy_x_{i}, count=1, sheet={i % 22}")
        for i in range(METASPRITE_COUNT):
            lines.extend((f".Lcopy_x_{i}:", "\tsubsprite SPR_8x8, tile=1, x=0, y=0"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "metasprite.inc"
            path.write_text("\n".join(lines), encoding="utf-8")
            blob = parse_metasprite_source(path)
        self.assertEqual(len(blob), METASPRITE_COUNT * 8)
        self.assertEqual(struct.unpack_from("<HBB", blob, 0), (METASPRITE_COUNT * 4, 1, 0))
        self.assertEqual(struct.unpack_from("<HBB", blob, 4), (METASPRITE_COUNT * 4 + 4, 1, 1))

    def test_script_commands_are_aligned_and_decode_signed_arg(self):
        first = struct.pack("<BBhI", 0x12, 1, -12, 0xFFD80000)
        end = struct.pack("<BBhI", 0xFF, 0, 0, 0)
        commands = parse_script_commands(first + end + b"trailing", 0)
        self.assertEqual(len(commands), 2)
        self.assertEqual(commands[0].fields, (0x12, 1, -12, 0xFFD80000))
        self.assertEqual(commands[1].offset, 8)
        self.assertEqual(commands[1].fields, (0xFF, 0, 0, 0))

    def test_script_commands_reject_truncation_and_nonzero_end(self):
        command = struct.pack("<BBhI", 0x01, 1, 0, 1)
        with self.assertRaises(CopyXVerificationError):
            parse_script_commands(command, 0)
        with self.assertRaises(CopyXVerificationError):
            parse_script_commands(command + struct.pack("<BBhI", 0xFF, 1, 0, 0), 0)
        with self.assertRaises(CopyXVerificationError):
            parse_script_commands(command + command, 0, max_commands=2)

    def test_actor_and_camera_template_layouts_round_trip(self):
        actor = ActorTemplate((2, 15, 3, 4), (-256, 512), 1, 0)
        camera = CameraTemplate(
            mode=6, chase_mode=8, target_idx=2, padding=0,
            target=(256, -512), force_scroll=(1024, 2048),
            deltas=(-1, 2, -3, 4), bounds_x=(4096, 8192), bounds_y=(-256, 16384),
        )
        self.assertEqual(len(actor.pack()), 16)
        self.assertEqual(len(camera.pack()), 44)
        actor_data = b"\0" * 4 + actor.pack()
        camera_data = b"\0" * 8 + camera.pack()
        self.assertEqual(parse_actor_template(actor_data, 4), actor)
        self.assertEqual(parse_camera_template(camera_data, 8), camera)


if __name__ == "__main__":
    unittest.main()
