# Cross the Megaverse

Hackrom de *Mega Man Zero 3* (GBA). El alcance inmediato es la Demo 0 «Duelo»;
estamos en M0, la verificación reproducible de la base.

## Inputs locales (no distribuir)

El build espera estos archivos en la raíz, o permite indicar rutas con variables:

- `Mega Man Zero 3 (USA).gba`: ROM limpia USA.
- `z3-ex.ips`: parche *Mega Man Zero 3 EX* v1.0 suministrado localmente.
- `base.sha1`: SHA-1 del resultado base congelado en M0.
- `patch.sha1`: SHA-1 del IPS local congelado.

No se versionan ni distribuyen ROMs generadas. `rom/` y `ref/` están ignorados.

## M0

```sh
./build.sh          # verifica inputs, aplica IPS y escribe rom/base-ex.gba
./build.sh verify   # reconstruye en memoria y comprueba los hashes, sin escribir
python3 -m unittest discover -s tests -v
```

El script detiene la construcción si el CRC32/SHA-1 del ROM limpio no es
`2784F3F2` / `403a78f2cad93d41e4b0f2e520ce08026531664b`, si cambia el IPS o si
el resultado no coincide con `base.sha1`.

## Estado y límites

Ver `PROJECT.md`, `PROGRESS.md` y `docs/unverified.md`. Hay mappings estáticos
Copy X documentados en `docs/offsets/`, pero todavía no hay hooks, mapa RAM/SRAM
validado ni una prueba de arranque en emulador. No se debe avanzar a M1 o a la
Demo 0 sobre esas suposiciones.
