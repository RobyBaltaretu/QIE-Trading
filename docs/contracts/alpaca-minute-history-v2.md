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

Pendiente un canal separado de [acciones corporativas](https://docs.alpaca.markets/us/reference/corporateactions-1).
La fecha de proceso no prueba cuándo se publicó una acción. Hasta verificar
su procedencia y reloj, no aplicar ajustes ni habilitar certificación.
