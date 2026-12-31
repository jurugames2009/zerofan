# Mega Man Zero: Cross the Megaverse

## Estado cerrado de esta entrega

**M0 — andamiaje verificable**. La base canónica es la ROM USA limpia más el IPS
local `z3-ex.ips`, identificado por el paquete como *Mega Man Zero 3 EX* v1.0.
La Demo 0 «Duelo» sustituye a la grieta 01: Start → arena cerrada → Prometheus
(ZX) de dos fases → texto → título. No hay hub, mapa, misiones ni guardado
completo; como máximo un flag aislado de «duelo superado» cuando se valide SRAM.

Esta entrega no implementa todavía esa Demo: M0 sólo deja reproducible la base.
No se inventan offsets, funciones, herramientas ni assets para saltarse el gate.

## Base y verificación

| Dato | Valor |
|---|---|
| ROM limpia USA | `Mega Man Zero 3 (USA).gba` |
| CRC32 limpio | `2784F3F2` |
| SHA-1 limpio | `403a78f2cad93d41e4b0f2e520ce08026531664b` |
| Parche local | `z3-ex.ips` |
| SHA-1 del IPS | `d3d2239d753cc2be9ab383a8930e662baeddc49b` |
| Resultado M0 | `rom/base-ex.gba` (generado, ignorado) |
| SHA-1 del resultado | `b3d4d96f8d6fa3cff5f1a6b6258831cca57ba3e3` |
| Tamaño del resultado | 8.506.025 bytes (`0x81CAA9`) |

La ficha pública de EX v1.0 en https://www.romhacking.net/hacks/10627/ confirma
el autor, la versión, la ROM base USA y los hashes limpios anteriores. No se ha
comparado binariamente el IPS local con una descarga oficial independiente;
por eso el hash del resultado es el hash observado de esta entrada local, no un
hash oficial publicado del ROM parcheado.

### Semántica IPS utilizada

`tools/ips.py` implementa registros literales y RLE, rechaza datos después de
EOF y solapamientos, y extiende la salida con ceros si un registro queda después
del EOF del ROM original. El parche local tiene 282 registros; dos escribe en
`0x800000` y `0x80FFFF`, por lo que el resultado crece desde `0x800000` hasta
`0x81CAA9`. No se modifica el ROM limpio ni se toca SRAM.

## Reglas duras

1. Verificar antes de afirmar; cualquier dato no comprobado va a
   `docs/unverified.md`.
2. Todo hook requiere origen JP, destino USA por signature scan, motivo, autor y
   fecha. No hay hooks en M0.
3. Toda tabla nueva lleva `MAGIC`, `ver`, `count` y `stride`, con parser en
   `tools/`; todavía no se crea ninguna tabla de juego.
4. No tocar el rango de guardado original sin mapa SRAM validado.
5. No distribuir ROMs. `rom/` y `ref/` están en `.gitignore`.
6. Cada hito debe terminar con un ROM que arranca, llega al menú y se puede
   jugar hasta el punto declarado. El gate de emulación queda pendiente.

## Estructura actual

```
PROJECT.md  PROGRESS.md  CREDITS.md  base.sha1  patch.sha1
build.sh  README.md  .gitignore
tools/       ips.py, verify_base.py, verify_copyx.py, helpers PNG/GIF/LZ77 y pruebas
rom/         salidas locales ignoradas
ref/         referencias locales ignoradas
asm/         sin hooks hasta localizar y verificar sus destinos
data/        sin tablas de juego hasta tener cabecera y parser
patch/       BPS sólo en M6
docs/        offsets, paletas, narrativa y datos no verificados
```

## Demo 0 — alcance cerrado, todavía no ejecutado

- Shell: entidad de Copy X, sólo después de verificar su máquina de estados y su
  sala en la ROM USA. Conservar teleport/dash/proyectiles si el shell lo admite.
- Jugador: sable, buster y Recoil Rod con mejoras EX, sin alterar la hitbox del
  jugador para compensar escala.
- Fases: fase 1 barrido y teleport-dash; fase 2 añade orbe oscuro y mayor
  frecuencia. Las hitboxes, daños, cooldowns y frames todavía están por verificar.
- Sprite: hoja local `mmzx1_prometheus.gif`, cuantización a 15 colores + índice 0
  transparente, una paleta OBJ fija documentada, tiles 4bpp, piezas OAM de máximo
  64×64, LZ77 y tabla de animación. El recorte por rejilla y los frames mínimos
  deben derivarse de la hoja, no suponerse.
- Persistencia: ningún acceso a SRAM en M0; el flag aislado requiere página y
  checksum propios validados.
- Boot directo: requiere un hook de carga de escena y reutilización verificable del
  salto de cinemáticas EX; ambos están pendientes.

## Gates

- **M0 local:** hashes y reconstrucción determinista — completado para el input
  suministrado localmente; ver `PROGRESS.md`.
- **M0 externo:** identidad binaria oficial del IPS, permiso de z2hackman y
  arranque en emulador — pendientes.
- **M1/P0:** expansión, allocación, hook visible y boot a la arena — bloqueados
  hasta completar la verificación de offsets/RAM y disponer de emulador. ARMIPS
  sólo está clonado como fuente; no se compiló ni se usó para hooks.
- **M2–M6:** no comenzados; sus criterios del paquete se conservan como hoja de
  ruta, no como trabajo realizado.
