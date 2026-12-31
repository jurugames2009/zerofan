# Datos no verificados

Actualizado: 2026-12-31. Esta lista es obligatoria; no se debe tratar una entrada
como hecho hasta aportarle una fuente y una comprobación.

## Base y build

- La identidad binaria del `z3-ex.ips` local como descarga oficial de EX v1.0 no
  se comparó con otra copia. La ficha pública de RHDN confirma autor, versión,
  ROM base USA, CRC32 y SHA-1 limpios, pero no proporciona en la página leída un
  hash del IPS o del ROM parcheado.
- El SHA-1 `b3d4d96f8d6fa3cff5f1a6b6258831cca57ba3e3` es el resultado observado
  del IPS local, no un hash oficial publicado del ROM parcheado.
- El parche tiene escrituras en `0x800000` y `0x80FFFF`; el archivo resultante
  mide `0x81CAA9` bytes. La cabecera GBA, el mapeo de esa zona y la expansión a
  16 MB todavía no se validaron en emulador.
- Permiso de z2hackman para distribución: pendiente. No se envió una solicitud
  desde este entorno.
- ARMIPS está clonado como fuente en `ref/armips` (HEAD `62adab4`), pero el
  checkout solicitado `1f1a7e1` no existe en esa copia y no se compiló un binario
  en este entorno. No se ensambló ningún hook con ARMIPS. No hay emulador ni
  prueba de arranque, menú, guardado o hardware/flashcart.

## Offsets y memoria

- Existe documentación de mappings **estáticos** Copy X en `docs/offsets/`;
  no implica que todos los sistemas tengan mappings verificados.
- No hay mapa RAM validado ni mapa SRAM validado. `0x0202FA10`
  (`gObjectTilenums` candidato) y `0x0202F810` (`gObjectPalIDs` candidato) aparecen
  como literales de código USA y son **candidatos a reubicación dinámica**, no
  direcciones confirmadas. Antes de usarlos para una reserva o hook hay que poner
  **write breakpoints** y observar las escrituras de `InitSpriteVramBases`/spawns.
  Los comentarios JP mencionan otras bases (`0x0202F790` y `0x0202F590`) y no
  prueban la asignación USA/EX. `0x020301A0`, `0x0202F5C0` y `0x020002A4` también
  son literales/observaciones, no reservas runtime.
- El rango original de guardado no se tocó. No hay escrituras SRAM ni checksum
  propio implementado.
- Las direcciones de tabla de armas, máquina de estados general, daño, carga de
  stage, menú y guardado mencionadas como objetivos no son offsets verificados
  salvo los mappings Copy X expresamente documentados.
- En la auditoría USA estática se verificaron además las stores de inicialización
  `modeChangeHp=60` (`+0xD8`) y `counterHp=48` (`+0xDD`) y el bloque de
  `sCopyXUpdates[2]` que compara ese umbral con HP del body y guarda `HP-8`.
  Son bytes y offsets estáticos; no prueban una segunda fase ni su ejecución.
- La entidad Copy X, sus recursos y sus rutinas tienen evidencia estática. La
  auditoría X-2 añadió una identificación **candidata** de la tabla de stages en
  `0x00349844` (entrada 10 -> `0x08351B08`), una tabla de 13 scripts en
  `0x00351B08`, dos cámaras y siete actors en `0x00351018..0x003510DF`.
  `tools/verify_copyx.py` comprueba punteros, campos/bytes exactos y prefijos
  alineados de scripts 5/6/7/8/9/10. Los roles de entrada, reintento, reanudación,
  victoria, resultado y salida posterior se apoyan en los bytes USA y en el orden
  JP; no son símbolos USA recuperados ni ejecución observada. La ejecución de la
  arena y la cámara, los datos de las cinemáticas EX, una segunda fase, el
  comportamiento de Prometheus y el boot siguen sin validar.
- La cabecera/expansión de ROM descrita en el paquete (incluida la dirección de
  campo de tamaño) no se usó como hecho técnico.

## Sprites y Demo 0

- Los 22 sheets de Copy X, sus paletas, animaciones, metasprites, hitboxes y los
  objetos OM091–OM097 tienen verificación estática reproducible. Esto no importó
  ni modificó assets.
- `mmzx1_prometheus.gif` está presente, pero su ripper, página de origen, rejilla,
  frames y animaciones no están identificados. No se afirma que contenga los nueve
  frames mínimos.
- La paleta OBJ fija, su slot, los tilesets, las piezas OAM, el LZ77 y la inyección
  en espacio libre de Prometheus todavía no están reservados ni verificados.
- El GIF se decodificó y validó antes de cualquier conversión: 747×794, un frame,
  alfa 0 = 471.938 píxeles, alfa 255 = 121.180, sin alfa intermedio; 16 valores
  RGBA (15 opacos + transparente negro). No se cuantizó. La segmentación es una
  propuesta con boxes y hoja de contactos. El usuario aceptó los boxes **sólo
  como propuesta** tras revisarla; las 105 categorías siguen en `sin_clasificar`
  y los frames mínimos siguen sin confirmarse. Ver `docs/segment_review.md`.
  No se usó para importar ni para confirmar los nueve frames mínimos.
- La propuesta de paleta OBJ 15 (32 bytes) no está aplicada ni confirmada libre;
  requiere write breakpoints. El cálculo VRAM de las 22 hojas distingue 35.712
  bytes almacenados (1.116 tiles) de 36.736 bytes de lienzo completo (1.148 tiles)
  y no constituye un trim aprobado.
- Las hitboxes, daños, elementos, cooldowns, condiciones de fase y la
  invulnerabilidad del teleport-dash de Prometheus son diseño pendiente, no
  comportamiento implementado.

## Hooks e importación

- No se ensambló ningún hook ni se escribió un ROM modificado además del M0 local.
- No existe `tools/import_sprite.py`; el importador de Prometheus y la tabla
  versionada con `MAGIC`, `ver`, `count` y `stride` siguen pendientes del gate.
- No se validó una Demo jugable ni el boot directo.

## Referencias

- `mmzret/rmz3` está clonado en `ref/rmz3` (commit `5cbc07f`; SHA-1 JP declarado
  en su README: `ff7a801776dc76e6d8c7ef73a6660ae732934a3f`). Se usó como referencia
  lógica y para reconstruir blobs, no como prueba runtime USA.
- Una referencia histórica `brodieberger/MMZero3Archipelago` (HEAD `3515d807`)
  no está presente en `ref/` al revisar este lote. Sus constantes son
  patch-specific y no se copiaron como offsets vanilla USA/EX.
- `Ajarmar/zeroprac` sigue sin clonar ni validar.
