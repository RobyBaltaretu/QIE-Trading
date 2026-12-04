# IEX stream gap recovery, 2026-12-03

**Actualización 2026-12-04:** [la reparación parcial posterior](iex-gap-partial-recovery-2026-12-04.md) recuperó las 14 barras IEX disponibles en tres intervalos; quedan siete minutos individuales abiertos. El texto siguiente conserva el estado de la primera auditoría.

The local stream ledger had 86 open gaps. A GET-only retry against Alpaca's
single-symbol historical IEX minute endpoint recovered 79 gaps with exact
minute coverage. Each recovery wrote `HISTORICAL_REPAIR` bars and a
`GAP_REPAIRED` event. Ledger verification succeeded afterward with 3,606
events and head
`08e1b17e9be2da376a8cd34994c1eac07c602e3c8b36293ad609a7a6a791709e`.
No broker order endpoint was called.

Seven gaps remained open. Historical IEX returned HTTP 200 but omitted at
least one requested minute; four of those responses had `bars: null`. A
separate delayed SIP GET returned a bar for every missing minute:

| Symbol | UTC interval | IEX bars / requested minutes | SIP coverage |
| --- | --- | ---: | --- |
| QQQ | 17:47 | 0 / 1 | 1 / 1 |
| MSFT | 18:31 | 0 / 1 | 1 / 1 |
| QQQ | 19:16–19:20 | 4 / 5 | 5 / 5 |
| QQQ | 19:22 | 0 / 1 | 1 / 1 |
| MSFT | 19:34–19:42 | 8 / 9 | 9 / 9 |
| QQQ | 20:03 | 0 / 1 | 1 / 1 |
| QQQ | 20:16–20:18 | 2 / 3 | 3 / 3 |

This supports an IEX coverage limitation for these intervals; it does not
prove that a live SIP subscription is available. The seven gaps remain open:
QIE does not synthesize IEX bars from SIP, merge feed semantics, or claim a
healthy stream while historical IEX coverage is unresolved. A future feed
policy may distinguish confirmed no-IEX-trade minutes from transport loss,
with explicit provenance and quantitative validation before changing gates.

The stream now keeps the WebSocket connected when a historical repair is
temporarily incomplete and retries on subsequent bars. The separate
`stream-repair-gaps` operator command handles persisted gaps outside an active
stream session and verifies the event chain after recovery.
