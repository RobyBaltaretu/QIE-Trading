# Quotes IEX y diagnóstico de gaps — 2026-12-04

## Alcance y observación real

La captura de quotes usa exclusivamente `GET /v2/stocks/quotes/latest?symbols=SPY,AAPL,MSFT,NVDA,QQQ&feed=iex`, con credenciales paper en cabeceras, respuesta limitada y SHA-256 de los bytes recibidos. [Contrato oficial de Alpaca](https://docs.alpaca.markets/us/reference/stocklatestquotes-1). La observación de las 10:17:34 UTC devolvió HTTP 200 y SHA-256 `0c7e83b91397cb8ac08206f00b2d6712994fe812c8a91f62e4790dc9051f63b2`. No hubo POST.

| Símbolo | Estado | Motivo / timestamp |
| --- | --- | --- |
| SPY | OBSERVED, antiguo | Quote 2026-12-03 21:00:00 UTC; spread 698,4204 bps, no coste operativo vigente. |
| AAPL | INVALID_QUOTE | Ask y tamaño ask cero a 2026-12-03 21:00:02 UTC. |
| MSFT | INVALID_QUOTE | Ask y tamaño ask cero a 2026-12-03 21:00:03 UTC. |
| NVDA | OBSERVED, antiguo | Quote 2026-12-03 21:00:00 UTC; spread 984,0908 bps, no coste operativo vigente. |
| QQQ | OBSERVED, antiguo | Quote 2026-12-03 21:54:23 UTC; spread 1,1903 bps. |

Los datos anteriores son una fotografía fuera de sesión. El bid/ask de IEX no es NBBO, el cierre puede producir quotes unilaterales o spreads extremos y un HTTP 200 no acredita aptitud financiera. La caché normaliza y registra feed, timestamps, estado por símbolo, hash de respuesta y hash de integridad; nunca guarda credenciales ni convierte quotes inválidas en spread. Cada captura se añade además a un ledger SQLite/WAL con cadena SHA-256 verificable para estudiar distribuciones por sesión. La ruta de lectura del panel exige el código de operador local; el uso remoto y licencia permanecen pendientes en QIE-036/ADR-019.

## Barras ausentes

Una recuperación GET exclusiva de IEX intentó los siete intervalos abiertos. Resultado: cero reparados, siete pendientes, cuatro respuestas sin barras (`NO_IEX_BAR_RETURNED`) y tres intervalos con cobertura parcial (`INCOMPLETE_IEX_BARS`). Ledger verificado: 3.606 eventos, cabeza `08e1b17e9be2da376a8cd34994c1eac07c602e3c8b36293ad609a7a6a791709e`. La clasificación describe **la respuesta observada**; no demuestra que no hubiera negociación ni distingue aún pérdida de transporte de ausencia legítima. QIE-034 y ADR-020 siguen abiertos. No se rellenó IEX con SIP ni se relajó ningún gate.

## Criterios pendientes

Para QIE-035: capturar quotes durante varias sesiones regulares con distribución de spreads por símbolo/hora, verificar latencia y entitlements, estimar costes con supuestos conservadores y contrastar ejecución paper con fills reales solo después de certificar estrategia y autorización. Para QIE-034: definir un modelo de minutos sin barra que separe feed, transporte y negociación con evidencia independiente; toda carencia no explicada conserva el gate bloqueado.

`qie-paper/operator_cli.py quote-quality` comprueba la cadena SQLite y usa únicamente el calendario hash-verificado. Excluye capturas fuera de sesión, quotes con más de 30 segundos, unilaterales y timestamps duplicados; informa p50/p95/máximo de spread por símbolo, conteo de sesiones y de muestras. Las 12 capturas acumuladas antes de las 10:51 UTC estaban fuera de sesión: **cero muestras elegibles**. El umbral de 100 quotes distintas y cinco sesiones por símbolo es solo para pasar a revisión de costes, nunca para autorizar paper automáticamente. La próxima apertura verificada era 2026-12-04 14:30 UTC.
