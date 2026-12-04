# Resumen E03 — Estadístico financiero / Model Risk

**Veredicto.** La certificación controla bien los falsos positivos, pero eso se debe a la conjunción de folds, no al alpha declarado. Su potencia es casi nula frente a ventajas realistas y decrece al añadir datos. Además, el simulador de entrada limit es optimista y la expiración de la señal se usa como time-stop, lo que no coincide con paper. No existe evidencia estadística real. **Rigor estadístico: 3/10** (cobertura ≈90 %).

## Controles (cadena real quant_orchestrator → bootstrap → certification → registro)

- **(a) Negativo:** 2.000 experimentos (100 datasets × 20 variantes aleatorias, 640 sesiones, sin costes). Pasan 0 %; el holdout no se abre nunca. La mejor variante por dataset muestra +0,089 R de media. Tasa de "IC>0" por fold: 1,35 %. Réplica verificada contra `simulate_trade` en 1.500 operaciones (0 discrepancias).
- **(b) Positivo** (15 semillas/celda): con +0,20 R/op., 0 % de aceptación con 640, 1.015 y 1.520 sesiones. Con +0,40 R/op.: binaria 27 % / 0 % / 0 %; mixta 80 % / 60 % / 33 %.
- **(c) Intrabarra:** STOP_FIRST, gap del stop y latencia correctos. El gap bajo el stop antes de entrar descarta la operación. El fill limit solo en apertura infla +0,07–0,11 R/op. (diferencia pareada +0,37 R).

## Hallazgos principales

1. **QIE-AUD-305 (P1):** gates por fold con n ≤ 63 → potencia prácticamente nula, y menor con más datos.
2. **QIE-AUD-306 (P1):** fill limit optimista. **QIE-AUD-307 (P2):** se eliminan perdedores con gap bajo el stop.
3. **QIE-AUD-303 (P1):** holdout único solo por `experiment_id`, reutilizable; `negative_results_recorded` fijado a True.
4. **QIE-AUD-300 (P1):** alpha 0,0025 declarativo. **QIE-AUD-302 (P1):** el stress de costes es el mismo test que el IC.
5. **QIE-AUD-308 (P1, probable):** la expiración de la señal hace de time-stop; divergencia probable con paper.

## Respuestas clave

- n = 300 requiere 640 sesiones (2,5 años) con 1 operación/sesión, u 829 sesiones con 0,6. Es imposible por debajo de 0,48 operaciones/sesión.
- 60 sesiones de paper validan la implementación, no la rentabilidad (SE ≈ 0,16 R).
- No hay look-ahead detectado.
- Fuentes externas sin leer: WebFetch tenía el límite de uso agotado.
