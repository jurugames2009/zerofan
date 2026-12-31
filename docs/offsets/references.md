# Referencias JP y mappings USA

Fuente local: `ref/rmz3`, commit `5cbc07f`. Estas rutas y símbolos se leyeron en la
decompilación japonesa; los nombres JP no son símbolos USA ni hooks autorizados.

- `src/weapon/weapon.c`: `gWeaponFnTable`, `gWeaponTileNum`, `gWeaponPalIDs`.
- `src/cyberelf.c`: `gElfFnTable`, `gElfEcCosts`, `gElfBreedInfo`.
- `src/boss/copy_x.c`: `gCopyXRoutine`, `sCopyXUpdates`, `sCopyXHitboxDefs`.
- `src/data/animation/sprite_chara.s` y `src/data/graphic_table/sprite_chara.s`:
  tablas generales y recursos de personaje.

Para Copy X sí hay mappings estáticos USA comprobados en
`copyx_entity.md` y `copyx_sprites.md`, con bytes y punteros verificados por
`tools/verify_copyx.py`. No se copió una dirección JP sin esa comprobación.

La decompilación es de la ROM JP vanilla. No contiene por sí sola la tabla de
Cyber-Elves introducida por EX; para esa tabla hay que auditar el diff del IPS y
localizar su destino en USA por signature scan. La entidad Copy X ya tiene una
referencia estática localizada; la auditoría X-2 también comprobó una tabla de
stages candidata, plantillas y prefijos de scripts. La ejecución de la arena y la
cámara, los datos de las cinemáticas EX y el comportamiento runtime siguen
pendientes.
