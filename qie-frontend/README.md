# QIE Terminal

Consola local de solo lectura para investigar oportunidades y supervisar QIE en modo `RESEARCH_ONLY / PAPER_AUTHORIZED_BLOCKED`. React, TypeScript y Vite generan los archivos estáticos que sirve `qie-paper/dashboard.py` en `127.0.0.1:8765`. La interfaz no envía órdenes ni contiene claves de Alpaca.

## Construcción

```powershell
cd qie-frontend
npm ci
npm run build
```

`dist/` se versiona para operar sin Node.js. Después de construir, reiniciar `qie-paper/stop-local.ps1` y `qie-paper/start-local.ps1`. El túnel existente apunta al mismo puerto local.

## Fuentes de lectura

| Ruta                              | Procedencia y frecuencia                                                                                                         | Límite visible                                                                                                                                                           |
| --------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `/api/status`                     | Ledger de riesgo, OMS y gates; consulta cada 5 s                                                                                 | Capital interno, límites, bloqueos y estados. No equivale al saldo de Alpaca.                                                                                            |
| `/api/paper`                      | Informe redactado de Alpaca Paper; navegador cada 20 s, capturado en segundo plano cada 60 s con mercado abierto o 300 s cerrado | Estado de cuenta, reloj regular, activos habilitados, recuento de posiciones y órdenes, conciliación y antigüedad. No expone poder de compra ni posiciones individuales. |
| `/api/evidence`                   | Registro de readiness, cada 60 s                                                                                                 | Tipo, estado, validez, fechas y hash; sin ruta local ni contenido privado.                                                                                               |
| `/api/chart-summary`              | Resumen del cache histórico Alpaca IEX; consulta al abrir Inicio o Universo y cada 60 s                                          | Última barra y recuento por activo. No es una cotización en vivo.                                                                                                        |
| `/api/chart?symbol=…&timeframe=…` | Cache histórico de Alpaca IEX con todas las páginas consultadas mediante GET en segundo plano cada 15 min                        | Cinco símbolos; `5Min` cubre 45 días y `1Day` cubre 400 días. Consulta con corte de 20 min y metadatos de origen/hash. No certifica continuidad ni estrategia.           |
| `/api/bars?symbol=…`              | Ledger local de barras de stream IEX con cadena verificada                                                                       | Hasta 240 barras por lectura; se conserva como diagnóstico del stream.                                                                                                   |
| `/api/audit?before=…`             | Ledger paper con cadena verificada                                                                                               | 40 eventos por página y sin payload privado.                                                                                                                             |

El navegador nunca consulta Alpaca directamente. `qie-paper/paper_observation.py` usa únicamente GET de Paper y persiste una proyección redactada bajo el perfil local de QIE; DPAPI conserva las credenciales fuera del navegador. `qie-paper/chart_history.py` descarga todas las páginas de los cinco activos, valida OHLC y orden temporal y guarda un cache local con hash. El historial visual es independiente del dataset cuantitativo y del gate `stream_ready`. Si una lectura del broker caduca, sus números dejan de aparecer en el resumen operativo.

## Experiencia

La visión general muestra cuenta paper, posiciones, órdenes abiertas, estado del stream, capital de referencia, gates, sesión, último cierre histórico del universo, riesgo y camino a paper. Mercado y Gráfico permiten cambiar entre SPY, AAPL, MSFT, NVDA y QQQ, navegar y ampliar el histórico, elegir rangos de 1 día a 1 año, alternar velas/línea y volumen, ajustar el área y abrir pantalla completa. Las velas intradía muestran por defecto la sesión regular (09:30–16:00, Nueva York); un control permite incluir la sesión extendida sin confundir los precios. Hay una tabla accesible con OHLC y volumen. Las 18 vistas de lectura se agrupan en espacio de trabajo, cartera y ejecución, investigación y sistema. `Ctrl/Cmd+K` abre la búsqueda de vistas. La ruta vive en el fragmento URL.

El lenguaje visual toma del [concepto de trading oscuro de Firman JP](https://dribbble.com/shots/15029847-Dark-Mode-Trading-Apps-UI-Design-Concept) el contraste carbón/turquesa, el balance protagonista, el anillo de estado y las listas compactas. Mantiene semántica institucional: números tabulares, alineación numérica a la derecha, texto que acompaña al color, foco visible, movimiento reducido y estados sin datos. `src/concept.css` contiene los tokens y componentes. El gráfico usa [Lightweight Charts de TradingView](https://tradingview.github.io/lightweight-charts/) y muestra la atribución requerida. La interfaz no está certificada aún a 60 fps con streaming real.

Oportunidades, recomendación y ticket permanecen sin acción mientras falten dataset, certificación cuantitativa, stream y preflight. Una barra histórica o un activo negociable no demuestra ventaja estadística. El poder de compra, posiciones detalladas y PnL del broker requerirían un contrato de lectura autenticado antes de exponerse por el túnel.
