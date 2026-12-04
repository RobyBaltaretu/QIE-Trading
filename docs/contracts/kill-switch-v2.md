# Kill switch local y exclusión de procesos

Estado: `RESEARCH_ONLY`; ningún permiso de envío paper ni live.

- `operator_cli kill-switch` escribe mediante una transacción SQLite independiente del `ProcessLock` que mantiene el panel. El comando debe funcionar mientras el panel está abierto.
- La activación añade el evento al ledger y una fila permanente `paper_kill_latch` en la **misma transacción**. La fila tiene una marca de reloj monotónico para diagnosticar el orden de activación, y triggers que rechazan UPDATE/DELETE ordinarios. `state()` consulta la fila sin filtrar por el reloj de pared aportado: un retroceso del reloj o la eliminación del evento final no reabre la ejecución.
- `ProcessLock` usa bloqueo del sistema operativo sobre un descriptor abierto (`msvcrt.locking` en Windows, `flock` en POSIX). Conserva el fichero al liberar para no crear dos inodes bloqueables. La liberación comprueba el PID propietario.
- Una fila de kill anterior en un ledger válido se materializa en el latch al abrirlo. Un ledger no verificable sigue fallando cerrado.

Límites: una raíz de runtime distinta puede omitir el ledger/latch (E06 T06). El hash chain sin clave no detecta una reescritura coherente de PnL (E09 FI-08). El `now` inyectado en `submit_once` aún necesita protección contra reloj falso y permiso HMAC A8. Ninguno de estos puntos se declara resuelto en este cambio.
