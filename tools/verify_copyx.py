#!/usr/bin/env python3
"""Verificación estática, de solo lectura, de los recursos Copy X en USA.

No escribe el ROM, no instala hooks y no intenta validar el boot.  Las fuentes
JP se usan para reconstruir los blobs; las direcciones USA se comprueban en el
archivo indicado.  Las direcciones de RAM se reportan aparte porque este script
no ejecuta la ROM.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
import struct
import sys

try:
    from .lz77 import Lz77Error, decompress_lz77
    from .png import PngError, pack_gba_4bpp_tiles, palette_gba_bytes, read_png
except ImportError:  # ejecución como `python3 tools/verify_copyx.py`
    from lz77 import Lz77Error, decompress_lz77
    from png import PngError, pack_gba_4bpp_tiles, palette_gba_bytes, read_png


CPU_BASE = 0x08000000
GRAPHIC_TABLE = 0x004CAE90
GRAPHIC_COUNT = 22
GRAPHIC_STRIDE = 20
OBJECT_GRAPHIC_TABLE = 0x005D78F8
OBJECT_COPY_X_IDS = tuple(range(91, 98))
OBJECT_COPY_X_NAMES = {
    91: "fire_shot",
    92: "elec_shot",
    93: "normal_shot",
    94: "sliding_spark",
    95: "charge_effect",
    96: "reflect_laser",
    97: "97",
}
BOSS_FN_TABLE = 0x0035E0E8
BOSS_COPY_X = 15
COPY_X_ROUTINE = 0x0036031C
HITBOX_TABLE = 0x003603E0
HITBOX_COUNT = 10
ANIMATION_TABLE = 0x003B54FC
COPY_X_ANIMATIONS = 0x003B802C
ANIMATION_COUNT = 31
METASPRITE_TABLE = 0x003A0AE0
COPY_X_METASPRITES = 0x003B0E84
METASPRITE_COUNT = 99
UPDATE_TABLE = 0x00360330
UPDATE_COUNT = 39
DEAD_TABLE = 0x003603CC
DEAD_COUNT = 5

# USA X-2 stage/script data.  These are file offsets for static signatures,
# not runtime addresses or permission to modify game state.  The stage table is
# still a candidate identification: entry 10 is checked, but no code reference
# or runtime stage transition is asserted here.
STAGE_SCRIPT_LIST = 0x00349844
STAGE_SCRIPT_COUNT = 18
STAGE_AREA_X2 = 10
AREA_X2_SCRIPT_LIST = 0x00351B08
AREA_X2_SCRIPT_COUNT = 13
AREA_X2_CAMERA_TEMPLATES = 0x00351018
AREA_X2_ACTOR_TEMPLATES = 0x00351070
AREA_X2_PLAYER_ACTOR = 0x003510A0
AREA_X2_COPY_X_ACTOR = 0x003510B0
AREA_X2_HOLOGRAM_ACTOR = 0x003510D0
AREA_X2_BOSS_CAMERA = 0x00351044
AREA_X2_SCRIPT_OFFSETS = (
    0x003510E0, 0x00351168, 0x003511C8, 0x00351220,
    0x00351278, 0x003512D8, 0x003513D8, 0x003514C8,
    0x00351588, 0x00351770, 0x00351798, 0x00351A08,
    0x00351A80,
)
# Counts include the terminating END command.  They are observed USA layout
# signatures, not assertions about how the scripts behave at runtime.
AREA_X2_COMMAND_COUNTS = {5: 32, 6: 30, 7: 24, 8: 61, 9: 5, 10: 78}

# Los literales del init/update de USA, leídos directamente de sus pools.
OBJECT_GRAPHICS = 0x085D78F8
OBJECT_TILENUMS = 0x0202FA10
OBJECT_PALIDS = 0x0202F810
STAGE_RUN = 0x020301A0


class CopyXVerificationError(RuntimeError):
    pass


@dataclass(frozen=True)
class GraphicRecord:
    offset: int
    source: int
    size: int
    tile_id: int
    rowsize: int
    props: int
    palette_source: int
    palette_size: int
    palette_lz: int
    palette_dst: int

    @property
    def tile_offset(self) -> int:
        return self.offset + self.source

    @property
    def palette_offset(self) -> int:
        return self.offset + 12 + self.palette_source


@dataclass(frozen=True)
class ScriptCommand:
    """One 8-byte ScriptCmd; arg is the signed 16-bit field from vm.h."""

    offset: int
    op: int
    status: int
    arg: int
    work: int

    @property
    def fields(self) -> tuple[int, int, int, int]:
        return (self.op, self.status, self.arg, self.work)


@dataclass(frozen=True)
class ActorTemplate:
    """USA ScriptActorTemplate fields, including its two zero padding bytes."""

    kind: tuple[int, int, int, int]
    coords: tuple[int, int]
    xflip: int
    yflip: int

    def pack(self) -> bytes:
        return struct.pack("<4BiiBB2x", *self.kind, *self.coords, self.xflip, self.yflip)


@dataclass(frozen=True)
class CameraTemplate:
    """The 44-byte CameraTemplate layout used by the JP reference."""

    mode: int
    chase_mode: int
    target_idx: int
    padding: int
    target: tuple[int, int]
    force_scroll: tuple[int, int]
    deltas: tuple[int, int, int, int]
    bounds_x: tuple[int, int]
    bounds_y: tuple[int, int]

    def pack(self) -> bytes:
        return struct.pack(
            "<4Biiiihhhhiiii",
            self.mode, self.chase_mode, self.target_idx, self.padding,
            *self.target, *self.force_scroll, *self.deltas,
            *self.bounds_x, *self.bounds_y,
        )


def q8(value: int) -> int:
    """Convert a pixel coordinate to the game's 8.8 fixed-point value."""
    return value * 256


def u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def parse_graphic_record(data: bytes, offset: int) -> GraphicRecord:
    if offset < 0 or offset + GRAPHIC_STRIDE > len(data):
        raise CopyXVerificationError(f"registro gráfico fuera del ROM: 0x{offset:X}")
    source = struct.unpack_from("<i", data, offset)[0]
    packed = u32(data, offset + 4)
    palette_source = struct.unpack_from("<i", data, offset + 12)[0]
    return GraphicRecord(
        offset=offset,
        source=source,
        size=packed & 0x3FFFFF,
        tile_id=packed >> 22,
        rowsize=u16(data, offset + 8),
        props=u16(data, offset + 10),
        palette_source=palette_source,
        palette_size=u16(data, offset + 16),
        palette_lz=data[offset + 18],
        palette_dst=data[offset + 19],
    )


def parse_graphic_header(path: Path) -> list[dict[str, int]]:
    text = path.read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^CopyX(\d+):", text)
    # split deja [preámbulo, índice, bloque, índice, bloque, ...]
    result: list[dict[str, int]] = []
    for index in range(1, len(blocks), 2):
        number = int(blocks[index])
        block = blocks[index + 1]
        graphic = re.search(
            r"graphic\s+BPP4,\s*src=\S+,\s*size=(\d+),\s*tile=(\d+),\s*rowsize=(\d+)",
            block,
        )
        palette = re.search(r"palette\s+src=\S+,\s*size=(\d+),\s*dst=(\d+)", block)
        if graphic is None or palette is None:
            raise CopyXVerificationError(f"cabecera JP incompleta para CopyX{number}")
        size, tile, rowsize = map(int, graphic.groups())
        palette_size, palette_dst = map(int, palette.groups())
        result.append(
            {
                "index": number,
                "size": size,
                "tile_id": tile,
                "rowsize": rowsize,
                "palette_size": palette_size,
                "palette_dst": palette_dst,
            }
        )
    if [entry["index"] for entry in result] != list(range(GRAPHIC_COUNT)):
        raise CopyXVerificationError("la cabecera JP no contiene los 22 sheets 0..21")
    return result


def parse_object_header(path: Path) -> dict[int, dict[str, int | str]]:
    """Lee los records OM91..OM97 del ensamblador JP de objetos."""
    text = path.read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^(\w+): @ Graphic (\d+)\s*$", text)
    result: dict[int, dict[str, int | str]] = {}
    for index in range(1, len(blocks), 3):
        name, number, block = blocks[index], int(blocks[index + 1]), blocks[index + 2]
        if number not in OBJECT_COPY_X_IDS:
            continue
        graphic = re.search(
            r"graphic\s+(\S+),\s*src=\S+,\s*size=(\d+),\s*tile=(\d+),\s*rowsize=(\d+)",
            block,
        )
        palette = re.search(r"palette\s+src=\S+,\s*size=(\d+),\s*dst=(\d+)", block)
        if graphic is None or palette is None:
            raise CopyXVerificationError(f"cabecera JP incompleta para objeto {number}")
        props, size, tile, rowsize = graphic.groups()
        palette_size, palette_dst = map(int, palette.groups())
        result[number] = {
            "name": name,
            "props": props,
            "size": int(size),
            "tile_id": int(tile),
            "rowsize": int(rowsize),
            "palette_size": palette_size,
            "palette_dst": palette_dst,
        }
    if set(result) != set(OBJECT_COPY_X_IDS):
        raise CopyXVerificationError("no se encontraron todos los gráficos OM91..OM97")
    return result


def parse_animation_source(path: Path) -> list[bytes]:
    text = path.read_text(encoding="utf-8")
    pointer_count = len(re.findall(r"\.4byte\s+\.Lcopy_x_anim\d+", text))
    if pointer_count != ANIMATION_COUNT:
        raise CopyXVerificationError(f"se esperaban {ANIMATION_COUNT} animaciones; hay {pointer_count}")
    commands: dict[int, bytearray] = {}
    current: int | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        label = re.match(r"\.Lcopy_x_anim(\d+):", line)
        if label:
            current = int(label.group(1))
            commands[current] = bytearray()
            continue
        if current is None:
            continue
        frame = re.match(r"ac_frame\s+idx=(\d+),\s*duration=(\d+)", line)
        if frame:
            commands[current].extend((int(frame.group(1)), int(frame.group(2))))
            continue
        goto = re.match(r"ac_goto\s+(?:idx=)?(\d+)", line)
        if goto:
            commands[current].extend((int(goto.group(1)), 0xFE))
            continue
        if line == "ac_end":
            commands[current].extend((0, 0xFF))
    if sorted(commands) != list(range(ANIMATION_COUNT)):
        raise CopyXVerificationError("falta una secuencia de animación JP")
    return [bytes(commands[index]) for index in range(ANIMATION_COUNT)]


SpriteSize = {
    "SPR_8x8": 0,
    "SPR_16x16": 1,
    "SPR_32x32": 2,
    "SPR_64x64": 3,
    "SPR_16x8": 4,
    "SPR_32x8": 5,
    "SPR_32x16": 6,
    "SPR_64x32": 7,
    "SPR_8x16": 8,
    "SPR_8x32": 9,
    "SPR_16x32": 10,
    "SPR_32x64": 11,
}


def parse_metasprite_source(path: Path) -> bytes:
    text = path.read_text(encoding="utf-8")
    entries: list[tuple[int, int, int]] = []
    for match in re.finditer(
        r"(?m)^\s*metasprite\s+\.Lcopy_x_(\d+),\s*count=(\d+)(?:,\s*sheet=(\d+))?",
        text,
    ):
        entries.append((int(match.group(1)), int(match.group(2)), int(match.group(3) or 0)))
    if [entry[0] for entry in entries] != list(range(METASPRITE_COUNT)):
        raise CopyXVerificationError("la tabla JP de metasprites no contiene 0..98")
    subsprites: dict[int, bytearray] = {}
    current: int | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        label = re.match(r"\.Lcopy_x_(\d+):", line)
        if label:
            current = int(label.group(1))
            subsprites[current] = bytearray()
            continue
        if current is None or not line.startswith("subsprite "):
            continue
        match = re.match(
            r"subsprite\s+(\S+)(?:,\s*(XFLIP\|YFLIP|XFLIP|YFLIP))?,\s*"
            r"tile=(\d+),\s*x=(-?\d+),\s*y=(-?\d+)",
            line,
        )
        if match is None:
            raise CopyXVerificationError(f"subsprite JP no reconocido: {line}")
        size, flip, tile, x, y = match.groups()
        flip_value = 3 if flip == "XFLIP|YFLIP" else 1 if flip == "XFLIP" else 2 if flip == "YFLIP" else 0
        attributes = int(tile) | (flip_value << 10) | (SpriteSize[size] << 12)
        subsprites[current].extend(struct.pack("<HBB", attributes, int(x) & 0xFF, int(y) & 0xFF))
    if set(subsprites) != {entry[0] for entry in entries}:
        raise CopyXVerificationError("labels de subsprites y metasprites JP no coinciden")
    offset = 4 * len(entries)
    table = bytearray()
    body = bytearray()
    for number, count, sheet in entries:
        table.extend(struct.pack("<HBB", offset, count, sheet))
        body.extend(subsprites[number])
        offset += len(subsprites[number])
    return bytes(table + body)


def hitbox_blob() -> bytes:
    """Reconstruye sCopyXHitboxDefs[10] desde src/boss/copy_x.c (líneas 1609..1718)."""
    def record(kind: int, remaining: int, rect: tuple[int, int, int, int], *, hurt: bool = False,
               block: bool = False, metal: bool = False, no_damage: bool = False) -> bytes:
        if hurt:
            attributes = b"\xff\xff\xff\xff"
            layer = 0xFFFFFFFF if no_damage else 0
        else:
            attributes = bytes((0, 0, 4 if block else 0, 0))
            layer = 1
        values = tuple(value * 256 for value in rect)
        return (
            struct.pack("<BBBB", kind, 1, 2, 2)
            + attributes
            + bytes((5, 1 if metal else 0, 0, remaining))
            + struct.pack("<I", layer)
            + struct.pack("<hhhh", *values)
        )

    records = [
        record(0, 1, (0, -18, 16, 36)),
        record(1, 0, (0, -18, 16, 36), hurt=True),
        record(0, 1, (12, -24, 8, 20)),
        record(1, 0, (12, -24, 8, 20), hurt=True),
        record(0, 1, (0, -18, 16, 36), block=True, metal=True),
        record(1, 0, (0, -18, 16, 36), hurt=True, metal=True, no_damage=True),
        record(0, 1, (12, -24, 8, 20), block=True, metal=True),
        record(1, 0, (12, -24, 8, 20), hurt=True, metal=True, no_damage=True),
        record(0, 1, (8, -8, 8, 16)),
        record(1, 0, (8, -8, 8, 16), hurt=True),
    ]
    return b"".join(records)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise CopyXVerificationError(message)


def parse_script_commands(data: bytes, offset: int, max_commands: int = 1024) -> list[ScriptCommand]:
    """Read complete 8-byte commands through END, without executing them."""
    if offset < 0 or offset + 8 > len(data) or max_commands < 1:
        raise CopyXVerificationError(f"script fuera del ROM: 0x{offset:X}")
    commands: list[ScriptCommand] = []
    for index in range(max_commands):
        position = offset + index * 8
        if position + 8 > len(data):
            raise CopyXVerificationError(f"script truncado en 0x{position:X}")
        op, status, arg, work = struct.unpack_from("<BBhI", data, position)
        command = ScriptCommand(position, op, status, arg, work)
        commands.append(command)
        if op == 0xFF:
            if (status, arg, work) != (0, 0, 0):
                raise CopyXVerificationError(f"END no nulo en 0x{position:X}")
            return commands
    raise CopyXVerificationError(f"script sin END dentro de {max_commands} comandos: 0x{offset:X}")


def parse_actor_template(data: bytes, offset: int) -> ActorTemplate:
    if offset < 0 or offset + 16 > len(data):
        raise CopyXVerificationError(f"actor template fuera del ROM: 0x{offset:X}")
    values = struct.unpack_from("<4BiiBB2x", data, offset)
    return ActorTemplate(
        kind=(values[0], values[1], values[2], values[3]),
        coords=(values[4], values[5]),
        xflip=values[6],
        yflip=values[7],
    )


def parse_camera_template(data: bytes, offset: int) -> CameraTemplate:
    if offset < 0 or offset + 44 > len(data):
        raise CopyXVerificationError(f"camera template fuera del ROM: 0x{offset:X}")
    values = struct.unpack_from("<4Biiiihhhhiiii", data, offset)
    return CameraTemplate(
        mode=values[0], chase_mode=values[1], target_idx=values[2], padding=values[3],
        target=(values[4], values[5]), force_scroll=(values[6], values[7]),
        deltas=(values[8], values[9], values[10], values[11]),
        bounds_x=(values[12], values[13]), bounds_y=(values[14], values[15]),
    )


def verify_x2(data: bytes) -> list[str]:
    """Check the observed USA X-2 tables and templates; never execute them."""
    messages: list[str] = []
    required_end = max(
        STAGE_SCRIPT_LIST + STAGE_SCRIPT_COUNT * 4,
        AREA_X2_SCRIPT_LIST + AREA_X2_SCRIPT_COUNT * 4,
        AREA_X2_ACTOR_TEMPLATES + 7 * 16,
    )
    require(len(data) >= required_end, "ROM demasiado corta para las tablas X-2")
    require(len(AREA_X2_SCRIPT_OFFSETS) == AREA_X2_SCRIPT_COUNT, "conteo de scripts X-2")

    stage_pointers = [u32(data, STAGE_SCRIPT_LIST + i * 4) for i in range(STAGE_SCRIPT_COUNT)]
    for index, pointer in enumerate(stage_pointers):
        require(CPU_BASE <= pointer < CPU_BASE + len(data), f"stage script list {index}: puntero")
    require(
        stage_pointers[STAGE_AREA_X2] == CPU_BASE + AREA_X2_SCRIPT_LIST,
        "stage table candidate entry 10 no apunta a la tabla X-2",
    )
    for index, expected in enumerate(AREA_X2_SCRIPT_OFFSETS):
        require(
            u32(data, AREA_X2_SCRIPT_LIST + index * 4) == CPU_BASE + expected,
            f"X-2 script pointer {index}",
        )
    messages.append(
        f"X-2 tables: candidate stage=0x{STAGE_SCRIPT_LIST:08X}, "
        f"entry {STAGE_AREA_X2}->0x{AREA_X2_SCRIPT_LIST:08X}, "
        f"{AREA_X2_SCRIPT_COUNT} script pointers OK (static)"
    )

    zero_camera = CameraTemplate(
        mode=6, chase_mode=8, target_idx=0, padding=0,
        target=(0, 0), force_scroll=(0, 0), deltas=(0, 0, 0, 0),
        bounds_x=(0, q8(15360)), bounds_y=(0, q8(10240)),
    )
    boss_camera = CameraTemplate(
        mode=6, chase_mode=8, target_idx=0, padding=0,
        target=(0, 0), force_scroll=(0, 0), deltas=(0, 0, 0, 0),
        bounds_x=(q8(4144), q8(4448)), bounds_y=(0, q8(10240)),
    )
    for index, expected in enumerate((zero_camera, boss_camera)):
        offset = AREA_X2_CAMERA_TEMPLATES + index * 44
        actual = parse_camera_template(data, offset)
        require(actual == expected, f"X-2 camera {index}: fields")
        require(data[offset : offset + 44] == expected.pack(), f"X-2 camera {index}: exact bytes")
    messages.append("X-2 cameras: 2 templates, 44 bytes each, exact fields/bytes OK")

    expected_actors = (
        ActorTemplate((0, 0, 0, 0), (q8(352), q8(2528)), 1, 0),
        ActorTemplate((0, 0, 0, 0), (q8(3952), q8(2032)), 1, 0),
        ActorTemplate((0, 0, 0, 0), (q8(3952), q8(448)), 1, 0),
        ActorTemplate((0, 0, 0, 0), (q8(4192), q8(448)), 1, 0),
        ActorTemplate((2, 15, 0, 0), (q8(4336), q8(448)), 0, 0),
        ActorTemplate((6, 21, 57, 0), (q8(4264), q8(448)), 1, 0),
        ActorTemplate((6, 21, 57, 1), (q8(4264), q8(448)), 0, 0),
    )
    for index, expected in enumerate(expected_actors):
        offset = AREA_X2_ACTOR_TEMPLATES + index * 16
        actual = parse_actor_template(data, offset)
        require(actual == expected, f"X-2 actor {index}: fields")
        require(data[offset : offset + 16] == expected.pack(), f"X-2 actor {index}: exact bytes")
    messages.append("X-2 actors: 7 templates, 16 bytes each, exact fields/bytes OK")

    def read_script(index: int) -> list[ScriptCommand]:
        commands = parse_script_commands(data, AREA_X2_SCRIPT_OFFSETS[index])
        require(len(commands) == AREA_X2_COMMAND_COUNTS[index], f"X-2 script {index}: command count")
        require(commands[-1].fields == (0xFF, 0, 0, 0), f"X-2 script {index}: END")
        return commands

    def fields(commands: list[ScriptCommand]) -> list[tuple[int, int, int, int]]:
        return [command.fields for command in commands]

    entry_prefix = [
        (0x18, 1, 0, 0),
        (0x0B, 1, 0, CPU_BASE + AREA_X2_COPY_X_ACTOR),
        (0x09, 2, 0, 0x10),
        (0x01, 0, 0, 0),
        (0x1F, 0, 28, 0),
    ]
    for index in (5, 6):
        commands = read_script(index)
        require(fields(commands[:5]) == entry_prefix, f"X-2 script {index}: entry prefix")
    messages.append("X-2 scripts 5/6: STOP_BGM, SPAWN slot 1, cutscene 28 prefix OK")

    resume_prefix = [
        (0x1C, 3, 0, q8(480)),
        (0x0B, 0, 0, CPU_BASE + AREA_X2_PLAYER_ACTOR),
        (0x0B, 1, 0, CPU_BASE + AREA_X2_COPY_X_ACTOR),
        (0x04, 0, 0, CPU_BASE + AREA_X2_BOSS_CAMERA),
    ]
    require(fields(read_script(7)[:4]) == resume_prefix, "X-2 script 7: resume prefix")
    messages.append("X-2 script 7: checkpoint spawn/camera prefix OK")

    victory = read_script(8)
    require(victory[6].fields == (0x1F, 0, 29, 0), "X-2 script 8: cutscene 29")
    require(fields(victory[54:56]) == [(0x22, 0, 0, 0), (0x22, 1, 0, 0)],
            "X-2 script 8: result-screen commands")
    result = fields(read_script(9))
    require(result == [
        (0x06, 0, 5, 0xFFFF),
        (0x22, 0, 0, 0),
        (0x22, 1, 0, 0),
        (0x1E, 0, 0, 0),
        (0xFF, 0, 0, 0),
    ], "X-2 script 9: result flow")
    messages.append("X-2 scripts 8/9: victory/result command alignment OK")

    post_result_prefix = [
        (0x1E, 1, 0, 0),
        (0x1F, 0, 30, 0),
        (0x0B, 0, 0, CPU_BASE + AREA_X2_PLAYER_ACTOR),
        (0x0B, 3, 0, CPU_BASE + AREA_X2_HOLOGRAM_ACTOR),
        (0x04, 0, 0, CPU_BASE + AREA_X2_BOSS_CAMERA),
    ]
    require(fields(read_script(10)[:5]) == post_result_prefix, "X-2 script 10: post-result prefix")
    messages.append("X-2 script 10: post-result/cutscene 30 prefix OK")
    return messages


def verify_rom(data: bytes, reference: Path) -> list[str]:
    messages: list[str] = []
    require(len(data) > GRAPHIC_TABLE + GRAPHIC_COUNT * GRAPHIC_STRIDE, "ROM demasiado corto")
    expected_headers = parse_graphic_header(reference / "sprites/chara/copy_x/sheet/header.inc")
    expected_objects = parse_object_header(reference / "src/data/graphic_table/sprite_object.s")
    animations = parse_animation_source(reference / "sprites/chara/copy_x/animations.inc")
    metasprites = parse_metasprite_source(reference / "sprites/chara/copy_x/metasprite.inc")
    hitboxes = hitbox_blob()

    for expected in expected_headers:
        index = expected["index"]
        record = parse_graphic_record(data, GRAPHIC_TABLE + index * GRAPHIC_STRIDE)
        require(record.size == expected["size"], f"graphic {index}: size")
        require(record.rowsize == expected["rowsize"], f"graphic {index}: rowsize")
        require(record.tile_id == expected["tile_id"] == 512, f"graphic {index}: tileId")
        require(record.props == 0x20, f"graphic {index}: props/BPP4")
        require(record.palette_size == expected["palette_size"] == 32, f"graphic {index}: palette size")
        require(record.palette_dst == expected["palette_dst"] == 4, f"graphic {index}: palette dst")
        require(record.palette_lz == 0, f"graphic {index}: palette LZ")
        require(record.palette_offset == record.tile_offset + record.size, f"graphic {index}: layout")
        image = read_png(reference / f"sprites/chara/copy_x/sheet/{index}.png")
        generated = pack_gba_4bpp_tiles(image)
        require(len(generated) >= record.size, f"graphic {index}: tile payload corto")
        require(data[record.tile_offset : record.tile_offset + record.size] == generated[: record.size],
                f"graphic {index}: tile bytes")
        require(not any(generated[record.size :]), f"graphic {index}: sufijo no vacío omitido")
        require(data[record.palette_offset : record.palette_offset + record.palette_size]
                == palette_gba_bytes(image), f"graphic {index}: palette bytes")
        messages.append(
            f"graphic {index:2}: record=0x{record.offset:08X} tile=0x{record.tile_offset:08X} "
            f"size={record.size} palette=0x{record.palette_offset:08X} OK"
        )

    for object_id in OBJECT_COPY_X_IDS:
        expected = expected_objects[object_id]
        record = parse_graphic_record(data, OBJECT_GRAPHIC_TABLE + object_id * GRAPHIC_STRIDE)
        require(record.size == expected["size"], f"object {object_id}: compressed size")
        require(record.rowsize == expected["rowsize"], f"object {object_id}: rowsize")
        require(record.tile_id == expected["tile_id"], f"object {object_id}: tileId")
        require(record.props == 0x22 and expected["props"] == "LZ77|BPP4", f"object {object_id}: props")
        require(record.palette_size == expected["palette_size"] == 32, f"object {object_id}: palette size")
        require(record.palette_dst == expected["palette_dst"], f"object {object_id}: palette dst")
        require(record.palette_lz == 0, f"object {object_id}: palette LZ")
        require(record.palette_offset == record.tile_offset + record.size, f"object {object_id}: layout")
        compressed = data[record.tile_offset : record.tile_offset + record.size]
        raw = decompress_lz77(compressed)
        image = read_png(reference / f"sprites/object/copy_x/{OBJECT_COPY_X_NAMES[object_id]}/sheet.png")
        generated = pack_gba_4bpp_tiles(image)
        require(len(raw) <= len(generated), f"object {object_id}: raw payload corto")
        require(raw == generated[: len(raw)], f"object {object_id}: descomprimido")
        require(not any(generated[len(raw) :]), f"object {object_id}: sufijo no vacío omitido")
        require(data[record.palette_offset : record.palette_offset + record.palette_size]
                == palette_gba_bytes(image), f"object {object_id}: palette bytes")
        messages.append(
            f"object {object_id}: record=0x{record.offset:08X} tile=0x{record.tile_offset:08X} "
            f"compressed={record.size} raw={len(raw)} palette=0x{record.palette_offset:08X} OK"
        )

    # Literals PC-relative observed in CopyX_Init/Update/Die and the callback.
    code_literals = {
        0x0005565C: OBJECT_GRAPHICS,
        0x00055660: OBJECT_TILENUMS,
        0x00055668: OBJECT_PALIDS,
        0x0005567C: 0x0000B319,  # MOTION(CM179_COPY_X, 25)
        0x00055680: CPU_BASE + HITBOX_TABLE,
        0x00055684: 0x080577D5,
        0x00055688: CPU_BASE + BOSS_FN_TABLE,
        0x00055704: STAGE_RUN,
        0x00055708: CPU_BASE + BOSS_FN_TABLE,
        0x000557B8: CPU_BASE + UPDATE_TABLE,
        0x000557DC: CPU_BASE + DEAD_TABLE,
        0x00057800: 0x0202F5C0,
        0x000071D0: 0x020002A4,
    }
    for literal_offset, expected in code_literals.items():
        require(u32(data, literal_offset) == expected, f"literal 0x{literal_offset:08X}")
    messages.append(f"code literals: {len(code_literals)} OK (RAM no runtime)")
    code_signatures = {
        0x000553C0: bytes.fromhex("f0 b5 57 46 4e 46 45 46"),
        # CopyX_Init: ldr r1, =sCopyXHitboxDefs (pool 0x55680); adds r0,r7,#0;
        # movs r2,#0x40 (HP=64); bl ResetBossBody (0x0803D3D4).
        # The following ldr at 0x5558E loads the callback from pool 0x55684.
        0x00055584: bytes.fromhex("3e 49 38 1c 40 22 e7 f7 23 ff"),
        # Stores used by the JP BossCopyX layout: modeChangeHp=60 at +0xD8
        # and counterHp=48 at +0xDD. This is byte evidence, not runtime proof.
        0x000555F0: bytes.fromhex("0e 31 3c 20 08 80 05 31 30 20 08 70"),
        # sCopyXUpdates[2] (CopyX_ChooseNextMode en JP): compare modeChangeHp
        # with body HP, call 0x0805791C, set mode[2], then store HP - 8.
        0x0005595C: bytes.fromhex(
            "2f 1c d8 37 00 20 39 5e 00 22 a0 5e 81 42 08 dd "
            "28 1c 01 f0 d5 ff 01 20 a8 73 20 88 08 38 38 80 bc e0"
        ),
        0x0005568C: bytes.fromhex("70b5041c261c8c36"),
        0x000557BC: bytes.fromhex("10b5041c01f0"),
        0x000577D4: bytes.fromhex("00b5021c5069"),
    }
    for offset, signature in code_signatures.items():
        require(data[offset : offset + len(signature)] == signature, f"firma Thumb 0x{offset:08X}")
    messages.append(f"Thumb signatures: {len(code_signatures)} OK")

    # Punteros de las tablas generales: el graphic usa SELF_REL_PTR; los otros,
    # punteros absolutos de ROM.
    # En la tabla de offsets el puntero está en 0x3B8F58, no en el registro.
    graphic_pointer = 0x003B8F58
    require(graphic_pointer + struct.unpack_from("<i", data, graphic_pointer)[0] == GRAPHIC_TABLE,
            "gCharaGraphicOffsets[179] no apunta a la tabla Copy X")
    require(u32(data, ANIMATION_TABLE + 179 * 4) == CPU_BASE + COPY_X_ANIMATIONS,
            "gCharaAnimationsTable[179]")
    require(u32(data, METASPRITE_TABLE + 179 * 4) == CPU_BASE + COPY_X_METASPRITES,
            "gCharaMetaspriteTable[179]")

    require(data[HITBOX_TABLE : HITBOX_TABLE + len(hitboxes)] == hitboxes, "sCopyXHitboxDefs")
    messages.append(f"hitboxes: 0x{HITBOX_TABLE:08X}, {HITBOX_COUNT} registros OK")

    for index, command in enumerate(animations):
        pointer = u32(data, COPY_X_ANIMATIONS + index * 4)
        require(CPU_BASE <= pointer < CPU_BASE + len(data), f"animación {index}: puntero")
        target = pointer - CPU_BASE
        require(data[target : target + len(command)] == command, f"animación {index}: comandos")
    messages.append(f"animations: 0x{COPY_X_ANIMATIONS:08X}, {ANIMATION_COUNT} punteros OK")
    require(data[COPY_X_METASPRITES : COPY_X_METASPRITES + len(metasprites)] == metasprites,
            "blob de metasprites Copy X")
    messages.append(f"metasprites: 0x{COPY_X_METASPRITES:08X}, {METASPRITE_COUNT} entradas OK")

    require(u32(data, BOSS_FN_TABLE + BOSS_COPY_X * 4) == CPU_BASE + COPY_X_ROUTINE,
            "gBossFnTable[BOSS_COPY_X]")
    expected_routine = (0x080553C1, 0x0805568D, 0x080557BD, 0x0803D375, 0x080071B1)
    actual_routine = tuple(u32(data, COPY_X_ROUTINE + i * 4) for i in range(5))
    require(actual_routine == expected_routine, "gCopyXRoutine: punteros")
    messages.append(f"boss: table=0x{BOSS_FN_TABLE:08X} routine=0x{COPY_X_ROUTINE:08X} OK")
    for table, count, name in ((UPDATE_TABLE, UPDATE_COUNT, "updates"), (DEAD_TABLE, DEAD_COUNT, "deads")):
        for index in range(count):
            pointer = u32(data, table + index * 4)
            require(CPU_BASE <= pointer < CPU_BASE + len(data) and pointer & 1, f"{name}[{index}]: puntero Thumb")
        messages.append(f"{name}: 0x{table:08X}, {count} punteros Thumb OK")

    # Estos valores son literales observables en el código USA.  No se afirma
    # que el allocador o el estado runtime hayan sido probados.
    messages.append(
        f"RAM literals (no runtime): object tiles=0x{OBJECT_TILENUMS:08X} "
        f"object pals=0x{OBJECT_PALIDS:08X} stageRun=0x{STAGE_RUN:08X}"
    )
    messages.extend(verify_x2(data))
    return messages


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=Path("Mega Man Zero 3 (USA).gba"))
    parser.add_argument("--patched-rom", type=Path, help="también verifica este ROM, sin modificarlo")
    parser.add_argument("--reference", type=Path, default=Path("ref/rmz3"))
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    paths = [args.rom] + ([args.patched_rom] if args.patched_rom else [])
    try:
        for path in paths:
            data = path.read_bytes()
            messages = verify_rom(data, args.reference)
            if not args.quiet:
                print(f"== {path} ==")
                print("\n".join(messages))
            print(f"{path}: Copy X estático OK ({len(messages)} comprobaciones)")
    except (OSError, CopyXVerificationError, PngError, Lz77Error, struct.error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
