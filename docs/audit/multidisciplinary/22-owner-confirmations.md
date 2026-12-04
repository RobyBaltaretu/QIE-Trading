# 22 — Confirmaciones del propietario posteriores a la auditoría

| Fecha | Tema | Confirmación | Efecto en la auditoría |
|---|---|---|---|
| 2026-12-04 | C07 / QIE-AUD-900, 1002: panel publicado por cloudflared | El propietario confirma que el hostname del túnel tiene **Cloudflare Access** activo. | Se descarta la escalada a P0. C07 baja de P1 probable a **P2 mitigado**: el acceso desde Internet exige autenticación de Access. Siguen abiertos, con prioridad menor: validar `Host`, autenticar los `/api/*` en el propio panel (defensa en profundidad) y desacoplar el túnel de la infraestructura de KOGNIT, por el aislamiento declarado entre proyectos. La iniciativa A7 del roadmap pasa de prioridad 1 a 2. |

## Nota operativa derivada de la consulta sobre TradingView (2026-12-04)

Si el propietario opera **manualmente** desde TradingView sobre la **misma** cuenta Alpaca Paper que usa QIE, esas órdenes no pasan por el gateway, las reservas ni el ledger de QIE. Además, los eventos de órdenes ajenas pueden detener el stream de QIE (QIE-AUD-401). Recomendación: usar **una cuenta paper de Alpaca distinta** para la operativa manual desde TradingView.
