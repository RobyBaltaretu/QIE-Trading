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
| `/api/bars?symbol=SPY` | Ledger de streams IEX con cadena y proyección verificadas | 15 s solo mientras se muestra Mercado o Gráfico; 30 s si la pestaña está oculta | Símbolo de la lista observada, 240 barras máximo, fuente por barra y gaps sin reparar |
| `/api/audit?before=N` | Ledger paper con cadena verificada | Al abrir Auditoría y bajo demanda para páginas anteriores | 40 eventos por página, sin payload privado |

La respuesta HTTP solo confirma la frescura de la consola. No representa frescura del mercado. `stream_ready` es un gate independiente. Capital interno no equivale al buying power del broker. La interfaz nunca deduce rentabilidad de `paper_sessions` ni muestra precios inventados.

## Estado de las vistas

Con datos reales: centro de control, riesgo, límites, órdenes, sesiones, datos, estrategias, certificación, rendimiento paper, salud, auditoría paginada, mercado y gráfico si existen barras persistidas. Las vistas de oportunidades, recomendación, ticket, posiciones y universo están preparadas en navegación con estado explícito de fuente pendiente. Requieren contratos paginados y con procedencia antes de mostrar información.

Próximos contratos de lectura: recomendaciones con evidencia y rechazo; posiciones y buying power desde GET de Alpaca Paper con caducidad. Ninguno debe permitir POST, ni derivar permisos de ejecución del estado visual.

## Reglas de diseño y rendimiento

- Números tabulares y columnas numéricas alineadas a la derecha.
- Colores reservados para interacción y estado; los estados incluyen texto o signo.
- La ruta está en el fragmento URL para permitir enlaces directos sin reglas de servidor adicionales.
- `Ctrl/Cmd+K` abre la navegación. Los datos se refrescan sin solapamiento de solicitudes y el render depende solo de las respuestas recibidas.
- El CSP permite únicamente activos y conexiones del mismo origen. El servidor rechaza rutas de activos fuera de `dist/assets`.
- Toda orden paper continúa exclusivamente por el orquestador y sus gates locales; el frontend no genera órdenes.
- `premium.css` define los tokens institucionales. Se calcularon ratios de contraste sobre `--surface`: texto 15.69:1, texto secundario 9.44:1, texto tenue 6.77:1, acento 10.09:1, aviso 11.27:1. El estado se comunica además por texto y signo. El foco tiene contorno de 2 px; se respetan movimiento reducido y colores forzados. Referencia: [WCAG 2.2, contraste mínimo](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum) y [uso del color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color).
- Las barras se dibujan en Canvas solo al recibir datos o cambiar el tamaño. Hay una tabla accesible con los valores recientes; Canvas no se usa como único medio de lectura. Esto no es todavía una certificación de 60 fps bajo una carga real de streaming.
