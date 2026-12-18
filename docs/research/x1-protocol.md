# X1 v1 | Comparabilidad de IEX y SIP

Prerregistro de investigación previa a la medición. QIE-033, QIE-AUD-507.
La muestra intradía de cinco minutos del 3 de diciembre queda excluida.
No autoriza certificación, suscripciones, envíos ni cambios de universo.

## Selección y reloj

Congelar el hash del calendario y las primeras 60 sesiones regulares completas
de la partición de desarrollo aprobada, por orden temporal, después de las
20 sesiones de calentamiento. Excluir medias sesiones por calendario antes
de observar barras. No sustituir días malos. No leer la partición final.
Universo fijo SPY, QQQ, AAPL, MSFT y NVDA. SPY también es referencia.
Mismos minutos, mismo código ORB v2 y misma configuración. Comparar señales
de investigación antes del sizing y del filtro de precio. Mantener aparte
los recuentos operables con la política vigente.

Barras crudas Alpaca de un minuto. Consultar ambos históricos con fin al menos
16 minutos anterior a la captura. Conservar respuesta, hash, paginación, feed,
event_time, available_at, ajuste, acciones corporativas y versión de código.
Reconstruir por separado, sin imputar minutos ni completar IEX con SIP.
El reloj de evento sirve solo para contraste histórico. No atribuir a SIP
disponibilidad en vivo. Registrar retrasos observados por separado.
Una ausencia de datos no equivale a una abstención. Informar cobertura y
razón de cada ausencia. Sin las 300 parejas sesión-símbolo evaluables,
la conclusión favorable queda bloqueada.

## Decisión congelada

En cada pareja comparar el minuto de la primera señal larga ORB v2 dentro
de la ventana. Contar una discrepancia si solo un feed señala o los minutos
difieren. Denominador: unión de parejas con señal en algún feed. Dos abstenciones
no inflan el acuerdo. Exigir 30 parejas con señal como mínimo. Reportar por
símbolo y global, con intervalo descriptivo por remuestreo de sesiones
(5.000 réplicas, bloques de cinco, semilla 19).

Calcular VWAP acumulado en el primer minuto señalado por cualquiera de los
dos feeds. Comparar el percentil 95 de diferencias absolutas en pb sobre
VWAP SIP con la mediana de la distancia entrada-stop SIP en pb sobre entrada.
Usar rango más próximo superior para p95 y mediana convencional. Exigir 30
stops SIP. Reportar también OHLC, volumen, RVOL, rango de apertura y régimen.
Para cada símbolo exigir correlación de Pearson >= 0,95 entre feeds en RVOL,
VWAP y amplitud del rango de apertura en pb a las 10:00 ET, una observación
por sesión. Varianza nula o datos incompletos impiden concluir equivalencia.

Si discrepa más del 10 % o el p95 supera el stop típico o una correlación
es inferior a 0,95, IEX queda solo para vigilancia. Si falta evidencia, mantener
el bloqueo. En otro caso solo se puede proponer revisión. No existe PASS
operativo. La prueba no mide rentabilidad, licencias ni calidad de ejecución.
Cualquier cambio del protocolo exige nueva versión antes de medir.
