# Resumen E04 — Microestructura y ejecución

**Veredicto:** el diseño defensivo es correcto en lo esencial: allowlist paper, `client_order_id` determinista, ningún reenvío tras un timeout, OMS append-only con hash y dedupe de `execution_id`. Pero está incompleto y nunca se ha ejecutado de extremo a extremo, porque la ruta de envío no está cableada. **Nota de Ejecución y microestructura: 3,0/10** (cobertura ~95 %). No hay P0; seis P1 deben bloquear la habilitación del envío paper.

## Hallazgos principales

1. **QIE-AUD-400 (P1, confirmado):** un DELETE 204 se registra como CANCELED terminal. Si hay un fill concurrente, el broker queda con posición abierta mientras el OMS la da por cancelada, y recovery la ignora (F12).
2. **QIE-AUD-401 (P1, confirmado):** cualquier `trade_update` no previsto tumba la conexión del WebSocket: 8 eventos oficiales, órdenes ajenas, duplicados, eventos fuera de orden o patas sin sincronizar. Se pierden los eventos de la ventana de reconexión y, tras 5 fallos, el stream se detiene (F07-F11).
3. **QIE-AUD-402 (P1, confirmado):** no hay cancelación al expirar la recomendación ni flatten de fin de día. La orden limit DAY vive hasta el cierre y las patas DAY expiran, dejando la posición overnight sin stop (F15).
4. **QIE-AUD-405 (P1, confirmado):** las cantidades y el P&L no tienen fuente de verdad. Hay estados FILLED con cantidad 0 o PARTIALLY_FILLED frente a `filled` en el broker, y ningún cierre se liquida en el risk ledger (F06, F06b, F14).
5. **QIE-AUD-404 (P1, confirmado):** el envío no está cableado y `unresolved_submission_count`, las posiciones locales y `stream_connected` son literales en el dry-run.

Además: **QIE-AUD-410** (P1, probable): la protección del bracket depende de `recover` manual y de `group_*` opcionales. **P2:** 403, 406, 407, 408, 409, 411, 412, 413, 414, 415. **P3:** 416, 417.

## Respuestas clave

- **¿Duplica órdenes?** Es poco probable en QIE. Sí es posible en el legacy `trader-broker`, que no usa `client_order_id`.
- **¿Pierde estado?** Sí (400, 401, 405).
- **¿Excede el riesgo reservado?** A nivel de reservas sí (406, F16); hoy lo mitiga el preflight, que exige 0 posiciones y 0 órdenes. El overnight y los gaps pueden superar 1R.
- **¿Deja posiciones sin protección?** Sí (402, 410, 411).
- **¿Cree cerrada una posición abierta?** Sí (400).
- **¿IEX + Paper dan una falsa sensación de realismo?** Parcialmente. Para 1 acción el precio NBBO de Paper es razonable, pero la señal se calcula sobre IEX (~3-5 % del volumen), no hay cola, latencia ni selección adversa, y hay latencia humana de minutos. Paper sirve como prueba de integración, no como evidencia de rentabilidad.

## Fault injection

18 escenarios en `scripts/E04_fault_injection.py`, 2,0 s, sin red. Comportamientos correctos: F01 (timeout tras POST ⇒ SUBMISSION_UNKNOWN) y la protección contra regresiones de estado. Fallos: F02, F03, F05 (5xx, URLError y 2xx corrupto quedan en SUBMITTING), F04 (429/408 ⇒ REJECTED), F06-F18 según el informe §4.

## Archivos

`06-market-microstructure.md`, `_work/{findings,coverage,sources,rules,score}-E04.json`, `scripts/E04_fault_injection.py`.
