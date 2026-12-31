# Copy X: entidad y código USA (verificación estática)

Fecha: 2026-12-31. Este documento describe bytes leídos del ROM USA limpio y del
`rom/base-ex.gba` local. No es una prueba de arranque, de allocación RAM ni una
autorización de hooks.

## Reproducir la comprobación

```sh
python3 tools/verify_copyx.py --patched-rom rom/base-ex.gba
```

El verificador sólo lee archivos. Reconstruye los blobs desde `ref/rmz3`
(commit `5cbc07f`) y comprueba los records, punteros y payloads. También pasa en
el ROM limpio; el IPS local no cambia estas regiones inspeccionadas.

## Convenciones

- `archivo` es el offset desde el inicio del archivo GBA.
- `CPU` es `0x08000000 + archivo` para datos ROM.
- Los punteros de funciones Thumb se guardan con bit 0 en 1. La columna
  `código` quita ese bit; no se debe ensamblar sobre el valor con bit 1.
- Los nombres JP se usan para identificar la estructura de referencia. Un nombre
  no implica que el ROM USA tenga un símbolo con ese nombre.

## Tabla de rutinas y funciones

| Elemento | archivo | CPU | Evidencia |
|---|---:|---:|---|
| `gBossFnTable` | `0x0035E0E8` | `0x0835E0E8` | 25 punteros a rutines de 5 funciones; entrada 15 = Copy X |
| entrada `BOSS_COPY_X` (15) | `0x0035E124` | `0x0835E124` | apunta a `0x0836031C` |
| `gCopyXRoutine` | `0x0036031C` | `0x0836031C` | cinco punteros, orden INIT/UPDATE/DIE/DISAPPEAR/EXIT |
| `CopyX_Init` | `0x000553C0` | `0x080553C0` | puntero guardado `0x080553C1` |
| `CopyX_Update` | `0x0005568C` | `0x0805568C` | puntero guardado `0x0805568D` |
| `CopyX_Die` | `0x000557BC` | `0x080557BC` | puntero guardado `0x080557BD` |
| `DeleteBoss` genérico | `0x0003D374` | `0x0803D374` | puntero guardado `0x0803D375`; limpia DISPLAY y selecciona EXIT |
| `DeleteEntity` genérico | `0x000071B0` | `0x080071B0` | puntero guardado `0x080071B1`; desenlaza y devuelve a la lista libre |
| `CopyX_OnHit` | `0x000577D4` | `0x080577D4` | puntero guardado `0x080577D5`, pasado por el init a la hitbox |
| `sCopyXUpdates` | `0x00360330` | `0x08360330` | 39 punteros Thumb; referenciada desde Update |
| `sCopyXDeads` | `0x003603CC` | `0x083603CC` | 5 punteros Thumb; referenciada desde Die |
| `sCopyXHitboxDefs` | `0x003603E0` | `0x083603E0` | 10 registros de 24 bytes = 240 bytes |

La rutina guardada en USA es exactamente:

```text
INIT       0x080553C1  -> código 0x080553C0
UPDATE     0x0805568D  -> código 0x0805568C
DIE        0x080557BD  -> código 0x080557BC
DISAPPEAR  0x0803D375  -> código 0x0803D374
EXIT       0x080071B1  -> código 0x080071B0
```

El init contiene el literal `0x0000B319`, que es `MOTION(CM179_COPY_X, 25)` con
el encoding JP `(sprite << 8) | animation`. También pasa `0x083603E0` a
`ResetBossBody`. Update lee el literal `0x020301A0` y el campo `+8`, coherente
con `gStageRun.missionStatus`; Die lee `0x083603CC` para la tabla de muerte.
Estas son referencias estáticas, no hooks.

## Instrucción USA que carga HP = 64 (verificada byte a byte)

En `CopyX_Init`, archivo/CPU `0x00055584..0x0005558F` (la última instrucción
es el `ldr` del callback en `0x0005558E..0x0005558F`):

```text
00055584  3E 49       ldr r1, [pc, #0xF8]  ; pool 0x08055680 -> 0x083603E0 (hitbox)
00055586  38 1C       adds r0, r7, #0       ; r0 = boss
00055588  40 22       movs r2, #0x40        ; r2 = 64; argumento HP
0005558A  E7 F7 23 FF bl   0x0803D3D4       ; ResetBossBody USA
0005558E  3D 49       ldr r1, [pc, #0xF4]  ; pool 0x08055684 -> 0x080577D5 (callback)
```

Los bytes exactos de la secuencia son `3E 49 38 1C 40 22 E7 F7 23 FF`. El literal
de callback está en `0x00055684`, y el pool de hitbox en `0x00055680`; son literales
distintos. `ResetBossBody` en `0x0803D3D4` guarda `r2` con signo extendido y
lo entrega a `Hitbox_InitBodyWithOwner`. Por tanto, 64 es HP inicial del body;
**no** es una instrucción para cambiar el estado, la forma ni la animación.
Esta es la única instrucción USA documentada como carga de HP 64; el resto de la
transición de forma sigue siendo una revisión de rutinas, no una afirmación de
cambio de HP.

### Umbrales de cambio de modo (estática USA)

El layout JP `BossCopyX` coloca `modeChangeHp` en `+0xD8` y `counterHp` en
`+0xDD`. En el init USA, las stores en `0x000555F0..0x000555FB` escriben
`60` como `s16` en `+0xD8` y `48` como `s8` en `+0xDD`; son inicializaciones de
umbrales, no una instrucción de cambio de forma. `sCopyXUpdates[2]` guarda el
puntero Thumb `0x08055885` (código `0x08055884`), correspondiente a
`CopyX_ChooseNextMode` en el orden JP. El bloque USA `0x0005595C..0x0005597D`
lee `modeChangeHp` de `+0xD8` y HP del body desde `+0xA4`, compara con signo,
llama a `0x0805791C`, escribe el byte `1` en `+0x0E` (en el layout JP eso es
`mode[2]`) y guarda `body.hp - 8` en `+0xD8`. La firma exacta está en
`tools/verify_copyx.py`. Esto confirma bytes y offsets estáticos de ese umbral;
no demuestra por sí solo una segunda fase, su transición runtime ni el
comportamiento de Prometheus.

## Hitboxes

El blob de 240 bytes en `0x003603E0` coincide con `sCopyXHitboxDefs[10]` del C JP
(`src/boss/copy_x.c`, líneas 1609..1718). Los rangos están en coordenadas Q8
(`PIXEL(n) = n * 256`). Los registros 5 y 7, los hurt `METAL`, tienen
`noDamage=0xFFFFFFFF`; los hurt normales 1, 3 y 9 tienen cero. No se modificó
ninguna hitbox.

## Literales de código y candidatos RAM

Los valores siguientes se leen de pools literales en el código USA. La primera
columna es el offset del literal; la segunda es el valor cargado.

| literal archivo | valor | interpretación |
|---|---:|---|
| `0x0005565C` | `0x085D78F8` | `gObjectGraphics`, tabla de objetos |
| `0x00055660` | `0x0202FA10` | base usada como `gObjectTilenums` por la macro JP |
| `0x00055668` | `0x0202F810` | base usada como `gObjectPalIDs` por la macro JP |
| `0x00055680` | `0x083603E0` | `sCopyXHitboxDefs` |
| `0x00055684` | `0x080577D5` | callback `CopyX_OnHit` (Thumb) |
| `0x00055688` | `0x0835E0E8` | `gBossFnTable` |
| `0x00055704` | `0x020301A0` | base candidato de `gStageRun` |
| `0x00055708` | `0x0835E0E8` | `gBossFnTable` en Update |
| `0x000557B8` | `0x08360330` | `sCopyXUpdates` |
| `0x000557DC` | `0x083603CC` | `sCopyXDeads` |
| `0x00057800` | `0x0202F5C0` | literal usado por `CopyX_OnHit`; nombre runtime pendiente |
| `0x000071D0` | `0x020002A4` | literal usado por `DeleteEntity`; nombre runtime pendiente |

**No son un mapa RAM validado.** En particular, `gObjectTilenums`,
`gObjectPalIDs`, `gStageRun`, `pZero2` y `pCurEntityHeader` requieren confirmación
de allocación/ejecución antes de usarlos para una reserva o hook. Los valores de
Archipelago no se copiaron como evidencia.

## Estados: punteros observados

Los índices siguen el orden de las tablas JP. Las direcciones USA se verificaron
como punteros Thumb válidos; la recuperación de cada nombre de función en USA
todavía no se afirma por símbolo.

### Updates y death
#### updates
| i | puntero guardado | código Thumb | archivo código |
|---:|---|---|---|
| 0 | 0x080557E1 | 0x080557E0 | 0x000557E0 |
| 1 | 0x080557FD | 0x080557FC | 0x000557FC |
| 2 | 0x08055885 | 0x08055884 | 0x00055884 |
| 3 | 0x08055B05 | 0x08055B04 | 0x00055B04 |
| 4 | 0x08055B29 | 0x08055B28 | 0x00055B28 |
| 5 | 0x08055B69 | 0x08055B68 | 0x00055B68 |
| 6 | 0x08055C55 | 0x08055C54 | 0x00055C54 |
| 7 | 0x08055D19 | 0x08055D18 | 0x00055D18 |
| 8 | 0x08055E35 | 0x08055E34 | 0x00055E34 |
| 9 | 0x08055EA9 | 0x08055EA8 | 0x00055EA8 |
| 10 | 0x08055EE1 | 0x08055EE0 | 0x00055EE0 |
| 11 | 0x08055F35 | 0x08055F34 | 0x00055F34 |
| 12 | 0x08055FE9 | 0x08055FE8 | 0x00055FE8 |
| 13 | 0x08056021 | 0x08056020 | 0x00056020 |
| 14 | 0x080560CD | 0x080560CC | 0x000560CC |
| 15 | 0x08056115 | 0x08056114 | 0x00056114 |
| 16 | 0x080562AD | 0x080562AC | 0x000562AC |
| 17 | 0x08056375 | 0x08056374 | 0x00056374 |
| 18 | 0x08056409 | 0x08056408 | 0x00056408 |
| 19 | 0x08056471 | 0x08056470 | 0x00056470 |
| 20 | 0x08056545 | 0x08056544 | 0x00056544 |
| 21 | 0x080565FD | 0x080565FC | 0x000565FC |
| 22 | 0x080566ED | 0x080566EC | 0x000566EC |
| 23 | 0x08056761 | 0x08056760 | 0x00056760 |
| 24 | 0x080567D1 | 0x080567D0 | 0x000567D0 |
| 25 | 0x080568F9 | 0x080568F8 | 0x000568F8 |
| 26 | 0x08056945 | 0x08056944 | 0x00056944 |
| 27 | 0x080569E1 | 0x080569E0 | 0x000569E0 |
| 28 | 0x08056A21 | 0x08056A20 | 0x00056A20 |
| 29 | 0x08056ABD | 0x08056ABC | 0x00056ABC |
| 30 | 0x08056AFD | 0x08056AFC | 0x00056AFC |
| 31 | 0x08056BA9 | 0x08056BA8 | 0x00056BA8 |
| 32 | 0x08056C0D | 0x08056C0C | 0x00056C0C |
| 33 | 0x08056C51 | 0x08056C50 | 0x00056C50 |
| 34 | 0x08056D95 | 0x08056D94 | 0x00056D94 |
| 35 | 0x08056ED1 | 0x08056ED0 | 0x00056ED0 |
| 36 | 0x08057011 | 0x08057010 | 0x00057010 |
| 37 | 0x080570D1 | 0x080570D0 | 0x000570D0 |
| 38 | 0x08057179 | 0x08057178 | 0x00057178 |
#### deads
| i | puntero guardado | código Thumb | archivo código |
|---:|---|---|---|
| 0 | 0x08057241 | 0x08057240 | 0x00057240 |
| 1 | 0x08057455 | 0x08057454 | 0x00057454 |
| 2 | 0x0805755D | 0x0805755C | 0x0005755C |
| 3 | 0x080575CD | 0x080575CC | 0x000575CC |
| 4 | 0x08057679 | 0x08057678 | 0x00057678 |

## Auditoría de eventos, sala y VRAM

Las siguientes entradas combinan referencias JP y una región USA identificada por
bytes; ninguna autoriza modificar estados. Se conserva el orden de las rutinas y
tablas para que cualquier corrección posterior pueda compararse por índice.

### Región USA de scripts y plantillas X-2 (estática)

La candidata a `gStageScriptList` de 18 punteros está en archivo `0x00349844`;
su entrada 10 (posición `ST_AREA_X2` en la referencia JP) contiene `0x08351B08`,
que apunta a una tabla USA de 13 scripts en archivo `0x00351B08`. Las plantillas
de cámara están en
`0x00351018..0x0035106F` y las siete plantillas de actors en
`0x00351070..0x003510DF`. La plantilla de Copy X es
`02 0F 00 00 00 F0 10 00 00 C0 01 00 00 00 00 00` en `0x003510B0`:
`ENTITY_BOSS`, `BOSS_COPY_X=15`, coordenadas Q8 `(4336,448)`, `xflip=0`
(`DIR_LEFT` en JP) y `yflip=0`.
Las plantillas de X hologram son `06 15 39 00/01 ...` en `0x003510C0` y
`0x003510D0`; el segundo byte `0x15` es `SOLID_ACTOR=21` y el tercero `0x39` es
`ACTOR_AREA_X2_X=57` según los IDs JP. Estas son comprobaciones de estructura y
bytes, no una prueba de que el script se ejecute en la Demo.

La tabla USA contiene los punteros a scripts `0x083510E0`, `0x08351168`,
`0x083511C8`, `0x08351220`, `0x08351278`, `0x083512D8`, `0x083513D8`,
`0x083514C8`, `0x08351588`, `0x08351770`, `0x08351798`, `0x08351A08` y
`0x08351A80`. Los índices 5 y 6 son las entradas de misión y reintento y ambos
contienen `CUTSCENE_START(28)`; el índice 7 reinicia las plantillas y la cámara
del checkpoint del boss; 8 es la cinemática de victoria (incluida la pantalla de
resultado), 9 es el resultado y 10 la salida posterior. Estas correspondencias
se apoyan en los bytes USA y en el orden JP, pero los nombres de función USA no
se han recuperado por símbolo. El verificador comprueba los 13 punteros, las dos cámaras
de 44 bytes, los siete actors de 16 bytes y los prefijos alineados de los scripts
5/6/7/8/9/10, incluidos los identificadores de cinemáticas 28/29/30 y los comandos
de resultado. Los conteos de comandos incluyen `END`; las comprobaciones son
estáticas y no implican equivalencia de scripts completos ni ejecución runtime.
No se modificó ningún script.

### Eventos y cinemáticas de la misión X-2

`ref/rmz3/src/stage/area_x2/update.c` define `AreaX2_MissionUpdate` con checkpoints
0..7 y fases `INIT`, `MISSION_START`, `TO_MIDPOINT`, `TO_GUARDER_ROOM`,
`GUARDER_ROOM`, `GUARDER_ROOM_RETRY`, `BOSS_START`, `BOSS`, `BOSS_CLEARED`, `END`.
El evento del boss se dispara cuando Zero alcanza `x >= PIXEL(4080)` (1.044.480);
las transiciones anteriores usan `x >= PIXEL(3824)` y `x >= PIXEL(3856)` y límites
Y `PIXEL(2080)` / `PIXEL(480)`. Al comenzar el boss se apaga el sweep de enemigos;
al terminar se deshabilitan hitboxes, se apaga el temporizador y se activa el
script de resultado. Estas condiciones son leads para localizar `AreaX2_MissionUpdate`
en USA; no se afirmaron como offsets ejecutados.

`src/stage/area_x2/script.c` contiene 13 scripts (0..12). El índice 5 es la
entrada de batalla de la misión, 6 la entrada de reintento y 7 la reanudación
desde el checkpoint del boss; 8 es la cinemática de victoria, 9 el resultado y
10 la salida tras el resultado. El boss se genera con `ENTITY_BOSS, BOSS_COPY_X` en
`Entity_083548D8`, coordenadas JP `PIXEL(4336), PIXEL(448)` y mirado a la izquierda.
Los scripts 5/6 hacen `SPAWN(1, Entity_083548D8)`, esperan el cambio de área, inician
`CS_AREAX2_BOSS` (28), bloquean entrada, fijan los límites de cámara
`1060864..1138688`, después cambian al límite izquierdo `1044480` y reanudan el
combate. El script 8 emite `SIGNAL_BOSS_DEATH(1)` sólo después de las líneas de
victoria y luego activa señales del actor de X; no inventa una segunda fase en el
init del boss. Los scripts 9 y 10 contienen el resultado y `CS_AREAX2_30` (30).

En `src/stage/resistance_base/script.c`, los mensajes de Copy X y las imágenes
`BG_CS_COPYX_BROADCAST` (119) forman otra secuencia previa/post X-2. La imagen JP
es `gGraphic_CsCopyXBroadcast`: 8bpp, tamaño comprimido 17.416, `rowsize=256`,
paleta de 224 bytes en `dst=2`. No se usó como evidencia de que el ROM USA tiene
los mismos blobs en las mismas direcciones. Las cinemáticas 28/29/30 y la imagen 119
requieren localización independiente de sus datos en USA/EX; los identificadores
28/29/30 sí aparecen como campos estáticos en los scripts USA verificados.

### Transformación, segunda forma y muerte

En `src/boss/copy_x.c`, el init JP llama `SetSpriteTableChara`, `ResetBossBody(...,64)`
y selecciona animación 25. Las 39 rutinas de actualización y las cinco de muerte ya
están inventoradas arriba. La fuente muestra cambios de elemento/modo, señales de
muerte, partículas de láser y límites de sala; **no se modificó ninguna tabla ni
ningún estado**. La segunda forma/transformación debe auditarse por las rutinas
relacionadas con `CopyX_Appear`, `CopyX_Death4`, `CopyX_ReflectLaser` y las
señales del script, no por el literal HP 64. Las cinco rutinas `CopyX_Deads`
(0..4) son la secuencia de muerte JP; los spawns de entidades/proyectiles/VFX se
deben resolver por índice USA antes de cambiar cualquier comportamiento.

`src/solid/actor.c` contiene además dos apariciones narrativas de Copy X fuera del
combate: `Actor_UpdateSpacecraftCopyX` (tile base `0x340`, paleta 7, animación 25)
y `Actor_UpdateCopyXSeated` (tile base `0x200`, paleta 4, animación 29). Son
referencias JP de uso de recursos, no estados del boss. `src/stage/area_x2/script.c`
también genera `ACTOR_AREA_X2_X` como holograma posterior. No se copia su layout
de VRAM como reserva.

### Sala, hazards y scroll

La sala JP es `ST_AREA_X2` (10), con `gAreaX2MapDef` y 36 plantillas de spawn
(`gAreaX2Entity`) más preloads. Los platforms `SOLID_PLATFORM_AREAX2_WEILLABO`
(índices 7..10) se mueven verticalmente en `src/solid/platform_areax2_weillabo.c`:
`tmp = work[0] * 64 + gWorld.work.areaX2.unk_008`, `val = tmp & 0xFF`; la primera
mitad usa `y = val * 0xC0 - PIXEL(48)` y la segunda invierte el signo. El desplazamiento
de fase es de 64 frames y la pendiente es `0xC0` en Q8, **no un ciclo de 64/192 px**.
Son plataformas dinámicas, no hitboxes del boss. No se creó ni modificó ninguna
hazard en USA.

La cámara inicial JP tiene límites X `0..PIXEL(15360)`, Y `0..PIXEL(10240)`; la
cámara de combate usa `CHASE_MODE_B3`, límites X `PIXEL(4144)..PIXEL(4448)`, Y
`0..PIXEL(10240)`. El script de combate cambia explícitamente los límites como se
describió arriba. El mapa usa `scrollRate={{0x100,0x100},...}` en las tres capas.
`AreaX2_Layer3Draw` hace raster scrolling del BG3 con `Intr_RequestRaster32`,
tres zonas de velocidad (`>>3`, `>>4`, `>>5`) y una zona fija con offset X
`(viewportX - 3840) >> 3`. `AreaX2_Layer5Update` incrementa `unk_10` y escribe
`scrollOffset.y = -unk_10` hasta `-180` (si `gWorld.state[0] == 3`, lo fija
directamente a `-180`); no va de `-180` a `+180`. `AreaX2_Layer2Draw` modula el
blend con un ciclo de 256 frames. Estos son los mecanismos que hay que localizar y medir en USA, no una
promesa de que la arena EX ya scrollée igual.

### Inventario de recursos y VRAM

Los 22 records de personaje `0x004CAE90` son 4bpp, `tileId=512`, paletas de 32
bytes con `dst=4`. Sus longitudes almacenadas suman **35.712 bytes = 1.116 tiles**
(`0x8B80`). Los PNG completos suman **36.736 bytes = 1.148 tiles** (`0x8F80`);
la diferencia de **1.024 bytes = 32 tiles** son sufijos de tiles vacíos omitidos
por los records. No se debe mezclar el tamaño comprimido/rom con el tamaño del
lienzo al calcular VRAM.

OBJ VRAM0 es `0x06010000..0x06017FFF`, es decir **32.768 bytes = 1.024 tiles 4bpp**.
Los siete objetos OM091..OM097 tienen rangos contiguos JP `576..1021`, 446 tiles
descomprimidos (`14.272 bytes`), pero eso no significa que todos estén cargados
simultáneamente en el boss. Esos `tileId` **están dentro del intervalo 0..1023**
de OBJ0; no exceden por sí solos ese rango. La macro JP calcula el destino como
`(gObjectTilenums[id] - g->tileId) * 32 + 0x10000`, por lo que la base dinámica,
los assets previos y las transferencias determinan la dirección real. No se debe
copiar ciegamente `tileId` como dirección OBJ0 ni asumir un layout simultáneo.
La carga real, los `gObjectTilenums` dinámicos y las transferencias pendientes
requieren write breakpoints y trazas de VRAM. **No se recortó arte ni se declaró
una reducción final.**

Para una posible carga de las 22 hojas completas en OBJ0, la aritmética de capacidad
sería: 1.148 tiles - 1.024 = **124 tiles = 3.968 bytes por encima**, no 92 tiles.
La cifra de 92 tiles/2.944 bytes aplica sólo a las 1.116 tiles almacenados y no es
el cálculo final del lienzo completo. Como los 22 records comparten `tileId=512`
y se cargan por texture, la solución no puede deducirse sumando todo: hay que
auditar los 99 metasprites y las transferencias por frame para elegir un subconjunto,
recortar tiles vacíos o reutilizar VRAM. El trim queda **pendiente de revisión de
animaciones**; no se eliminó ningún tile.

### Propuesta de paleta OBJ (reserva propuesta, no aplicada)

El inventario Copy X usa 32 bytes (16 colores) por paleta de personaje y OM.
Propuesta para Prometheus: **un slot OBJ 4bpp de 16 colores, 32 bytes**, con
índice 0 transparente y 15 colores opacos. El GIF actual cumple exactamente ese
inventario (15 colores opacos + transparente negro; ningún alfa intermedio), pero
eso no demuestra que el slot esté libre en runtime.

Como punto de partida para la auditoría, se propone evaluar **OBJ paleta 15**.
En el hardware GBA, `OBJ_PLTT` empieza en `0x05000200` y cada paleta ocupa 32
bytes; por tanto paleta 15 sería `0x050003E0..0x050003FF`. Es sólo una dirección
lógica de hardware, **no una reserva realizada ni una afirmación de que el slot
está libre en runtime**. Antes de aplicarla hay que inspeccionar los
`dst` de todos los graphics cargados, las preloads de la sala y las escrituras a
`OBJ_PLTT`; si 15 está ocupado, se elegirá otro slot con el mismo tamaño y se
documentará el cambio. La reserva definitiva queda pendiente de write breakpoints.

## Límites

- No se ensambló ningún hook ni se escribió SRAM/VRAM; no se modificó ninguna
  tabla de estados.
- No se validó el boot, el menú, la ejecución de la arena y la cámara, los datos
  de las cinemáticas EX ni el comportamiento runtime de las dos fases. Las
  plantillas y prefijos X-2 comprobados son evidencia estática solamente.
- Las tablas de estados son datos estáticos; no equivalen a una Demo jugable.
- Los cálculos VRAM anteriores son aritmética de inventarios, no una prueba de
  layout simultáneo ni una reducción aprobada.
