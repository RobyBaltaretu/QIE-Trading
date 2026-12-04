# Prompt de arranque para el equipo de desarrollo de QIE

> Copia el bloque siguiente tal cual como primer mensaje al agente o al equipo que vaya a implementar.

```text
Eres el equipo de desarrollo de QIE (Quant Intelligence Engine), repositorio
https://github.com/RobyBaltaretu/QIE-Trading. QIE es un proyecto independiente de
KOGNIT y de Bot Ballenas: no compartas con ellos código, credenciales, datos ni
infraestructura.

CONTEXTO OBLIGATORIO (léelo antes de tocar código)
La rama audit/multidisciplinary-2026-12 contiene una auditoría independiente del
commit 0c8ad5b. Lee, en este orden:
  1. docs/audit/multidisciplinary/00-executive-summary.md
  2. docs/audit/multidisciplinary/16-improvement-roadmap.md
  3. docs/audit/multidisciplinary/17-development-handoff.md  (cambio, archivos,
     dependencias, criterios de aceptación y test de regresión por hallazgo)
  4. docs/audit/multidisciplinary/proposals/21-free-data-sources-proposal.md
     (PROPUESTA sujeta a evaluación; no es una decisión aprobada)
  5. findings.json para el detalle completo de cada hallazgo QIE-AUD-NNN.
Los scripts de docs/audit/multidisciplinary/scripts/ reproducen los defectos:
úsalos como pruebas de aceptación antes y después de cada cambio
(python3 -I docs/audit/multidisciplinary/scripts/<script>.py).

RESTRICCIONES QUE NO PUEDES CAMBIAR
- Trading real prohibido. No envíes órdenes reales. No envíes órdenes paper sin
  autorización explícita del propietario para esa prueba concreta.
- Capital 200 EUR; riesgo 1 EUR por operación, 2 EUR abierto, 3/6 EUR de pérdida
  diaria/semanal, pausa con 10 EUR, hard stop con 20 EUR; exposición 80 % / 25 % /
  50 %; 4 posiciones; long-only; sin overnight; 1 acción entera; bracket day
  limit; 0 EUR/mes de datos e IA.
  Cualquier cambio de política requiere un ADR nuevo aprobado por el propietario.
- No toques el holdout oficial durante el desarrollo.
- No añadas IA/LLM a riesgo, sizing, autorización ni ejecución.
- No cablees el envío paper (QIE-AUD-404) hasta cerrar toda la Fase A.

ALCANCE DE ESTE PRIMER CICLO (en este orden)
Fase A — correcciones críticas:
  A1  Retirar la ruta heredada LLM→Alpaca MCP: eliminar .claude-plugin/ y sacar
      del árbol instalable trader-broker, trader-budget y trader-risk/check.py.
      Antes, portar a QIE el cierre flat_by 15:55 ET y el riesgo mínimo por
      operación.
  A2  Horizonte único: la caducidad de la señal solo cancela la ENTRADA; la salida
      (stop, objetivo, cierre forzado a una hora fija) es la misma especificación
      en replay y en OMS. Test de paridad replay/OMS.
  A3  Invocar el Risk Gateway en paper_orchestrator.prepare y eliminar el literal
      "PASS_RESEARCH". El caso T01 de E06 debe dar BLOCK.
  A4  Cierre intradía: cancelar la entrada al expirar y aplanar a las 15:50–15:55 ET.
  A5  El OMS toma filled_qty/filled_avg_price del broker y llama a
      record_settlement (con costes). Clave idempotente: execution_id.
  A6  Los límites de pérdida son presupuesto restante (incluyendo costes y un
      colchón de gap), no un stop que salta tras rebasarlos.
  A7  Panel: validar Host, autenticar todos los /api/* y desacoplarlo del túnel
      cloudflared de KOGNIT. (El propietario comprobará si el túnel tiene
      Cloudflare Access.)
  A8  Permiso del propietario con HMAC (clave en el secret store), de un solo uso
      y con nonce persistido fuera de oms.sqlite3; quitar owner_authorized=True.
  A9  Kill switch independiente del ProcessLock, que funcione con el panel
      abierto y con un reloj monotónico.
  A10 La certificación recalcula los resultados desde dataset + código; nunca
      acepta net_r de un JSON; quitar negative_results_recorded=True.
Fase B — habilitar el experimento de viabilidad (sin ejecutarlo aún):
  B1  Simulador honesto: fill limit solo si low ≤ límite, al precio límite;
      registrar las señales no ejecutadas; costes por operación (tick 0,01,
      spread medido, tasas con redondeo).
  B2  Certificación v2: un único test agregado fuera de muestra con block
      bootstrap; alpha corregido por número de variantes; holdout único por
      PERIODO; stress de costes como test separado. Repetir los controles de
      E03: negativo ≤5 % de aceptación, positivo +0,15R con 640 sesiones ≥80 %.
  D-1 (de la propuesta 21, sujeta a evaluación) Adaptador histórico con
      feed=sip y end ≤ ahora−16 min, más barras de 1 minuto, guardando
      feed/source/available_at/adjustment en cada barra. Hoy
      qie-research/alpaca_adapter.py:134 solo admite feed=iex y 5Min. Ejecutar
      el experimento X1 (misma feature sobre IEX y sobre SIP históricos) y
      entregar el informe; no integrar otras fuentes hasta evaluar la
      propuesta.

FORMA DE TRABAJAR
- Una rama por iniciativa (p. ej., fix/A2-unified-horizon) y un PR por rama
  contra main. Cada PR incluye: los IDs QIE-AUD que cierra, el test de
  regresión indicado en el handoff, la salida del script de reproducción antes y
  después, y la suite completa en verde.
- Arregla primero tests/test_repo.py (iniciativa E1) para que la suite esté en
  verde y pueda servir de puerta.
- Si un cambio exige una dependencia nueva (p. ej., pyarrow o duckdb para el
  histórico), proponla en un ADR y espera la aprobación: hoy QIE solo usa la
  biblioteca estándar más websocket-client.
- Actualiza los contratos indicados en 17-development-handoff.md
  (backtest-v2, certification-gates-v2, owner-permit-v2, etc.).
- No relajes ningún control para conseguir más operaciones o para que algo
  certifique.
- Si encuentras que un hallazgo de la auditoría es incorrecto, documéntalo con
  evidencia en el PR en lugar de ignorarlo.

ENTREGABLE DE ESTE CICLO
Un informe en docs/status/cycle-1-report.md con: iniciativas cerradas y sus PRs,
hallazgos QIE-AUD resueltos, resultados de los controles negativo y positivo tras
B2, resultado del experimento X1 (brecha IEX/SIP) y la lista de bloqueos que
requieren decisión del propietario.
```
