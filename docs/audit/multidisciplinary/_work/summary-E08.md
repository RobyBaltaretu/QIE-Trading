# Resumen E08 — Inteligencia financiera, NLP y sistemas híbridos

**Veredicto:** QIE no tiene ninguna IA ni modelo aprendido. Features, régimen, estrategias, sizing, gateway y OMS son reglas deterministas con hashes, y en el camino crítico eso es correcto. La única "IA" son los 11 `trader-*/SKILL.md` heredados: prompts para un LLM externo, todavía publicados como plugin, que incluyen una ruta de órdenes (MCP Alpaca `place_stock_order`) fuera del Risk Gateway de QIE. La "asynchronous qualitative analysis" del ADR-0001 no existe: el catalizador es un tri-estado manual, sin código que lo produzca, y `VERIFIED` tiene el mismo efecto que `NONE`.

**Nota de la dimensión "Inteligencia financiera e IA": 3/10** (cobertura del 100 %).

## Hallazgos principales
1. **QIE-AUD-800 (P1, confirmado):** `.claude-plugin` con `"skills": "./"` publica la ruta LLM→`place_stock_order`. Esa ruta elude gateway, reservas, OMS y autorización one-use, y usa límites heredados de 50 USD por operación y 150 USD por día. Contradice ADR-0001:75,123.
2. **QIE-AUD-801 (P1, confirmado con probe):** titulares, 8-K/EX-99 y PDFs de PTR llegan sin delimitar a un LLM que tiene herramientas de órdenes. La "yes" de `ticket.py approve` es un texto que pasa el propio agente. El único control duro es la tarjeta "Allow once" del cliente, que depende de la configuración.
3. **QIE-AUD-806 (P1, confirmado):** catalizador sin productor ni tipo. VERIFIED≡NONE, UNKNOWN obliga a NO_TRADE (lo que incentiva declarar NONE) y `source_hash` no se verifica. La literatura (Zarattini et al. 2024; Chan 2003, citado como hipótesis) sugiere que los catalizadores cambian el comportamiento de ORB y de la reversión a la media.
4. **QIE-AUD-803/804 (P2):** la atribución de activos se hace por pertenencia al feed (10 de 18 titulares del feed TSLA del fixture no tratan de Tesla) y las etiquetas son regex sin negación, con falsos positivos reales.
5. **QIE-AUD-805 (P2, probe):** `news.py` marca como vistos ítems que quedaron fuera de la ventana y no los muestra nunca.

Otros: 802 (sin saneamiento ni lista blanca de enlaces), 807 (features de apertura con nombres y umbrales de 20 barras sobre 4 barras), 808 (`facts.py` no es point-in-time ni mide sorpresa), 810 (no hay evaluación de componentes cualitativos), P3 809 (pelosi fuera de alcance; la regla de retraso ignora los 30 días), P3 811 (las salidas del LLM no son reproducibles).

## Respuestas clave
- **¿Inyección hasta el broker?** Desde estos textos no se puede saltar el gateway de QIE (qie-paper no usa ningún LLM). Pero la ruta heredada no tiene gateway, y la inyección está reproducida: 7 de 7 probes, con `scripts/E08_injection_probe.py`.
- **¿Agentes?** No: ni analista de mercado ni de noticias con LLM. Sí: un clasificador determinista de catalizadores (ítems 8-K con `acceptanceDateTime`, más halts), detección estadística simple de anomalías (mediana/MAD) y explicaciones por plantilla. El aprendizaje a partir de resultados queda para después de ≥300 operaciones.
- **¿FinBERT?** Funciona en local a 0 EUR, pero sus pesos tienen licencia CC BY-NC-SA. Solo entraría si supera a la regla 8-K y a Loughran-McDonald en un set etiquetado (≥300 eventos) y una ablation predeclarada fuera de muestra demuestra valor neto.
- **Siempre deterministas:** riesgo, sizing, reservas, FX, modo, autorización, `OrderIntent`, OMS, reconciliación y kill switches.
- **¿trader-pelosi?** REMOVE: las PTR llegan hasta 45 días tarde y Belmont et al. (2022) y Chen y Sacerdote (2026) no encuentran rendimiento superior.

## Pruebas
- Tests del ámbito: 46 passed (0,24 s).
- Probe: 7 de 7 debilidades presentes. Resultados en `/tmp/qie-audit-E08/E08_injection_probe_results.json`.

## Archivos
`10-ai-financial-intelligence.md`, `_work/{findings,coverage,sources,rules,score}-E08.json`, `_work/summary-E08.md`, `scripts/E08_injection_probe.py`.
