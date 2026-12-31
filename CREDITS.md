# Créditos y permisos

## Obra original

- **Capcom / Inti Creates**: *Mega Man Zero 3* y *Mega Man ZX*; los derechos de
  los personajes, arte y ROM pertenecen a sus titulares.
- **z2hackman**: *Mega Man Zero 3 EX* v1.0. Referencia pública:
  https://www.romhacking.net/hacks/10627/ . El parche se usa localmente como
  input del build; **no se ha solicitado ni recibido permiso para redistribuirlo
  o para distribuir una ROM derivada**. Ese permiso sigue pendiente.
- **Ripper de Prometheus**: el archivo local `mmzx1_prometheus.gif` no incluye
  metadatos que identifiquen al ripper o a la página de origen. No se inventa un
  crédito; queda pendiente de identificación antes de distribuir sprites.

## Referencias técnicas

- `mmzret/rmz3`: decompilación JP clonada en `ref/rmz3` (commit `5cbc07f`) como
  referencia lógica; no se copiarán offsets de JP a USA sin signature scan y
  registro en `docs/offsets/`.
- `Ajarmar/zeroprac`: referencia de hooking ARMIPS sobre Rockman Zero 3; todavía
  no clonada ni validada.
- `brodieberger/MMZero3Archipelago`: referencia clonada en `ref/MMZero3Archipelago`
  (HEAD `3515d807`); sus constantes son patch-specific y no validan el mapa RAM USA.

## Avisos

- No se distribuye la ROM limpia ni el ROM parcheado con este cambio.
- Los créditos de Capcom/Inti y z2hackman no equivalen a permiso de distribución.
- La identificación del ripper y los permisos de los assets de ZX quedan abiertos.
