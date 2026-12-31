# Bitácora de progreso

## M0 — Andamiaje verificable (2026-12-31)

### Hecho

- Revisados los inputs locales: ROM USA de 8.388.608 bytes, IPS de 123.808 bytes
  y hoja GIF de Prometheus.
- Verificado el ROM limpio: CRC32 `2784F3F2`, SHA-1
  `403a78f2cad93d41e4b0f2e520ce08026531664b`.
- Implementado `tools/ips.py` (IPS literal/RLE, extensión controlada y rechazo de
  solapamientos) y `tools/verify_base.py` (verificación de CRC, SHA-1 de inputs y
  resultado, escritura atómica).
- Añadidos `build.sh`, `.gitignore`, `base.sha1`, `patch.sha1`, pruebas unitarias,
  documentación y directorios de trabajo.
- Clonado `mmzret/rmz3` en `ref/rmz3`, commit `5cbc07f`; su README identifica la
  ROM JP de referencia con SHA-1 `ff7a801776dc76e6d8c7ef73a6660ae732934a3f`.
- Congelado el SHA-1 observado del resultado: `b3d4d96f8d6fa3cff5f1a6b6258831cca57ba3e3`.

### Verificado

```text
clean: sha1=403a78f2cad93d41e4b0f2e520ce08026531664b crc32=2784F3F2 bytes=8388608
patch: sha1=d3d2239d753cc2be9ab383a8930e662baeddc49b records=282 bytes=123808
base: sha1=b3d4d96f8d6fa3cff5f1a6b6258831cca57ba3e3 crc32=9702FAB5 bytes=8506025
M0 reproduccible: OK
```

La salida se reconstruye desde el ROM limpio sin modificarlo. El gate local de
`sha1sum`/hash del resultado pasa para el IPS suministrado localmente; dos salidas
independientes se compararon con `cmp` y tienen el mismo SHA-1. `sha1sum -c
base.sha1` y `sha1sum -c patch.sha1` también pasan. Una copia con un byte
alterado fue rechazada antes de aplicar el parche.

### Verificación estática Copy X (2026-12-31)

- Añadido `tools/verify_copyx.py` y `tools/png.py`; el verificador sólo lee el ROM
  y reconstruye los blobs desde `ref/rmz3` commit `5cbc07f`.
- Verificados en el ROM USA limpio y en `rom/base-ex.gba`: 22 records de personaje,
  tiles y paletas, 7 objetos OM091–OM097 con LZ77, 10 hitboxes, 31 animaciones,
  99 metasprites, `gBossFnTable`, `gCopyXRoutine` y tablas de estados.
- Documentados en `docs/offsets/copyx_entity.md` y `copyx_sprites.md`. La cola de
  tiles omitida de los PNG es cero; en LZ77 `size` es longitud comprimida.
- `python3 -m unittest discover -s tests -v`: 31 pruebas OK. `./build.sh verify`
  sigue OK. No hay hooks, escrituras SRAM, reserva de paleta Prometheus ni boot.

### Pendiente / bloqueos

- No se comparó el IPS local con una descarga oficial independiente; la ficha
  pública confirma la base USA, pero no el hash del parche o del ROM parcheado.
- Permiso de z2hackman para distribuir derivados: pendiente; no se envió solicitud
  desde este entorno.
- No hay ARMIPS ni emulador instalado; no se hizo una prueba de arranque. Por tanto
  no se declara M1, P0 ni una Demo jugable.
- `rmz3` ya está clonado, pero no se localizaron en la ROM USA las tablas de armas
  o Elves; la tabla EX también requiere auditar el diff del parche, no sólo JP.
- El IPS amplía el archivo a `0x81CAA9`; la cabecera GBA y la expansión a 16 MB
  requieren validación antes de M1. No se modificó la cabecera.
- Hay mappings estáticos Copy X documentados, pero siguen pendientes el mapa RAM/SRAM,
  la sala/arena, el shell de ataques de Prometheus, la paleta OBJ nueva y la
  allocación VRAM/OAM runtime.

### Lote estático Pre-M1 (2026-12-31)

- Corregidas las anotaciones del pool de hitbox/callback y la dirección de hardware
  de OBJ paleta 15 (`0x050003E0..0x050003FF`). También se corrigieron el borrador
  JP de plataformas, el scroll del layer 5 y el rango de tiles de OBJ0.
- `python3 -m unittest discover -s tests -v`: **40 pruebas OK**.
- `python3 -m py_compile tools/*.py tests/*.py`: OK.
- `./build.sh verify`: OK; `python3 tools/verify_copyx.py --patched-rom
  rom/base-ex.gba --quiet`: **45 comprobaciones OK en cada ROM** (USA limpio y
  USA+IPS local).
- El verificador incluye las firmas del init HP=64, los umbrales `modeChangeHp=60`
  y `counterHp=48`, y el bloque USA de `sCopyXUpdates[2]` con `HP-8`. Esto es
  evidencia estática, no una prueba de segunda fase ni de runtime.
- Añadida la auditoría estática X-2: tabla de stages **candidata** `0x00349844`
  con entrada 10 -> `0x08351B08`, 13 punteros de scripts, dos cámaras exactas de
  44 bytes y siete actors exactos de 16 bytes. Los prefijos alineados de los
  scripts 5/6/7/8/9/10 comprueban spawn, cámara, cinemáticas 28/29/30 y resultado;
  no implican equivalencia de scripts completos ni comportamiento runtime.
- Segmentación: 111 componentes raw, 105 candidatos y 6 removidos; 11 bandas Y.
  El usuario aceptó los boxes sólo como propuesta. Las categorías permanecen en
  `sin_clasificar`; ver `docs/segment_review.md`.
- No hay hooks, escrituras SRAM/VRAM, importación de Prometheus ni prueba de boot.

### Decisiones

- Aplicar el IPS con extensión hasta el final del último registro, sin truncar el
  ROM original y sin rellenar a una potencia de dos implicitamente.
- No crear hooks, tablas de juego, escrituras SRAM ni assets importados hasta que
  el gate correspondiente esté verificado.
- Mantener la Demo 0 como alcance posterior, no como trabajo completado.
