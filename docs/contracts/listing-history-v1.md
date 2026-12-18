# D2 | Listados observados y sesgo de supervivencia

El comando de investigación freeze-listings reúne los ficheros oficiales
nasdaqlisted.txt y otherlisted.txt del [directorio de Nasdaq Trader](https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs)
y dos consultas de activos de renta variable de EE. UU. del cliente Alpaca
Paper. Se consultan por separado active e inactive. Referencias del SDK de
Alpaca para [activos](https://github.com/alpacahq/alpaca-py/blob/master/alpaca/trading/client.py)
y [filtros](https://github.com/alpacahq/alpaca-py/blob/master/alpaca/trading/requests.py).
Las consultas públicas no reciben cabeceras de Alpaca. No se siguen redirecciones.

El almacén local incluye el contenido de los directorios, respuestas procesadas
de activos, hashes de origen, ID del activo y momento posterior a la última
respuesta. listing-history.sqlite3 fija un único hash por día UTC. Un segundo
intento para el mismo día se rechaza. as_of solo devuelve ese día tras
la captura y tras verificar el hash fijado. Sin datos previos se abstiene.
Una captura incompleta no publica el día. No se programó una tarea del sistema.

Se guardan inactivos aunque no figuren en el directorio, sin inferir el motivo
ni la fecha de baja. La coincidencia literal del ticker es un diagnóstico,
no una resolución de identidad de empresas ni autorización para operar.
Los registros de prueba se excluyen del conjunto de coincidencias. El catálogo
de metadatos no amplía el universo de negociación. Cada captura conserva
certification_eligible=false. Falta validar los históricos de delistados,
el calendario de publicación, las equivalencias de identificadores y la
cobertura real antes de conectar estos datos a B4 o B3.
