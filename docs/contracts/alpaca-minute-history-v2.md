# D1 | Histórico de un minuto para investigación

El perfil de cinco minutos sigue limitado a IEX. El constructor minute_history
permite iex y sip con 1Min, raw, asc y asof=- para omitir remapeos automáticos.
Máximo 25 símbolos. Los extremos de la consulta son inicios de vela inclusivos,
alineados al minuto. El fin debe ser anterior o igual a ahora menos 16 minutos.
Comprobar el reloj antes de cada GET y al reconstruir con retrieved_at.
[Referencia de Alpaca](https://docs.alpaca.markets/us/reference/stockbars).

La descarga conserva la misma consulta al paginar y cambia solo page_token.
Guardar la URL, hash de consulta, bytes de respuesta, hash y hora de captura.
La reconstrucción verifica los hashes, continuidad de tokens y fin de página.
No mezclar perfiles en el mismo lote. Rechazar al construir si el cierre más
30 segundos o el instante de disponibilidad modelada superan la captura.

FrozenBar identifica feed, event_start, event_end, price_basis RAW y
source_response_hash. El manifiesto declara proveedor ALPACA. Para minutos,
available_at es la captura observada. No se retrotrae al instante del evento.
La descarga histórica por sí sola no acredita disponibilidad en vivo.
certification_eligible es falso para los dos perfiles de minuto. No hay acceso
a órdenes ni se emplean datos del holdout.

## Canal de acciones corporativas

El comando de investigación fetch-corporate-actions requiere --symbol por
instrumento y --start y --end como fechas ISO inclusivas de proceso. Solo GET,
sin redirecciones. data_quality=all incluye registros incompletos. El lote
conserva URL, bytes UTF-8 y hash por página, y la hora de la última captura
como disponibilidad del lote. Un cursor repetido, un error HTTP o una cadena
incompleta impiden publicar el artefacto. Se relee y verifica tras persistir.

NO_RECORDS_OBSERVED no acredita ausencia. REVIEW_REQUIRED obliga a revisar
registros antes de interpretar cambios de precio. Ambos estados son ajenos
a la certificación. Referencia de [acciones corporativas](https://docs.alpaca.markets/us/reference/corporateactions-1).
La fecha de proceso no prueba cuándo se publicó una acción. Hasta verificar
su procedencia y reloj, no aplicar ajustes ni habilitar certificación.

## Particiones y lectura selectiva

fetch-historical-unverified admite --minute-feed iex o --minute-feed sip.
Sin ese parámetro se mantiene IEX de cinco minutos. Para minutos se rechaza
--availability-delay-seconds y se declara PAGE_RETRIEVED_AT. El usuario debe
limitar las fechas a desarrollo. Este comando no gestiona el holdout oficial.

Dentro del lote atómico de cada descarga se guarda un ZIP por símbolo y día
UTC. Cada campo de FrozenBar ocupa una entrada JSON comprimida independiente,
sin conversión de precios a flotantes. La fecha UTC es una partición física,
no un calendario de sesiones. El manifiesto conserva fila, símbolo, fecha y
SHA-256 de cada archivo. Las páginas crudas siguen siendo la fuente de verdad.

dataset_store.read_minutes recibe directorio, hash de manifiesto fijado
externamente, símbolo, fecha ISO UTC y campos. Verifica el manifiesto y el
archivo seleccionado antes de descomprimir únicamente las columnas solicitadas.
load_bundle reconstruye desde páginas y compara todas las columnas. Los lotes
anteriores sin índice se pueden reconstruir, pero no permiten lectura selectiva.
El formato no requiere dependencias adicionales. No se presupone que quepan
años de histórico en memoria. Dividir por intervalos de desarrollo acotados.
