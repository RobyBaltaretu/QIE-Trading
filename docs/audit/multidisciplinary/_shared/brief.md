# Brief compartido del comité — Auditoría QIE

Este archivo es el único contexto común para los diez expertos. Cada experto trabaja de forma independiente: **no leas los informes de otros expertos** (`docs/audit/multidisciplinary/0[3-9]-*.md`, `1[0-2]-*.md`, `_work/*-E??.json` ajenos) antes de terminar el tuyo.

## Baseline congelado

- Repositorio: https://github.com/RobyBaltaretu/QIE-Trading (clon local: `/home/claude/qie-trading`)
- Rama `main`, commit `0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7` (2026-12-03 15:11 +0100, "Harden QIE panel reads and preserve observations on transient failures"). Clon superficial (depth 1): no hay historial.
- Árbol limpio, sin cambios locales.
- 267 archivos versionados, ~34.000 líneas. Inventario con hash SHA-256 y criticidad: `docs/audit/multidisciplinary/_shared/inventory.json`.
- Lenguajes: Python 3 (solo stdlib + `websocket-client==1.8.0`), TypeScript/React 19 + Vite 7 + lightweight-charts 5 (frontend), PowerShell (arranque local Windows).
- Entorno de auditoría: Python 3.13, pytest 9, numpy, pandas, scipy disponibles. **Sin hypothesis. Sin `npm install` (red de paquetes bloqueada). Sin acceso de red desde la shell** a Alpaca/Yahoo/SEC, etc.: usa las herramientas WebSearch/WebFetch para investigación externa.

## Baseline de tests (ejecutado por el coordinador)

`python3 -m pytest -q -p no:cacheprovider tests audit-tests` → **589 passed, 2 failed, 77 subtests passed, 14,5 s**.
Fallos: `tests/test_repo.py::test_no_em_dashes_and_no_personal_email` (raya `—` en `qie-paper/dashboard.py`) y `tests/test_repo.py::test_root_matches_the_reel` (el test heredado no conoce `qie-frontend`). No repitas la suite completa; ejecuta solo los tests de tu ámbito si los necesitas.

## Mapa del repositorio

- `qie-research/` (29 archivos): datos Alpaca IEX, calendario/reloj, dataset store, disponibilidad, BCE FX, features, régimen, estrategias, backtest, bootstrap, validación, certificación, métricas, registro de experimentos, replay, point-in-time, policy, sizing, universo, orquestador, CLI.
- `qie-paper/` (38): cliente REST y stream Alpaca, OMS, ejecución, reconciliación bracket, preflight, reservas, risk ledger, snapshots, readiness, recomendación, recuperación, secret store (DPAPI), acceso operador, panel privado, dashboard HTTP, observabilidad, supervisores, CLI, scripts PS1.
- `qie-frontend/` (19): React/TS terminal, gráficos, vistas funcionales, panel privado; `dist/` compilado versionado.
- `trader-*` (11 módulos heredados de day-trader-skill, ~7.400 líneas + SKILL.md que son prompts para Claude): alerts, analyst, broker, budget, entry, exit, news, pelosi, risk (incluye `gateway.py` y `reservations.py` usados por QIE), scanner, timemachine.
- `docs/adr` (4 ADR), `docs/contracts` (19 contratos), `docs/operations` (3), `docs/research/free-data-and-alpaca-policy.md`, `docs/status/first-paper-readiness.md`.
- `tests/` (117 archivos), `audit-tests/test_a02_safety_contract.py`.
- El README raíz describe el proyecto original day-trader-skill; no es fuente fiable del estado actual.

## Restricciones declaradas (a confirmar contra el HEAD)

Capital 200 EUR; presupuesto externo 0 EUR/mes; acciones y ETF de EE. UU.; universo ≤25; Alpaca IEX; long-only; horario regular; sin cortos, margen, apalancamiento ni overnight; paper v1 = 1 acción entera, bracket day limit; riesgo/operación 1 EUR; riesgo abierto 2 EUR; pérdida diaria 3 EUR; semanal 6 EUR; pausa por drawdown 10 EUR; hard stop investigación 20 EUR; exposición bruta 80 %; por símbolo 25 %; por sector 50 %; máx. 4 posiciones; EUR/USD con procedencia verificable; trading real prohibido. Gates de certificación citados: alpha ajustado 0,0025; n efectivo 300 operaciones; PF ≥ 1,3; DD máx. 10R; expectativa neta > 0; IC; walk-forward; holdout una sola vez; estabilidad paramétrica; stress de costes; revisión tras 60 sesiones paper.

## Reglas de seguridad (obligatorias)

- No envíes órdenes (ni reales ni paper), no uses credenciales, no contactes con endpoints de Alpaca, no leas ni crees secretos.
- No modifiques código productivo, tests existentes, docs existentes ni datos. Solo puedes escribir en `docs/audit/multidisciplinary/` (tu informe, tus fragmentos en `_work/`, tus scripts en `scripts/`) y en un directorio temporal propio `/tmp/qie-audit-EXX/`.
- Los scripts de prueba deben importar el código del repo sin alterarlo (como hacen `tests/_load.py` y los tests existentes) y usar datos sintéticos o los fixtures de `tests/fixtures`. No conviertas ningún holdout oficial en conjunto de desarrollo.
- No inventes resultados, tasas de acierto, referencias ni URLs. Si no pudiste acceder a una fuente o ejecutar una prueba, dilo.

## Formato de hallazgo (sección 9 del encargo)

Cada hallazgo en tu informe y en `_work/findings-EXX.json` (lista JSON) con estos campos:
`id` (QIE-AUD-NNN dentro de tu rango), `expert`, `title`, `category`, `severity` (P0|P1|P2|P3), `status` (confirmado|probable|hipótesis|refutado), `confidence` (alta|media|baja + justificación), `location` (archivo:líneas exactas), `snippet` (≤10 líneas), `expected`, `actual`, `root_cause`, `impact_technical`, `impact_financial`, `impact_operational`, `evidence_internal`, `evidence_external` (URLs o "n/a"), `reproduction` (comando o script), `fix`, `alternatives`, `fix_risk`, `effort` (S|M|L|XL), `dependencies`, `acceptance_criteria`, `regression_test`.
Severidades: P0 riesgo crítico de seguridad/exposición no autorizada/integridad/invalidez fundamental de resultados; P1 defecto grave que compromete recomendaciones, investigación, riesgo o ejecución; P2 calidad/precisión/mantenibilidad relevante; P3 mejora secundaria. No presentes hipótesis como confirmadas: "confirmado" exige reproducción o lectura inequívoca del código.

Rangos de ID: E01 → 100–199, E02 → 200–299, E03 → 300–399, E04 → 400–499, E05 → 500–599, E06 → 600–699, E07 → 700–799, E08 → 800–899, E09 → 900–999, E10 → 1000–1099.

## Otros fragmentos que debe producir cada experto

- `_work/coverage-EXX.json`: lista de `{file, lines_reviewed: "1-N" o rangos, functions_reviewed: [...], status: "completo"|"parcial"|"muestreo", findings: [ids], tests_run: [...], limitations}` para cada archivo de tu partición primaria (y los secundarios que hayas leído).
- `_work/sources-EXX.json`: lista de `{url, author_or_org, date, level: A|B|C|D, claim_supported, limitations, accessed: true|false}`.
- `_work/rules-EXX.json` (solo si tu ámbito contiene reglas, umbrales, filtros, parámetros o controles): lista de `{id: "R-EXX-NN", description, location, current_value, original_goal, rationale, evidence, interactions, side_effects, validation_status, recommendation: KEEP|IMPROVE|REPLACE|REMOVE|ADD|INVESTIGATE|BLOCK, experiment_needed}`.
- `_work/score-EXX.json`: `{dimension, score_0_10 o "N/E", criteria, coverage_pct, justification}` para la(s) dimensión(es) que te corresponden (ver tu encargo).
- `_work/summary-EXX.md`: resumen de ≤40 líneas (veredicto, 5 hallazgos principales, respuestas clave), para que el coordinador consolide sin releer todo.

## Informe principal

Tu informe va en el archivo numerado que te indique el coordinador, en **español**, Markdown, con: alcance y método, cobertura, reconstrucción (matemática u operativa) de lo que audites, hallazgos (formato completo), pruebas ejecutadas (comandos, resultados, duración), investigación externa (con niveles A–D), respuestas explícitas a las preguntas de tu perfil, recomendaciones KEEP/IMPROVE/…, incertidumbres residuales. Sé crítico e intenta refutar las hipótesis del sistema antes de aceptarlas. Prioriza la verdad sobre justificar el proyecto.
