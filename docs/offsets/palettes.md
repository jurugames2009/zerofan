# Paletas OBJ

No hay una paleta OBJ nueva **aplicada** para Prometheus todavía. La propuesta
actual es un slot de 16 colores/32 bytes, idealmente el índice OBJ 15, pero su
libertad runtime y su dirección real deben confirmarse con write breakpoints
antes de escribirla. No se reservó ni liberó ningún slot en el ROM.

## Datos Copy X ya documentados (no son una reserva nueva)

- Los 22 records de personaje Copy X usan paletas RGB555 de 32 bytes y `dst=4`;
  sus offsets están en `copyx_sprites.md`.
- OM091–OM097 usan `dst` 5, 5, 6, 6, 5, 7 y 8, respectivamente; sus paletas y
  payloads LZ77 también están verificados estáticamente.
- `dst` es un identificador de paleta en el record, no una dirección de VRAM ni
  una prueba de que el slot esté libre en runtime.

Estas entradas no reservan ni liberan ningún slot para Prometheus. La
cuantización, la paleta fija y la inyección del sprite local siguen pendientes.

## Propuesta de reserva (no aplicada)

El GIF de Prometheus ya tiene alfa binario y 16 valores RGBA: 15 colores opacos
más transparente negro. Eso basta para el **conteo** de una paleta OBJ 4bpp de
16 colores, pero la conversión a RGB555 y la asignación de índices todavía están
pendientes; no se afirma que los colores sean idénticos tras reducir a 15 bits.
Se propone evaluar como candidato inicial **OBJ palette 15**, 16 colores / 32
bytes. En hardware GBA, `OBJ_PLTT=0x05000200` y la paleta 15 ocupa
`0x050003E0..0x050003FF`; esto no prueba que el slot esté libre en USA/EX. Antes
de usar ese índice se debe inspeccionar todos los `dst` cargados en la sala y
poner write breakpoints sobre `OBJ_PLTT`; el valor `dst=15` de ciertos graphics
JP no prueba que esté libre en USA/EX. Si está ocupado, se seleccionará otro slot
y se registrará la dirección, tamaño, uso y fecha. Ninguna escritura de paleta se
hizo en este lote.
