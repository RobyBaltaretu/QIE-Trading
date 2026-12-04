# Quant Intelligence Engine (QIE)

QIE investiga oportunidades intradía en acciones de EE. UU. con datos fechados, replay reproducible y controles de riesgo deterministas. **Estado: RESEARCH_ONLY.** No hay ventaja estadística demostrada ni autorización para enviar órdenes paper o reales. Trading real está prohibido.

QIE es independiente de KOGNIT y Bot Ballenas. No comparte con ellos código, credenciales, datos ni infraestructura.

## Estructura activa

- `qie-research/`: ingesta, features, replay y certificación cuantitativa.
- `qie-paper/`: contratos de riesgo, OMS, observación y panel. El envío paper permanece bloqueado hasta superar los checkpoints y recibir permiso escrito para cada prueba concreta.
- `qie-frontend/`: terminal de lectura React/TypeScript. El artefacto `dist/` lo produce CI; no se versiona.
- `docs/contracts/` y `docs/adr/`: contratos y decisiones.
- `docs/audit/multidisciplinary/`: auditoría independiente del commit `0c8ad5b99e0a1ec67931d8dd36df8a96af5583c7`.
- `docs/status/progress.md`: iniciativas, PRs y bloqueos.

## Verificación

La puerta `QIE quality` ejecuta pytest en Ubuntu y Windows y construye el frontend dos veces desde `package-lock.json`; compara sus hashes y publica `qie-frontend-dist` como artefacto.

```powershell
py -3.12 -m pytest -q -p no:cacheprovider tests audit-tests
```

Los módulos heredados de ejecución, sus tests históricos y el antiguo manifiesto de plugin se conservan **deshabilitados** en `docs/audit/multidisciplinary/archive/`, solo para trazabilidad. No deben instalarse ni ejecutarse. Las demás piezas `trader-*` son legado de investigación pendiente de retirada y no forman parte del camino operativo QIE.

El origen histórico fue [day-trader-skill](https://github.com/jakeschincariol/day-trader-skill); QIE tiene su propia arquitectura, política y repositorio.
