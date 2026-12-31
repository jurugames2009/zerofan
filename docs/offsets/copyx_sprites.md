# Copy X: sprites, tiles y paletas USA (verificación estática)

Fecha: 2026-12-31. Las direcciones son offsets de archivo; para dirección CPU de
ROM se suma `0x08000000`. Los datos se comprobaron en el ROM USA limpio y en el
`rom/base-ex.gba` local con:

```sh
python3 tools/verify_copyx.py --patched-rom rom/base-ex.gba
```

La fuente de comparación es `ref/rmz3` commit `5cbc07f`. Esto verifica datos
estáticos; no reserva VRAM, no importa Prometheus y no valida el boot.

## Tablas generales y entrada Copy X

| Tabla/entrada | archivo | valor comprobado |
|---|---:|---|
| `gCharaGraphicOffsets[179]` | `0x003B8F58` | puntero auto-relativo a `0x004CAE90` |
| `gCharaGraphics_copy_x` | `0x004CAE90` | 22 records `ColorGraphic` de 20 bytes |
| `gCharaAnimationsTable[179]` | `0x003B57C8` | puntero absoluto a `0x083B802C` |
| `gCharaAnimations_copy_x` | `0x003B802C` | 31 punteros a comandos `AnimCmd` |
| `gCharaMetaspriteTable[179]` | `0x003A0DAC` | puntero absoluto a `0x083B0E84` |
| `gCharaMetasprite_copy_x` | `0x003B0E84` | 99 entradas `Metasprite` + subsprites |
| `gObjectGraphics` | `0x005D78F8` | tabla de objetos; OM091–OM097 verificados abajo |

Para los records de personaje, `src` es auto-relativo desde el inicio del record;
la paleta es auto-relativa desde `record+12`. Todos tienen `tileId=512`,
`props=0x20` (BPP4, sin LZ77), paleta de 32 bytes, `dst=4` y `lz=0`.

## Records y payloads de personaje

### Gráficos de personaje (22)
| i | record archivo | record CPU | tile archivo | tile CPU | size | rowsize | paleta archivo | paleta CPU |
|---:|---|---|---|---|---:|---:|---|---|
| 0 | 0x004CAE90 | 0x084CAE90 | 0x004CB048 | 0x084CB048 | 1248 | 312 | 0x004CB528 | 0x084CB528 |
| 1 | 0x004CAEA4 | 0x084CAEA4 | 0x004CB548 | 0x084CB548 | 1856 | 464 | 0x004CBC88 | 0x084CBC88 |
| 2 | 0x004CAEB8 | 0x084CAEB8 | 0x004CBCA8 | 0x084CBCA8 | 1408 | 352 | 0x004CC228 | 0x084CC228 |
| 3 | 0x004CAECC | 0x084CAECC | 0x004CC248 | 0x084CC248 | 1792 | 448 | 0x004CC948 | 0x084CC948 |
| 4 | 0x004CAEE0 | 0x084CAEE0 | 0x004CC968 | 0x084CC968 | 1344 | 336 | 0x004CCEA8 | 0x084CCEA8 |
| 5 | 0x004CAEF4 | 0x084CAEF4 | 0x004CCEC8 | 0x084CCEC8 | 1440 | 360 | 0x004CD468 | 0x084CD468 |
| 6 | 0x004CAF08 | 0x084CAF08 | 0x004CD488 | 0x084CD488 | 2048 | 512 | 0x004CDC88 | 0x084CDC88 |
| 7 | 0x004CAF1C | 0x084CAF1C | 0x004CDCA8 | 0x084CDCA8 | 1696 | 424 | 0x004CE348 | 0x084CE348 |
| 8 | 0x004CAF30 | 0x084CAF30 | 0x004CE368 | 0x084CE368 | 1312 | 328 | 0x004CE888 | 0x084CE888 |
| 9 | 0x004CAF44 | 0x084CAF44 | 0x004CE8A8 | 0x084CE8A8 | 1664 | 416 | 0x004CEF28 | 0x084CEF28 |
| 10 | 0x004CAF58 | 0x084CAF58 | 0x004CEF48 | 0x084CEF48 | 1568 | 392 | 0x004CF568 | 0x084CF568 |
| 11 | 0x004CAF6C | 0x084CAF6C | 0x004CF588 | 0x084CF588 | 1920 | 480 | 0x004CFD08 | 0x084CFD08 |
| 12 | 0x004CAF80 | 0x084CAF80 | 0x004CFD28 | 0x084CFD28 | 768 | 192 | 0x004D0028 | 0x084D0028 |
| 13 | 0x004CAF94 | 0x084CAF94 | 0x004D0048 | 0x084D0048 | 1824 | 456 | 0x004D0768 | 0x084D0768 |
| 14 | 0x004CAFA8 | 0x084CAFA8 | 0x004D0788 | 0x084D0788 | 1472 | 368 | 0x004D0D48 | 0x084D0D48 |
| 15 | 0x004CAFBC | 0x084CAFBC | 0x004D0D68 | 0x084D0D68 | 1728 | 432 | 0x004D1428 | 0x084D1428 |
| 16 | 0x004CAFD0 | 0x084CAFD0 | 0x004D1448 | 0x084D1448 | 1536 | 384 | 0x004D1A48 | 0x084D1A48 |
| 17 | 0x004CAFE4 | 0x084CAFE4 | 0x004D1A68 | 0x084D1A68 | 1920 | 480 | 0x004D21E8 | 0x084D21E8 |
| 18 | 0x004CAFF8 | 0x084CAFF8 | 0x004D2208 | 0x084D2208 | 1728 | 432 | 0x004D28C8 | 0x084D28C8 |
| 19 | 0x004CB00C | 0x084CB00C | 0x004D28E8 | 0x084D28E8 | 1856 | 464 | 0x004D3028 | 0x084D3028 |
| 20 | 0x004CB020 | 0x084CB020 | 0x004D3048 | 0x084D3048 | 1856 | 464 | 0x004D3788 | 0x084D3788 |
| 21 | 0x004CB034 | 0x084CB034 | 0x004D37A8 | 0x084D37A8 | 1728 | 432 | 0x004D3E68 | 0x084D3E68 |

### Cola de tiles omitida
| i | bytes PNG 4bpp | size guardado | sufijo omitido (todos cero) |
|---:|---:|---:|---:|
| 0 | 1280 | 1248 | 32 |
| 1 | 1920 | 1856 | 64 |
| 2 | 1408 | 1408 | 0 |
| 3 | 1792 | 1792 | 0 |
| 4 | 1408 | 1344 | 64 |
| 5 | 1536 | 1440 | 96 |
| 6 | 2048 | 2048 | 0 |
| 7 | 1792 | 1696 | 96 |
| 8 | 1408 | 1312 | 96 |
| 9 | 1664 | 1664 | 0 |
| 10 | 1664 | 1568 | 96 |
| 11 | 1920 | 1920 | 0 |
| 12 | 768 | 768 | 0 |
| 13 | 1920 | 1824 | 96 |
| 14 | 1536 | 1472 | 64 |
| 15 | 1792 | 1728 | 64 |
| 16 | 1536 | 1536 | 0 |
| 17 | 1920 | 1920 | 0 |
| 18 | 1792 | 1728 | 64 |
| 19 | 1920 | 1856 | 64 |
| 20 | 1920 | 1856 | 64 |
| 21 | 1792 | 1728 | 64 |

La diferencia entre el PNG completo y `size` no es bytes de arte perdidos: en
todos los casos el sufijo omitido es cero. El ROM guarda el prefijo declarado y la
paleta comienza después de ese prefijo. El lector `tools/png.py` usa el orden PNG
(nibble alto primero) y `pack_gba_4bpp_tiles` convierte a GBA (pixel izquierdo en
el nibble bajo).

## Objetos OM091–OM097

Estos records pertenecen a `gObjectGraphics` y se usan por el init de Copy X para
sus proyectiles/efectos. En LZ77, `size` del record es la longitud comprimida;
el tamaño desenvuelto se lee de los bytes 1..3 de la cabecera LZ `0x10`.

### Objetos OM091–OM097
| OM | record archivo | tile archivo | compressed size | raw LZ size | paleta archivo | dst |
|---:|---|---|---:|---:|---|---:|
| 91 | 0x005D8014 | 0x00600630 | 3280 | 5088 | 0x00601300 | 5 |
| 92 | 0x005D8028 | 0x00601320 | 1544 | 2336 | 0x00601928 | 5 |
| 93 | 0x005D803C | 0x00601948 | 1432 | 2560 | 0x00601EE0 | 6 |
| 94 | 0x005D8050 | 0x00601F00 | 380 | 1120 | 0x0060207C | 6 |
| 95 | 0x005D8064 | 0x0060209C | 300 | 608 | 0x006021C8 | 5 |
| 96 | 0x005D8078 | 0x006021E8 | 1028 | 2048 | 0x006025EC | 7 |
| 97 | 0x005D808C | 0x0060260C | 304 | 512 | 0x0060273C | 8 |

El desenvuelto coincide con el prefijo de la hoja PNG; cualquier sufijo omitido
es cero. Las paletas también coinciden byte a byte.

## Animaciones

### Animaciones Copy X
| i | tabla pointer archivo | destino archivo | destino CPU | bytes comando |
|---:|---|---|---|---:|
| 0 | 0x003B802C | 0x003B80A8 | 0x083B80A8 | 4 |
| 1 | 0x003B8030 | 0x003B80AC | 0x083B80AC | 10 |
| 2 | 0x003B8034 | 0x003B80B6 | 0x083B80B6 | 4 |
| 3 | 0x003B8038 | 0x003B80BA | 0x083B80BA | 4 |
| 4 | 0x003B803C | 0x003B80BE | 0x083B80BE | 6 |
| 5 | 0x003B8040 | 0x003B80C4 | 0x083B80C4 | 4 |
| 6 | 0x003B8044 | 0x003B80C8 | 0x083B80C8 | 4 |
| 7 | 0x003B8048 | 0x003B80CC | 0x083B80CC | 8 |
| 8 | 0x003B804C | 0x003B80D4 | 0x083B80D4 | 4 |
| 9 | 0x003B8050 | 0x003B80D8 | 0x083B80D8 | 12 |
| 10 | 0x003B8054 | 0x003B80E4 | 0x083B80E4 | 10 |
| 11 | 0x003B8058 | 0x003B80EE | 0x083B80EE | 22 |
| 12 | 0x003B805C | 0x003B8104 | 0x083B8104 | 4 |
| 13 | 0x003B8060 | 0x003B8108 | 0x083B8108 | 18 |
| 14 | 0x003B8064 | 0x003B811A | 0x083B811A | 4 |
| 15 | 0x003B8068 | 0x003B811E | 0x083B811E | 8 |
| 16 | 0x003B806C | 0x003B8126 | 0x083B8126 | 4 |
| 17 | 0x003B8070 | 0x003B812A | 0x083B812A | 4 |
| 18 | 0x003B8074 | 0x003B812E | 0x083B812E | 4 |
| 19 | 0x003B8078 | 0x003B8132 | 0x083B8132 | 6 |
| 20 | 0x003B807C | 0x003B8138 | 0x083B8138 | 8 |
| 21 | 0x003B8080 | 0x003B8140 | 0x083B8140 | 8 |
| 22 | 0x003B8084 | 0x003B8148 | 0x083B8148 | 4 |
| 23 | 0x003B8088 | 0x003B814C | 0x083B814C | 4 |
| 24 | 0x003B808C | 0x003B8150 | 0x083B8150 | 6 |
| 25 | 0x003B8090 | 0x003B8156 | 0x083B8156 | 4 |
| 26 | 0x003B8094 | 0x003B815A | 0x083B815A | 24 |
| 27 | 0x003B8098 | 0x003B8172 | 0x083B8172 | 34 |
| 28 | 0x003B809C | 0x003B8194 | 0x083B8194 | 34 |
| 29 | 0x003B80A0 | 0x003B81B6 | 0x083B81B6 | 10 |
| 30 | 0x003B80A4 | 0x003B81C0 | 0x083B81C0 | 114 |

Cada puntero de la tabla apunta al blob de comandos JP reconstruido; los comandos
son pares `(metasprite, duration)`, con `0xFE` para goto y `0xFF` para terminar.

## Metasprites

El blob completo de 2.888 bytes en `0x003B0E84` coincide con las 99 entradas y sus
subsprites JP. Las entradas tienen offset relativo a la tabla, count y sheet;
los subsprites tienen 4 bytes. No se generó ningún asset nuevo.

## Paletas

Las paletas de personaje están en las direcciones de la tabla anterior y usan
RGB555 de 16 colores. Los objetos OM091–OM097 usan `dst` 5, 5, 6, 6, 5, 7 y 8,
respectivamente. Estos son datos de la ROM original, **no una reserva para
Prometheus**. La asignación de una paleta OBJ nueva sigue pendiente y está
documentada en `docs/offsets/palettes.md`.

## Límites

- No hay hooks, escrituras de VRAM/OAM, cuantización de Prometheus ni importación
  de assets en esta verificación.
- No se afirma que los offsets sean válidos para una ROM EX oficial distinta del
  IPS local; la identidad externa del parche sigue pendiente.
- No se validó ejecución en emulador ni hardware.
