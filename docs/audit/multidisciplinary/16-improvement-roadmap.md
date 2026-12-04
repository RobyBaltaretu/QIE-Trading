# 16 — Hoja de ruta de mejora

## Principio rector

El orden que propone el comité es **demostrar o descartar la ventaja antes de construir más operativa**. Hoy QIE tiene más infraestructura de control que evidencia de que haya algo que controlar. La vía más barata para saber si el proyecto es viable es un experimento offline sobre datos reales con un replay correcto (fases A2 y B), no el paper trading. El paper solo valida la ejecución: 60 sesiones dan un error estándar de ≈0,16R por operación (E03).

En la columna «Beneficio», **D** significa beneficio demostrable (corrige un defecto confirmado) y **H** beneficio hipotético (depende de un experimento).

## Fase A — Correcciones críticas (bloqueantes)

| # | Iniciativa | Clúster / hallazgos | Prioridad | Esfuerzo | Depende de | Beneficio | Riesgo de la solución | Criterio de finalización |
|---|---|---|---|---|---|---|---|---|
| A1 | Retirar la ruta heredada LLM→broker: eliminar `.claude-plugin/`, mover los `SKILL.md` operativos fuera del árbol instalable y archivar `trader-broker`, `trader-budget`, `trader-risk/check.py` | C06 (604, 705, 800, 801, 905) | 1 | S | — | D: desaparece la única vía a órdenes que puede llegar a real | Antes de borrar, portar `flat_by 15:55` y el riesgo mínimo (ver A4) | Ningún archivo instalable referencia `place_stock_order` ni `alpaca-mcp-server`; test que lo verifica |
| A2 | Unificar el horizonte: una sola especificación de salida (stop, target y cierre forzado a una hora fija) compartida por el replay y el OMS. La caducidad de la señal solo debe cancelar la entrada | C01 (100, 200, 308) | 1 | M | — | D: la certificación pasa a medir lo que se opera | Cambia la varianza por operación; hay que recalcular la muestra necesaria (C17) | Test de paridad: la misma señal y las mismas barras dan el mismo resultado en el replay y en la simulación del OMS |
| A3 | Cablear el Risk Gateway en `prepare` y sustituir el literal `PASS_RESEARCH` por el veredicto real con hash del snapshot | C02 (600, 706) | 1 | M | — | D | Puede bloquear más recomendaciones (deseado) | El caso T01 de E06 (kill switch activo y cotización de 20 minutos) da BLOCK; ningún literal de veredicto en código productivo |
| A4 | Cierre intradía: cancelar la entrada al expirar la recomendación y aplanar a las 15:50–15:55 ET con orden de cierre propia; preflight de cero posiciones a la apertura | C03 (201, 402, 602) | 1 | M | A2 | D | Orden de cierre a mercado en el cierre: hay que fijar un límite de slippage | Prueba en paper con 1 acción: no queda posición ni orden viva después de las 16:00 ET en 20 sesiones |
| A5 | Liquidaciones en el ledger: el OMS importa `filled_qty` y `filled_avg_price` del broker, calcula el PnL realizado con costes y llama a `record_settlement`. Pérdidas no realizadas en tiempo real | C04 (601, 405) | 1 | M | A4 | D: los límites 3/6/10/20 EUR pasan a funcionar | Doble contabilidad si hay fills parciales: la clave debe ser `execution_id` | Test de extremo a extremo: un stop simulado mueve la pérdida diaria y dispara el bloqueo |
| A6 | Límites como presupuesto restante: el riesgo de una operación nueva no puede superar `límite − pérdida acumulada − riesgo abierto`, incluyendo costes y un colchón de gap | C05 (603, 605) | 1 | S | A5 | D | Menos operaciones elegibles | Con 2,5 EUR perdidos en el día, una operación de 1 EUR queda bloqueada |
| A7 | Panel: cerrar el túnel o ponerle Cloudflare Access; validar `Host`; autenticar todos los `/api/*`; desacoplarlo de la infraestructura de KOGNIT | C07 (900, 1002) | 1 | S | Comprobación del propietario | D si hay exposición, H si no | Romper el acceso remoto legítimo | `curl` anónimo desde Internet recibe 403; un `Host` ajeno en loopback recibe 400/421 |
| A8 | Autorización real: un permiso firmado con HMAC usando una clave del secret store, de un solo uso y con nonce persistido fuera de `oms.sqlite3`; quitar `owner_authorized=True` | C08 (901, 704) | 1 | M | — | D | Pérdida de la clave = sin envíos (fail-closed, aceptable) | Un permiso fabricado desde el hash público se rechaza; reutilizarlo tras borrar el OMS se rechaza |
| A9 | Kill switch independiente del lock (archivo centinela o fila con su propia transacción), que el panel no bloquee y que use un reloj monotónico | C09 (702, 903, 703) | 1 | S | — | D | — | Con el panel abierto, `kill-switch` termina en menos de 1 s; adelantar el reloj no lo desactiva |
| A10 | La certificación recalcula los resultados desde el dataset y el código, y no acepta `net_r` externos; `negative_results_recorded` deja de estar fijado | C14 (709, 303) | 1 | M | A2 | D | — | Un JSON de resultados manipulado no cambia el veredicto |

## Fase B — Validez cuantitativa

| # | Iniciativa | Clúster | Prioridad | Esfuerzo | Depende de | Beneficio | Riesgo | Criterio de finalización |
|---|---|---|---|---|---|---|---|---|
| B1 | Simulador honesto: fill limit solo si `low ≤ límite`, al precio límite, con la regla de cola más conservadora; las señales no ejecutadas se registran; costes por operación (tick de 0,01, spread medido, tasas con redondeo) | C15 (306, 103, 101, 209) | 1 | M | A2 | D: elimina +0,07–0,11R de ventaja ficticia | Resultados peores (esperado) | El control negativo con fills limit da una expectativa media ≤ 0 |
| B2 | Rediseño de la certificación: un único test sobre todas las operaciones fuera de muestra con bootstrap por bloques; el alpha corregido por número de variantes (Holm, *deflated Sharpe* o PBO); los folds solo como diagnóstico de estabilidad; holdout único por **periodo**; stress de costes como test separado con +50 % de coste | C14 (305, 300, 302, 303, 102) | 1 | M | B1 | D: potencia para detectar ventajas reales | Riesgo de *snooping* si no se registran todas las variantes | Control negativo ≤5 % de aceptación (con muchas variantes); control positivo con +0,15R y 640 sesiones ≥80 % |
| B3 | Experimento de viabilidad offline sobre datos reales: 2–3 años de barras de 1 minuto (SIP histórico de Alpaca con `end` de al menos 15 minutos, o IEX), con un universo point-in-time que incluya delistados, ORB v2 sobre *stocks in play* y salida al cierre. Protocolo **preregistrado**: hipótesis, variantes, métricas y criterio de abandono escritos antes de ver resultados | C17, C13, C16 | 1 | L | A2, A10, B1, B2 | H: responde a la pregunta del proyecto | Que el resultado sea negativo (es información) | Informe con el veredicto del protocolo, sea positivo o negativo, y todas las variantes registradas |
| B4 | Universo operable: un filtro de precio máximo derivado del tope por símbolo y el tipo FX del día, otro de spread relativo máximo y otro de volumen; conectado al pipeline | C13 (106, 202, 1000, 710) | 2 | S | — | D | El universo barato empeora el coste en R (ver 14 §4) | El pipeline nunca propone un símbolo que el sizing no pueda ejecutar |
| B5 | Fuente de catalizadores: 8-K de EDGAR (ítem 2.02 y `acceptanceDateTime`) y halts/LULD con sellos temporales point-in-time; el JSON manual queda solo como *override* auditado | C12 (203, 501, 806) | 2 | M | — | H: hay que demostrarlo con una ablation | Fair access de EDGAR (10 req/s, User-Agent) | Ablation preregistrada con y sin filtro de catalizador |
| B6 | Régimen relativo (volatilidad normalizada por su propia historia o percentiles) y nombres de features únicos con una sola definición | C16 (104, 105, 211, 807) | 3 | S | — | D | Cambia los resultados históricos | Sobre un paseo aleatorio, la etiqueta de tendencia aparece ≤5 % |
| B7 | VWAP Pullback: BLOCK hasta tener SIP. Mean Reversion: REMOVE. Estrategias heredadas: REMOVE | E01 | 2 | S | — | D: menos superficie | — | Solo ORB v2 en el registro de estrategias activas |

## Fase C — Robustez operativa (solo si B3 sale positivo)

| # | Iniciativa | Clúster | Esfuerzo | Criterio de finalización |
|---|---|---|---|---|
| C1 | Generador de señales en vivo que use **el mismo código** que el replay (features, régimen y señal), alimentado por el stream | C12 (204, 700) | L | Paridad replay/vivo en una sesión grabada |
| C2 | Stream tolerante a minutos sin barra en IEX; consumo de `updatedBars`; tratamiento de todos los eventos oficiales de `trade_updates` sin lanzar excepciones | C11 (500), C10 (401) | M | Una sesión completa de IEX con minutos vacíos sin pasar a DEGRADED; 18 escenarios de E04 en verde |
| C3 | Ciclo de orden: un DELETE con 204 pasa a `PENDING_CANCEL` hasta confirmarse; un POST ambiguo pasa a UNKNOWN y se reconcilia; validar los eventos antes de persistirlos; reconciliación bracket automática al arrancar y en cada evento | C10 (400, 902, 904, 410) | M | Fault injection de E04 y E09: 0 fallos |
| C4 | Transacción única o *outbox* entre las bases SQLite de reservas, OMS y ledger; cadena de readiness con `BEGIN IMMEDIATE` | C18 (701), 708 | M | 5/5 escritores concurrentes sin romper la cadena |
| C5 | Cablear el envío paper (QIE-AUD-404) **solo al terminar A1–A10 y C1–C4**, con fuentes reales para `unresolved_submission_count`, las posiciones y `stream_connected` | 404 | S | Dry-run y envío con 1 acción y propietario presente; 20 sesiones sin incidencias de reconciliación |

## Fase D — Inteligencia financiera (solo con evidencia)

| # | Iniciativa | Condición de entrada | Criterio de finalización |
|---|---|---|---|
| D1 | Clasificador determinista de catalizadores (ítems 8-K y halts) | B5 hecho | Precisión y recall sobre ≥300 eventos etiquetados |
| D2 | Modelo local (FinBERT u otro; ojo, licencia CC BY-NC-SA) **solo si** supera a la regla 8-K y al diccionario Loughran-McDonald en el mismo set etiquetado | D1 | Mejora significativa preregistrada; si no, no se incorpora |
| D3 | Explicación de cada recomendación o bloqueo, generada de forma determinista desde los códigos de razón | — | Cada BLOCK del panel muestra su motivo |
| — | **No construir:** agentes LLM, analista de noticias generativo, nada con LLM en riesgo, sizing, autorización o ejecución | — | — |

## Fase E — Simplificación

| # | Iniciativa | Esfuerzo | Criterio de finalización |
|---|---|---|---|
| E1 | Eliminar el código heredado sin uso (el 44 % del Python productivo) tras portar `flat_by` y el riesgo mínimo; encapsular fuera del árbol scanner, news, analyst y pelosi si se conservan; sustituir el README | M | `tests/test_repo.py` reescrito y en verde; sin módulos huérfanos |
| E2 | Una sola política de riesgo inyectada (no literales en 6 o más módulos); un `_utc` común; contratos tipados entre etapas en lugar del diccionario de módulos | M | Un cambio de límite toca un solo archivo |
| E3 | Replay: validar el dataset una vez, no dentro del bucle (el 60–70 % del tiempo) | S | Batch de 300 sesiones en menos de 15 min |
| E4 | CI mínima (pytest y build del frontend con `dist/` reproducible) | S | La suite en verde es obligatoria para fusionar cambios |

## Fase F — Producto

| # | Iniciativa | Esfuerzo | Criterio de finalización |
|---|---|---|---|
| F1 | El panel distingue investigación, señal, recomendación, certificada, autorizada, ejecutada, abierta, simulada, realizada y bloqueada, con su razón | M | Revisión con el propietario sobre 10 casos |
| F2 | Quitar los valores por defecto engañosos (capital 20000, "60 restantes", `owner_authorized`) | S | Sin datos, el panel muestra "sin datos" |
| F3 | Nocional ficticio en paper (p. ej., 10.000 USD de referencia) para medir la ejecución sin la restricción de 1 acción, **separado del capital autorizado** | S | Aprobación del propietario como cambio de política |

## Las 10 acciones de mayor valor

1. A1: retirar la ruta LLM→broker.
2. A2: horizonte único entre replay y paper.
3. B1: simulador honesto (fills limit y costes).
4. B2: certificación con potencia y control de *snooping*.
5. A10: certificar solo resultados recalculados.
6. B3: experimento preregistrado sobre 2–3 años de datos reales.
7. A7: comprobar y cerrar la exposición del panel.
8. A3, A5 y A6: gateway, liquidaciones y presupuesto de pérdidas reales.
9. A4: cierre intradía obligatorio.
10. E1: eliminar el código heredado (menos superficie, menos rutas paralelas).

## Criterios para abandonar o reformular

- **Abandonar el enfoque intradía con estas restricciones** si B3, con protocolo preregistrado, no encuentra ninguna variante con expectativa neta > 0 y un IC inferior > 0 tras la corrección por múltiples hipótesis y costes realistas de 1 acción.
- **Reformular** si la ventaja existe en bruto pero los costes de 1 acción la eliminan: valorar horizontes más largos (días), ETF líquidos con nocional fraccional (si se cambia la política) o un universo distinto. Es una decisión del propietario.
- **Reformular** si la potencia hace inalcanzable la certificación en menos de 2 años: aceptar ventajas mayores como hipótesis mínima, o más operaciones por sesión con un universo de 25 símbolos y varias posiciones (requiere cambiar la política).
- **No** seguir construyendo paper, frontend ni IA hasta que B3 dé un veredicto.
