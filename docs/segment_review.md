# Revisión de segmentación de Prometheus

Fecha: 2026-12-31.

## Decisión humana registrada

El usuario revisó `review_contact_sheet.png` y aceptó los boxes como **propuesta
de segmentación** mediante la pregunta de Arena. Esta decisión no aprueba
categorías, poses, efectos OM, frames mínimos ni una importación al ROM.

- Fuente: `mmzx1_prometheus.gif` (747×794, un frame).
- Componentes alfa raw: 111.
- Candidatos retenidos: 105; ruido filtrado: 6.
- Bandas Y detectadas: 11; `row`/`column` sólo ordenan la revisión.
- Categorías: las 105 permanecen en `sin_clasificar`.
- Inventario: `out/segment_sheet/inventory.json`; plantilla de overrides:
  `out/segment_sheet/review_template.json`.

## Límites

Los boxes pueden servir para una revisión posterior, pero no autorizan recortar
tiles, cuantizar, reservar una paleta OBJ ni modificar VRAM/SRAM. La revisión de
categorías y la selección de frames siguen pendientes. No se realizó ninguna
importación ni prueba visual en emulador.
