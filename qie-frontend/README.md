# QIE Terminal

Frontend local de solo lectura para el operador de QIE. React + TypeScript + Vite generan activos estáticos que `qie-paper/dashboard.py` sirve en el puerto local 8765. No hay rutas de escritura ni credenciales en el navegador.

## Construcción

```powershell
cd qie-frontend
npm ci
npm run build
```

El directorio `dist/` se versiona para que el panel funcione sin Node.js en el equipo de operación. Tras construir, reiniciar `qie-paper/stop-local.ps1` y `qie-paper/start-local.ps1`. El túnel existente sigue apuntando a `127.0.0.1:8765`.

## Contratos de lectura

| Ruta | Procedencia | Cadencia | Límite |
| --- | --- | --- | --- |
| `/api/status` | Ledger de riesgo, OMS, observabilidad, rendimiento y gates calculados por el runtime | 5 s con solicitudes secuenciales; 15 s si la pestaña está oculta | Resumen operativo, sin credenciales |
| `/api/evidence` | Registro de readiness con cadena y artefactos verificados | Al abrir una vista de investigación | Tipo, estado, validez, fechas y hash; sin ruta local ni contenido |

La respuesta HTTP solo confirma la frescura de la consola. No representa frescura del mercado. `stream_ready` es un gate independiente. Capital interno no equivale al buying power del broker. La interfaz nunca deduce rentabilidad de `paper_sessions` ni muestra precios inventados.

## Estado de las vistas

Con datos reales: centro de control, riesgo, límites, órdenes, sesiones, datos, estrategias, certificación, rendimiento paper, salud y auditoría resumida. Las vistas de mercado, gráfico, oportunidades, recomendación, ticket, posiciones y universo están preparadas en navegación con estado explícito de fuente pendiente. Requieren contratos paginados y con procedencia antes de mostrar información.

Próximos contratos de lectura: barras OHLCV con timestamp, venue y gap status; recomendaciones con evidencia y rechazo; posiciones y buying power desde GET de Alpaca Paper con caducidad; timeline de auditoría paginado. Ninguno debe permitir POST, ni derivar permisos de ejecución del estado visual.

## Reglas de diseño y rendimiento

- Números tabulares y columnas numéricas alineadas a la derecha.
- Colores reservados para interacción y estado; los estados incluyen texto o signo.
- La ruta está en el fragmento URL para permitir enlaces directos sin reglas de servidor adicionales.
- `Ctrl/Cmd+K` abre la navegación. Los datos se refrescan sin solapamiento de solicitudes y el render depende solo de las respuestas recibidas.
- El CSP permite únicamente activos y conexiones del mismo origen. El servidor rechaza rutas de activos fuera de `dist/assets`.
- Toda orden paper continúa exclusivamente por el orquestador y sus gates locales; el frontend no genera órdenes.
