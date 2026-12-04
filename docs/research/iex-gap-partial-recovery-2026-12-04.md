# Reparación parcial de gaps IEX — 2026-12-04

## Resultado observado

El ledger de stream tenía siete intervalos abiertos que sumaban 21 minutos. Dos sondas históricas GET consecutivas de `feed=iex` devolvieron los mismos hashes y minutos disponibles para cada intervalo. Cuatro intervalos no tenían barras; los otros tres tenían 4/5, 8/9 y 2/3 barras. Los artefactos locales de las sondas tienen SHA-256 `93ba38de75cea8c398fb0981a6b0ee08e837b57ae3a803bb6b87aed697b924f0` y `d61c6dc4964f052cf72d9ba17cbfc0d3fb0d0de97c875dc477e684f5710c17f1`. Esa repetición inmediata acredita estabilidad de las respuestas observadas, no una política de ausencia legítima.

QIE reparó exclusivamente las **14 barras IEX exactas** presentes en los tres intervalos parciales. El evento `GAP_PARTIALLY_REPAIRED` conserva el intervalo original como `SPLIT` y crea los subintervalos todavía abiertos, con verificación de la cadena y de la proyección SQLite. El ledger quedó en **3.609 eventos**, cabeza `faac75258e9d27a6954368d2e251aab6932d6f72a8940d47e494a2453a5f1b56` y **1.937 barras**. No se usó SIP para reparar IEX, no hubo POST y ningún gate cambió.

Una tercera sonda sobre los subintervalos abiertos, artefacto SHA-256 `368ad94a2075e0eabdb6cc562f2347249ca39829beb150626d3f28d5fd26bb4b`, devolvió `NO_IEX_BAR_RETURNED` para estos siete minutos UTC del 2026-12-03:

| Símbolo | Minuto UTC | ID minuto |
| --- | --- | ---: |
| QQQ | 17:47 | 29938667 |
| MSFT | 18:31 | 29938711 |
| QQQ | 19:20 | 29938760 |
| QQQ | 19:22 | 29938762 |
| MSFT | 19:39 | 29938779 |
| QQQ | 20:03 | 29938803 |
| QQQ | 20:17 | 29938817 |

Las 14 barras recuperadas explican una parte de la pérdida de continuidad del stream; los siete minutos restantes siguen sin prueba de ausencia legítima de operaciones IEX. QIE-034 y ADR-020 permanecen abiertos. La comparación previa con SIP histórico es solo diagnóstica y no autoriza rellenar IEX ni tratar SIP retrasado como información live.
