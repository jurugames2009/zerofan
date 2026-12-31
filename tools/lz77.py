"""Compresión y descompresión LZ77 del BIOS GBA (formato 0x10)."""
from __future__ import annotations

from collections import deque


class Lz77Error(ValueError):
    pass


def decompress_lz77(data: bytes) -> bytes:
    """Descomprime una secuencia completa con cabecera GBA de cuatro bytes."""
    if len(data) < 4 or data[0] != 0x10:
        raise Lz77Error("cabecera LZ77 inválida (se esperaba 0x10)")
    size = int.from_bytes(data[1:4], "little")
    source = 4
    output = bytearray()
    while len(output) < size:
        if source >= len(data):
            raise Lz77Error("LZ77 truncado antes de flags")
        flags = data[source]
        source += 1
        for bit in range(8):
            if len(output) >= size:
                break
            if flags & (0x80 >> bit):
                if source + 2 > len(data):
                    raise Lz77Error("LZ77 truncado en referencia")
                first, second = data[source], data[source + 1]
                source += 2
                length = (first >> 4) + 3
                displacement = (((first & 0x0F) << 8) | second) + 1
                if displacement > len(output):
                    raise Lz77Error("desplazamiento LZ77 anterior al inicio")
                for _ in range(length):
                    output.append(output[-displacement])
                    if len(output) > size:
                        # El BIOS puede sobrepasar el tamaño declarado en algunos
                        # assets; para este pipeline se rechaza para detectar errores.
                        raise Lz77Error("referencia LZ77 sobrepasa el tamaño declarado")
            else:
                if source >= len(data):
                    raise Lz77Error("LZ77 truncado en literal")
                output.append(data[source])
                source += 1
    return bytes(output)


def compress_lz77(data: bytes, search_depth: int = 64) -> bytes:
    """Comprime con coincidencias de 3..18 bytes y distancia máxima 4096.

    Se usa una cadena hash de las últimas posiciones para evitar un escaneo
    cuadrático.  La salida se vuelve a descomprimir antes de entregarla.
    """
    if len(data) > 0xFFFFFF:
        raise Lz77Error("el bloque supera el tamaño de 24 bits de LZ77")
    if search_depth < 1:
        raise ValueError("search_depth debe ser positivo")

    # key -> posiciones recientes; deque limita memoria en datos repetitivos.
    chains: dict[bytes, deque[int]] = {}
    tokens: list[tuple[int | None, int, int]] = []  # (literal o None, length, displacement)
    position = 0

    def remember(index: int) -> None:
        if index + 3 > len(data):
            return
        key = data[index : index + 3]
        chain = chains.get(key)
        if chain is None:
            chain = deque(maxlen=search_depth)
            chains[key] = chain
        chain.append(index)

    while position < len(data):
        best_length = 0
        best_displacement = 0
        if position + 3 <= len(data):
            key = data[position : position + 3]
            chain = chains.get(key)
            if chain:
                max_length = min(18, len(data) - position)
                for candidate in reversed(chain):
                    displacement = position - candidate
                    if displacement <= 0 or displacement > 4096 or displacement < 2:
                        continue
                    length = 3
                    while length < max_length and data[position + length] == data[position + length - displacement]:
                        length += 1
                    if length > best_length:
                        best_length, best_displacement = length, displacement
                        if length == max_length:
                            break
        if best_length >= 3:
            tokens.append((None, best_length, best_displacement))
            end = position + best_length
            while position < end:
                remember(position)
                position += 1
        else:
            tokens.append((data[position], 1, 0))
            remember(position)
            position += 1

    output = bytearray(b"\x10" + len(data).to_bytes(3, "little"))
    for group_start in range(0, len(tokens), 8):
        group = tokens[group_start : group_start + 8]
        flags = 0
        body = bytearray()
        for bit, (literal, length, displacement) in enumerate(group):
            if literal is not None:
                body.append(literal)
            else:
                flags |= 0x80 >> bit
                encoded = displacement - 1
                body.append(((length - 3) << 4) | (encoded >> 8))
                body.append(encoded & 0xFF)
        output.append(flags)
        output.extend(body)
    result = bytes(output)
    if decompress_lz77(result) != data:
        raise Lz77Error("autoverificación LZ77 falló")
    return result
