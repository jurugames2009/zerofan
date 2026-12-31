#!/usr/bin/env python3
"""Propone boxes y una hoja de contactos para una hoja GIF de sprites.

Usa componentes alfa 8-conectadas, filtra ruido por área y permite overrides
umanos. No cuantiza, no importa al ROM y no confirma poses: todas las categorías
automáticas son candidatos hasta que se edite ``review.json``.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sys

try:
    from .gif import GifDocument, GifError, read_gif
    from .png import PngError, write_rgba_png
except ImportError:  # python3 tools/segment_sheet.py
    from gif import GifError, read_gif
    from png import PngError, write_rgba_png


RGBA = tuple[int, int, int, int]
BBox = tuple[int, int, int, int]  # x0, y0, x1, y1, inclusivos
CATEGORIES = ("retrato", "arco_guadaña", "orbe", "pose", "efecto_OM", "sin_clasificar")
CATEGORY_CODES = {"retrato": "R", "arco_guadaña": "A", "orbe": "O", "pose": "P", "efecto_OM": "E", "sin_clasificar": "?"}
CATEGORY_COLORS = {
    "retrato": (255, 80, 80, 255),
    "arco_guadaña": (0, 220, 255, 255),
    "orbe": (190, 80, 255, 255),
    "pose": (80, 140, 255, 255),
    "efecto_OM": (255, 210, 40, 255),
    "sin_clasificar": (180, 180, 180, 255),
}


class SheetError(ValueError):
    pass


@dataclass
class RawComponent:
    raw_id: int
    pixels: list[int]
    bbox: BBox

    @property
    def area(self) -> int:
        return len(self.pixels)


@dataclass
class Candidate:
    id: int
    bbox: BBox
    pixels: list[int]
    source_ids: list[int]
    auto_category: str
    tags: list[str]
    metrics: dict[str, int | float]
    review_category: str | None = None
    review_bbox: BBox | None = None
    suggested_category: str | None = None
    row: int = -1
    column: int = -1
    row_band: tuple[int, int] | None = None

    @property
    def area(self) -> int:
        return len(self.pixels)

    @property
    def category(self) -> str:
        return self.review_category or self.suggested_category or self.auto_category

    @property
    def display_bbox(self) -> BBox:
        return self.review_bbox or self.bbox


def _bbox_gap(a: BBox, b: BBox) -> int:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    dx = max(0, bx0 - ax1 - 1, ax0 - bx1 - 1)
    dy = max(0, by0 - ay1 - 1, ay0 - by1 - 1)
    return max(dx, dy)


def find_alpha_components(
    document: GifDocument,
    *,
    min_area: int = 16,
    merge_distance: int = 2,
) -> tuple[list[Candidate], list[dict], int]:
    """Devuelve candidatos, ruido y número de componentes rå.

    Los IDs rå se asignan en descubrimiento row-major antes del filtro. La
    unión posterior usa distancia entre boxes; no une píxeles ni poses por
    cercanía visual automática.
    """
    if min_area < 1 or merge_distance < 0:
        raise SheetError("min_area debe ser positivo y merge_distance no negativo")
    frame = document.frame(0)
    width, height = document.width, document.height
    mask = bytearray(1 if pixel[3] else 0 for pixel in frame.pixels)
    seen = bytearray(width * height)
    raw: list[RawComponent] = []
    for start in range(width * height):
        if not mask[start] or seen[start]:
            continue
        seen[start] = 1
        stack = [start]
        pixels: list[int] = []
        x0, y0, x1, y1 = width, height, -1, -1
        while stack:
            position = stack.pop()
            pixels.append(position)
            y, x = divmod(position, width)
            x0, x1 = min(x0, x), max(x1, x)
            y0, y1 = min(y0, y), max(y1, y)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if not (dx or dy):
                        continue
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < width and 0 <= yy < height:
                        neighbor = yy * width + xx
                        if mask[neighbor] and not seen[neighbor]:
                            seen[neighbor] = 1
                            stack.append(neighbor)
        raw.append(RawComponent(len(raw), pixels, (x0, y0, x1, y1)))

    removed = [{"raw_id": c.raw_id, "area": c.area, "bbox": list(c.bbox)} for c in raw if c.area < min_area]
    retained = [c for c in raw if c.area >= min_area]
    if not retained:
        return [], removed, len(raw)

    parent = list(range(len(retained)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(a: int, b: int) -> None:
        a, b = find(a), find(b)
        if a != b:
            parent[b] = a

    if merge_distance:
        for i in range(len(retained)):
            for j in range(i):
                if _bbox_gap(retained[i].bbox, retained[j].bbox) <= merge_distance:
                    union(i, j)
    groups: dict[int, list[int]] = {}
    for index in range(len(retained)):
        groups.setdefault(find(index), []).append(index)

    candidates: list[Candidate] = []
    for indices in groups.values():
        source = [retained[index] for index in indices]
        boxes = [component.bbox for component in source]
        bbox = (
            min(box[0] for box in boxes), min(box[1] for box in boxes),
            max(box[2] for box in boxes), max(box[3] for box in boxes),
        )
        pixels = [pixel for component in source for pixel in component.pixels]
        candidates.append(Candidate(-1, bbox, pixels, sorted(c.raw_id for c in source), "sin_clasificar", [], {}))
    assign_layout(candidates, width, document.height)
    for identifier, candidate in enumerate(candidates):
        candidate.id = identifier
        # Las métricas sirven para revisar, pero no se convierten en etiquetas
        # automáticas: el color del cuerpo no distingue una pose de un orbe.
        candidate.metrics, candidate.tags = classify_candidate(candidate, frame.pixels)
        candidate.auto_category = "sin_clasificar"
    return candidates, removed, len(raw)


def assign_layout(candidates: list[Candidate], width: int, height: int) -> list[tuple[int, int]]:
    """Asigna fila/columna usando bandas horizontales de píxeles alfa.

    La hoja de entrada tiene filas separadas por filas vacías. Si una entrada
    sintética no las tiene, se usa una sola banda; nunca se inventa una pose.
    """
    occupied = [False] * height
    for candidate in candidates:
        for position in candidate.pixels:
            if 0 <= position < width * height:
                occupied[position // width] = True
    bands: list[tuple[int, int]] = []
    start: int | None = None
    for y, value in enumerate(occupied + [False]):
        if value and start is None:
            start = y
        elif not value and start is not None:
            bands.append((start, y - 1)); start = None
    if not bands:
        bands = [(0, height - 1)]
    for candidate in candidates:
        center_y = (candidate.bbox[1] + candidate.bbox[3]) // 2
        row = next((i for i, (y0, y1) in enumerate(bands) if y0 <= center_y <= y1), None)
        if row is None:
            row = min(range(len(bands)), key=lambda i: abs(center_y - (bands[i][0] + bands[i][1]) / 2))
        candidate.row = row
        candidate.row_band = bands[row]
    candidates.sort(key=lambda c: (c.row, c.bbox[0], c.bbox[1], -c.area))
    columns: Counter[int] = Counter()
    for candidate in candidates:
        candidate.column = columns[candidate.row]
        columns[candidate.row] += 1
    return bands


def classify_candidate(candidate: Candidate, frame_pixels: list[RGBA]) -> tuple[dict[str, int | float], list[str]]:
    colors = Counter(frame_pixels[position] for position in candidate.pixels)
    red = cyan = purple = 0
    for (r, g, b, a), count in colors.items():
        if a != 255:
            continue
        if r >= 180 and g <= 115 and b <= 150 and r > g * 1.45:
            red += count
        if b >= 145 and g >= 90 and b > r * 1.08 and g > r * 0.65:
            cyan += count
        if r >= 75 and b >= 100 and b > g * 1.20 and r > g * 1.20:
            purple += count
    x0, y0, x1, y1 = candidate.bbox
    width, height = x1 - x0 + 1, y1 - y0 + 1
    aspect = width / height
    density = candidate.area / (width * height)
    metrics: dict[str, int | float] = {
        "red_pixels": red, "cyan_pixels": cyan, "purple_pixels": purple,
        "aspect": round(aspect, 4), "density": round(density, 4),
        "width": width, "height": height,
    }
    # No hay etiquetas automáticas. Los recuentos de color son sólo métricas
    # auxiliares; una persona debe decidir retrato, arco, orbe o efecto OM.
    return metrics, []


def color_histogram(document: GifDocument) -> dict:
    alpha: Counter[int] = Counter()
    rgba: Counter[RGBA] = Counter()
    rgb: Counter[tuple[int, int, int]] = Counter()
    for frame in document.frames:
        for pixel in frame.pixels:
            alpha[pixel[3]] += 1
            rgba[pixel] += 1
            rgb[pixel[:3]] += 1
    return {
        "width": document.width, "height": document.height, "frames": len(document.frames),
        "alpha_histogram": {str(value): count for value, count in sorted(alpha.items())},
        "partial_alpha_pixels": sum(count for value, count in alpha.items() if value not in (0, 255)),
        "rgba_color_count": len(rgba), "rgb_color_count": len(rgb),
        "opaque_color_count": len({color for color in rgba if color[3] == 255}),
        "rgba_histogram": [{"rgba": list(color), "count": count} for color, count in sorted(rgba.items(), key=lambda item: (-item[1], item[0]))],
        "rgb_histogram": [{"rgb": list(color), "count": count} for color, count in sorted(rgb.items(), key=lambda item: (-item[1], item[0]))],
    }


def validate_histogram(report: dict) -> list[str]:
    problems: list[str] = []
    if report["frames"] != 1:
        problems.append(f"se esperaba una sola imagen GIF; hay {report['frames']}")
    if report["partial_alpha_pixels"]:
        problems.append(f"hay {report['partial_alpha_pixels']} píxeles con alfa intermedio")
    if report["rgba_color_count"] > 16 or report["rgb_color_count"] > 16:
        problems.append(f"más de 16 colores (RGBA={report['rgba_color_count']}, RGB={report['rgb_color_count']})")
    if report["alpha_histogram"].get("0", 0) == 0:
        problems.append("no hay píxeles transparentes")
    return problems


# Fuente 3x5 para los códigos de la hoja de contactos.
FONT = {
    "0": ("111", "101", "101", "101", "111"), "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"), "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"), "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"), "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"), "9": ("111", "101", "111", "001", "111"),
    "A": ("010", "101", "111", "101", "101"), "E": ("111", "100", "110", "100", "111"),
    "O": ("111", "101", "101", "101", "111"), "P": ("110", "101", "110", "100", "100"),
    "R": ("110", "101", "110", "101", "101"), "U": ("101", "101", "101", "101", "111"),
    "?": ("111", "001", "010", "000", "010"), " ": ("000", "000", "000", "000", "000"),
}


class Canvas:
    def __init__(self, width: int, height: int, background: RGBA = (255, 255, 255, 255)):
        self.width, self.height = width, height
        self.pixels = [background] * (width * height)

    def set(self, x: int, y: int, color: RGBA) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y * self.width + x] = color

    def rectangle(self, x0: int, y0: int, x1: int, y1: int, color: RGBA, fill: bool = False) -> None:
        if fill:
            for y in range(max(0, y0), min(self.height - 1, y1) + 1):
                for x in range(max(0, x0), min(self.width - 1, x1) + 1):
                    self.set(x, y, color)
            return
        for x in range(x0, x1 + 1):
            self.set(x, y0, color); self.set(x, y1, color)
        for y in range(y0, y1 + 1):
            self.set(x0, y, color); self.set(x1, y, color)

    def text(self, x: int, y: int, text: str, color: RGBA = (0, 0, 0, 255), scale: int = 1) -> None:
        cursor = x
        for character in text.upper():
            glyph = FONT.get(character, FONT["?"])
            for gy, row in enumerate(glyph):
                for gx, bit in enumerate(row):
                    if bit == "1":
                        for dy in range(scale):
                            for dx in range(scale):
                                self.set(cursor + gx * scale + dx, y + gy * scale + dy, color)
            cursor += 4 * scale


def composite(source: RGBA, background: RGBA) -> RGBA:
    sr, sg, sb, sa = source
    if sa == 255:
        return source
    if sa == 0:
        return background
    br, bg, bb, _ = background
    alpha = sa / 255
    return (round(sr * alpha + br * (1 - alpha)), round(sg * alpha + bg * (1 - alpha)), round(sb * alpha + bb * (1 - alpha)), 255)


def draw_annotated(document: GifDocument, candidates: list[Candidate], path: Path) -> None:
    canvas = Canvas(document.width, document.height)
    for index, pixel in enumerate(document.frames[0].pixels):
        canvas.pixels[index] = composite(pixel, (255, 255, 255, 255))
    for candidate in candidates:
        x0, y0, x1, y1 = candidate.display_bbox
        color = CATEGORY_COLORS[candidate.category]
        canvas.rectangle(x0, y0, x1, y1, color)
        label = f"{candidate.id:03d}{CATEGORY_CODES[candidate.category]}"
        canvas.rectangle(x0, y0, min(x1, x0 + 4 * len(label) + 2), y0 + 6, (255, 255, 255, 255), fill=True)
        canvas.text(x0 + 1, y0 + 1, label)
    write_rgba_png(path, canvas.width, canvas.height, canvas.pixels)


def draw_contact_sheet(document: GifDocument, candidates: list[Candidate], path: Path, *, columns: int = 6, cell_width: int = 150, cell_height: int = 150) -> None:
    if columns < 1 or cell_width < 60 or cell_height < 60:
        raise SheetError("columnas o celdas de contacto inválidas")
    rows = (len(candidates) + columns - 1) // columns
    canvas = Canvas(columns * cell_width, max(1, rows) * cell_height, (30, 30, 30, 255))
    label_height = 18
    for candidate in candidates:
        index = candidate.id
        cell_x, cell_y = (index % columns) * cell_width, (index // columns) * cell_height
        color = CATEGORY_COLORS[candidate.category]
        canvas.rectangle(cell_x, cell_y, cell_x + cell_width - 1, cell_y + cell_height - 1, (70, 70, 70, 255))
        canvas.text(cell_x + 4, cell_y + 4, f"{candidate.id:03d}{CATEGORY_CODES[candidate.category]}", color)
        x0, y0, x1, y1 = candidate.display_bbox
        margin = 4
        x0, y0 = max(0, x0 - margin), max(0, y0 - margin)
        x1, y1 = min(document.width - 1, x1 + margin), min(document.height - 1, y1 + margin)
        crop_width, crop_height = x1 - x0 + 1, y1 - y0 + 1
        available_width, available_height = cell_width - 8, cell_height - label_height - 8
        scale = max(0.01, min(available_width / crop_width, available_height / crop_height, 4.0))
        draw_width, draw_height = max(1, round(crop_width * scale)), max(1, round(crop_height * scale))
        draw_x = cell_x + (cell_width - draw_width) // 2
        draw_y = cell_y + label_height + (available_height - draw_height) // 2
        for dy in range(draw_height):
            source_y = y0 + min(crop_height - 1, int(dy / scale))
            for dx in range(draw_width):
                source_x = x0 + min(crop_width - 1, int(dx / scale))
                source = document.frames[0].pixels[source_y * document.width + source_x]
                background = (210, 210, 210, 255) if ((dx // 8 + dy // 8) % 2) else (245, 245, 245, 255)
                canvas.set(draw_x + dx, draw_y + dy, composite(source, background))
        canvas.rectangle(draw_x - 1, draw_y - 1, draw_x + draw_width, draw_y + draw_height, color)
    write_rgba_png(path, canvas.width, canvas.height, canvas.pixels)


def candidate_record(candidate: Candidate) -> dict:
    x0, y0, x1, y1 = candidate.display_bbox
    return {
        "id": candidate.id, "bbox_inclusive": [x0, y0, x1, y1], "x": x0, "y": y0,
        "width": x1 - x0 + 1, "height": y1 - y0 + 1, "area": candidate.area,
        "row": candidate.row, "column": candidate.column,
        "row_band": list(candidate.row_band) if candidate.row_band else None,
        "auto_category": candidate.auto_category,
        "suggested_category": candidate.suggested_category,
        "category": candidate.category,
        "review_status": "revisado" if candidate.review_category or candidate.review_bbox else "pendiente",
        "tags": candidate.tags, "metrics": candidate.metrics,
        "source_raw_ids": candidate.source_ids, "source_component_count": len(candidate.source_ids),
    }


def apply_review(candidates: list[Candidate], path: Path, width: int, height: int) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    overrides = data.get("overrides", {})
    if not isinstance(overrides, dict):
        raise SheetError("review.overrides debe ser un objeto indexado por ID")
    for raw_id, override in overrides.items():
        identifier = int(raw_id)
        matches = [candidate for candidate in candidates if candidate.id == identifier]
        if not matches:
            raise SheetError(f"review contiene ID inexistente: {identifier}")
        candidate = matches[0]
        category = override.get("category")
        if category is not None:
            if category not in CATEGORIES:
                raise SheetError(f"categoría inválida: {category}")
            candidate.review_category = category
        bbox = override.get("bbox")
        if bbox is not None:
            if not isinstance(bbox, list) or len(bbox) != 4:
                raise SheetError(f"bbox inválido para ID {identifier}")
            x0, y0, x1, y1 = map(int, bbox)
            if not (0 <= x0 <= x1 < width and 0 <= y0 <= y1 < height):
                raise SheetError(f"bbox fuera del lienzo para ID {identifier}")
            candidate.review_bbox = (x0, y0, x1, y1)


def write_outputs(document: GifDocument, candidates: list[Candidate], removed: list[dict], raw_count: int, histogram: dict, output: Path, source: Path, *, columns: int, min_area: int, merge_distance: int) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "histogram.json").write_text(json.dumps(histogram, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    records = [candidate_record(candidate) for candidate in candidates]
    primary: dict[str, list[int]] = {category: [] for category in CATEGORIES}
    suggested: dict[str, list[int]] = {category: [] for category in CATEGORIES}
    tags: dict[str, list[int]] = {}
    for record in records:
        primary.setdefault(record["auto_category"], []).append(record["id"])
        if record["suggested_category"]:
            suggested.setdefault(record["suggested_category"], []).append(record["id"])
        for tag in record["tags"]:
            tags.setdefault(tag, []).append(record["id"])
    row_bands = sorted({tuple(candidate.row_band) for candidate in candidates if candidate.row_band})
    inventory = {
        "source": str(source), "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "width": document.width, "height": document.height, "raw_component_count": raw_count,
        "retained_candidate_count": len(candidates),
        "noise_filter": {"min_area": min_area, "merge_distance": merge_distance, "removed": removed},
        "alpha_binary": histogram["partial_alpha_pixels"] == 0,
        "rgba_color_count": histogram["rgba_color_count"], "rgb_color_count": histogram["rgb_color_count"],
        "opaque_color_count": histogram["opaque_color_count"], "quantization_performed": False,
        "review_required": True, "primary_category_ids": primary,
        "suggested_category_ids": suggested, "tag_ids": tags,
        "row_bands": [list(band) for band in row_bands],
        "note": "Todas las categorías son sin_clasificar hasta revisión humana. La bande de filas y el orden de columna sólo ordenan la revisión; no identifican poses, retratos, arcos, orbes ni efectos OM. No se cuantizó ni importó nada al ROM.",
        "candidates": records,
    }
    (output / "inventory.json").write_text(json.dumps(inventory, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with (output / "boxes.csv").open("w", encoding="utf-8", newline="") as handle:
        fields = ["id", "row", "column", "x", "y", "width", "height", "area", "category", "auto_category", "review_status"]
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader()
        for record in records:
            writer.writerow({key: record[key] for key in fields})
    review = {
        "instructions": (
            "Edita overrides por ID; category usa CATEGORIES y bbox=[x0,y0,x1,y1] inclusivo. "
            "row/column y row_bands son sólo metadatos de revisión; no confirman poses ni efectos."
        ),
        "row_bands": [list(band) for band in row_bands],
        "overrides": {},
    }
    (output / "review_template.json").write_text(json.dumps(review, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    draw_annotated(document, candidates, output / "annotated.png")
    draw_contact_sheet(document, candidates, output / "contact_sheet.png", columns=columns)
    (output / "README.md").write_text(
        "# Revisión de segmentación\n\n`annotated.png` muestra boxes sobre la hoja original;\n"
        "`contact_sheet.png` muestra cada candidato con ID. `inventory.json` contiene\n"
        "métricas, IDs por categoría y etiquetas. `row` y `column` sólo ordenan la\n"
        "revisión según las bandas de píxeles alfa. Todas las categorías empiezan en\n"
        "`sin_clasificar`: el color no demuestra que sea un retrato, pose, arco, orbe\n"
        "o efecto OM. Edita `review_template.json` como `review.json` y pásalo con\n"
        "`--review` para confirmar categoría o corregir el box. No se cuantizó ni\n"
        "importó nada al ROM; los frames mínimos siguen sin confirmarse.\n", encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("mmzx1_prometheus.gif"))
    parser.add_argument("--output", type=Path, default=Path("out/segment_sheet"))
    parser.add_argument("--min-area", type=int, default=16, help="filtro de ruido por píxeles alfa")
    parser.add_argument("--merge-distance", type=int, default=2, help="distancia de boxes para agrupar; 0 la desactiva")
    parser.add_argument("--review", type=Path, help="JSON con overrides de categoría/bbox")
    parser.add_argument("--columns", type=int, default=6)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        document = read_gif(args.input)
        histogram = color_histogram(document)
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "histogram.json").write_text(json.dumps(histogram, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        problems = validate_histogram(histogram)
        if problems:
            for problem in problems:
                print(f"ERROR: {problem}", file=sys.stderr)
            print(f"Histograma guardado en {args.output / 'histogram.json'}; no se cuantizó.", file=sys.stderr)
            return 2
        candidates, removed, raw_count = find_alpha_components(document, min_area=args.min_area, merge_distance=args.merge_distance)
        if args.review:
            apply_review(candidates, args.review, document.width, document.height)
        write_outputs(document, candidates, removed, raw_count, histogram, args.output, args.input, columns=args.columns, min_area=args.min_area, merge_distance=args.merge_distance)
        print(f"alfa binario: OK; colores RGBA/RGB: {histogram['rgba_color_count']}/{histogram['rgb_color_count']}; opacos: {histogram['opaque_color_count']}")
        print(f"componentes rå: {raw_count}; candidatos: {len(candidates)}; ruido filtrado: {len(removed)}")
        print(f"hoja de contactos: {args.output / 'contact_sheet.png'}")
        print(f"inventario: {args.output / 'inventory.json'}")
        return 0
    except (OSError, GifError, PngError, SheetError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
