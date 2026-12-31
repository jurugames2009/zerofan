# Tablas de datos

No hay tablas de juego en M0. Toda tabla futura debe llevar cabecera versionada
`MAGIC`, `ver`, `count` y `stride`, y un parser en `tools/` que no hardcodee el
tamaño de fila.
