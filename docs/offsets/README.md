# Offsets verificados

Hay mappings **estáticos** JP↔USA para la entidad Copy X y sus recursos; se
documentan en:

- `copyx_entity.md`: `gBossFnTable`, `gCopyXRoutine`, init/update/die, hitboxes,
  tablas de estados y literales de código/RAM.
- `copyx_sprites.md`: 22 records `ColorGraphic`, tiles, paletas, animaciones,
  metasprites y objetos OM091–OM097.

La verificación se reproduce con:

```sh
python3 tools/verify_copyx.py --patched-rom rom/base-ex.gba
```

No son hooks ni una validación runtime. Las direcciones RAM listadas como
literales o candidatos no deben usarse para reservas sin confirmar allocación y
ejecución. La auditoría X-2 documenta además una tabla de stages candidata, sus
plantillas y prefijos de scripts estáticos; la ejecución de la arena/cámara, los
datos de las cinemáticas EX, la paleta de Prometheus y el boot siguen pendientes.

Formato para añadir otro par:

```
JP address | USA file offset | USA CPU address | signature / evidence | source | author | date
```

## Referencia JP local

- Repositorio: `ref/rmz3` (`mmzret/rmz3`), commit `5cbc07f`.
- SHA-1 JP declarado por su README: `ff7a801776dc76e6d8c7ef73a6660ae732934a3f`.
- Está disponible para leer lógica, pero no constituye evidencia de una dirección
  USA por sí solo. Los mappings incluidos tienen además bytes/punteros
  comprobados en el ROM USA.
- Las tablas de Elves de EX requieren auditar el diff del parche EX; no se
  copiaron constantes patch-specific de Archipelago.
