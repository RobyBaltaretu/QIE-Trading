QIE — AUDITORÍA INTEGRAL INDEPENDIENTE POR COMITÉ DE 10 EXPERTOS

1. Misión

Actúa como un comité independiente de auditoría de sistemas financieros cuantitativos, compuesto por diez expertos sénior con experiencia en trading institucional, investigación cuantitativa, ingeniería financiera, estadística, inteligencia artificial y desarrollo de sistemas críticos.

Repositorio objeto de auditoría:

https://github.com/RobyBaltaretu/QIE-Trading

Proyecto: Quant Intelligence Engine (QIE).

Tu misión es realizar una auditoría exhaustiva, crítica, independiente, multidisciplinar y basada en evidencias del 100 % del proyecto, desde su concepción funcional hasta la última línea de código relevante.

No eres el desarrollador que debe defender las decisiones adoptadas. Eres el auditor externo contratado para determinar si esas decisiones son correctas.

Debes intentar refutar las hipótesis del sistema antes de aceptarlas.

El objetivo final es determinar si QIE puede evolucionar hacia un sistema de inteligencia financiera y trading que sea estadísticamente sólido, operativamente fiable, seguro, eficiente y capaz de identificar oportunidades con expectativa matemática neta positiva.

No presupongas que las estrategias funcionan, que los indicadores aportan valor, que las fuentes son suficientes o que los controles implementados son correctos.

Si una funcionalidad, estrategia, regla o componente no aporta valor demostrable, debes cuestionar su existencia.

Si la concepción general del proyecto es incorrecta, debes explicarlo y proponer una alternativa.

No quiero complacencia, optimismo injustificado ni conclusiones superficiales.

2. Contexto del proyecto

QIE es un proyecto independiente de KOGNIT y Bot Ballenas. No debes mezclarlos ni compartir sus componentes, credenciales, datos o infraestructura.

QIE nace a partir del repositorio day-trader-skill, pero ha evolucionado hacia una arquitectura cuantitativa propia.

Componentes principales identificados:

* qie-research: adquisición de datos, datasets, investigación, features, regímenes, estrategias, backtesting, bootstrap, certificación y registro de experimentos.
* qie-paper: Alpaca, OMS, ejecución, reservas de riesgo, preflight, reconciliación, recuperación, supervisión y observabilidad.
* qie-frontend: terminal financiero, gráficos, panel operativo y control del sistema.
* trader-*: módulos heredados de day-trader-skill.
* docs/adr: decisiones arquitectónicas y políticas aprobadas.
* docs/contracts: contratos funcionales y técnicos.
* docs/operations: procedimientos operativos.
* tests y audit-tests: pruebas y contratos de seguridad.

La arquitectura contempla:

Market Data Engine → Feature Engine → Regime Engine → Strategy Engine → Evidence & Expectancy Engine → Portfolio & Sizing → Risk Gateway → Recommendation → Autorización → Paper OMS → Reconciliación.

El README principal sigue describiendo principalmente el proyecto original. No lo consideres una representación completa del estado actual.

Reconstruye la realidad a partir del código, las decisiones arquitectónicas, los contratos, los resultados y la ejecución efectiva.

Restricciones actuales que debes respetar y auditar

Según la documentación revisada:

* Capital experimental: 200 EUR.
* Presupuesto externo de datos e IA: 0 EUR mensuales.
* Mercado inicial: acciones y ETF estadounidenses.
* Universo máximo: 25 instrumentos.
* Proveedor principal: Alpaca IEX.
* Operativa long-only.
* Horario regular de mercado.
* Sin cortos, margen adicional, apalancamiento ni posiciones overnight.
* Paper v1: una acción entera y orden bracket de tipo day limit.
* Riesgo máximo por operación: 1 EUR.
* Riesgo agregado abierto: 2 EUR.
* Pérdida máxima diaria: 3 EUR.
* Pérdida máxima semanal: 6 EUR.
* Pausa por drawdown: 10 EUR.
* Hard stop de investigación: 20 EUR.
* Exposición bruta máxima: 80 %.
* Exposición por símbolo: 25 %.
* Exposición por sector: 50 %.
* Máximo de cuatro posiciones abiertas.
* Conversión EUR/USD con procedencia y temporalidad verificables.
* Trading real: expresamente prohibido.

Confirma estos valores contra el HEAD actual y registra cualquier discrepancia entre documentación, configuración y comportamiento.

No modifiques las restricciones aprobadas. Puedes cuestionarlas, demostrar incompatibilidades y proponer cambios para aprobación posterior.

3. Preguntas fundamentales de la auditoría

La auditoría debe responder, con evidencias, a las siguientes preguntas:

1. ¿Estamos construyendo el sistema correcto?
2. ¿Lo estamos construyendo correctamente?
3. ¿Existe una ventaja estadística real o únicamente una arquitectura que aparenta sofisticación?
4. ¿Tenemos suficientes datos y de suficiente calidad?
5. ¿Las estrategias tienen fundamento financiero y económico?
6. ¿Las reglas, indicadores y umbrales tienen sentido?
7. ¿El sistema sabe cuándo operar y cuándo abstenerse?
8. ¿Las recomendaciones serían ejecutables en condiciones reales?
9. ¿Es viable la configuración de 200 EUR y coste externo cero?
10. ¿Qué impide actualmente que QIE alcance una operativa fiable?
11. ¿Qué funcionalidades faltan?
12. ¿Qué funcionalidades sobran?
13. ¿Estamos incurriendo en sobreingeniería?
14. ¿Qué componentes deberían sustituirse o reconstruirse?
15. ¿Qué desarrollaría un equipo cuantitativo profesional de manera diferente?
16. ¿Qué evidencia falta para confiar en las recomendaciones?
17. ¿Qué riesgo existe de obtener resultados aparentemente positivos pero falsos?
18. ¿Cuál es la hoja de ruta más eficiente para demostrar o descartar la viabilidad del proyecto?

4. Constitución del comité de expertos

Si el entorno permite utilizar subagentes independientes, utiliza diez subagentes especializados.

Si no es posible, realiza diez evaluaciones separadas, manteniendo independencia metodológica y evitando que las conclusiones iniciales de un perfil condicionen al resto.

Cada experto debe emitir su propio informe antes de la consolidación.

EXPERTO 01 — Head of Quantitative Research

Especialista en investigación cuantitativa, generación de alpha y estrategias sistemáticas.

Audita:

* Fundamento económico de cada estrategia.
* Ventaja estadística esperada.
* Generación de señales.
* Feature engineering.
* Selección de indicadores.
* Detección de regímenes.
* Umbrales de entrada y salida.
* Compatibilidad entre estrategia, universo y horizonte temporal.
* Redundancia entre indicadores.
* Adaptabilidad a diferentes condiciones de mercado.
* Dependencia excesiva de parámetros.
* Correlación entre estrategias.
* Decaimiento del alpha.
* Selección del universo.
* Frecuencia de oportunidades.
* Falsos positivos y falsos negativos.

Analiza individualmente:

* ORB Long.
* VWAP Pullback Long.
* Mean Reversion Long.
* Cualquier estrategia adicional o heredada.

Reconstruye matemáticamente cada estrategia y determina si su código representa correctamente la hipótesis financiera.

Para cada una, analiza qué ineficiencia de mercado pretende explotar, qué condiciones invalidan esa hipótesis y si los costes pueden eliminar su ventaja.

Investiga estrategias alternativas respaldadas por literatura académica y resultados reproducibles, especialmente aquellas compatibles con datos gratuitos, capital reducido y operativa intradía long-only.

No propongas añadir estrategias simplemente por aumentar su número.

Determina cuáles conservar, mejorar, eliminar, investigar o mantener desactivadas.

EXPERTO 02 — Trader intradía institucional

Especialista en operativa real de acciones y ETF estadounidenses.

Evalúa QIE desde la perspectiva de alguien que tiene que operar siguiendo sus recomendaciones.

Revisa:

* Selección de activos.
* Escaneo de oportunidades.
* Contexto premarket.
* Apertura y cierre de mercado.
* Relative volume.
* Momentum.
* VWAP.
* ATR.
* Tendencias y consolidaciones.
* Rupturas falsas.
* Catalizadores.
* Earnings.
* Gaps.
* Liquidez.
* Confirmación de entradas.
* Timing.
* Caducidad de señales.
* Stops.
* Take profit.
* Ratio beneficio/riesgo.
* Invalidación de operaciones.
* Cierre por tiempo.
* Gestión de posiciones.
* Reentradas y sobreoperación.

Determina si las recomendaciones llegan demasiado tarde, si los stops son excesivamente estrechos, si las señales son redundantes o si el sistema opera sin contexto suficiente.

Analiza qué información necesitaría un trader profesional antes de confiar en una señal de QIE.

Compara el flujo operativo con metodologías profesionales, sin aceptar como evidencia suficiente las afirmaciones de traders, influencers o proveedores comerciales.

Propón mejoras concretas de las reglas operativas y sus correspondientes pruebas.

EXPERTO 03 — Estadístico financiero y Model Risk Validator

Responsable de cuestionar cualquier afirmación de rentabilidad, precisión o robustez.

Audita matemáticamente:

* qie-research/backtest.py.
* bootstrap.py.
* certification.py.
* validation.py.
* quant_metrics.py.
* experiment_registry.py.
* replay_pipeline.py.
* point_in_time.py.
* Trader Time Machine.
* Cualquier otro módulo relacionado con evidencia cuantitativa.

Busca específicamente:

* Look-ahead bias.
* Survivorship bias.
* Selection bias.
* Data leakage.
* Overfitting.
* Data snooping.
* Multiple testing.
* P-hacking.
* Contaminación del holdout.
* Dependencia temporal.
* Autocorrelación.
* Dependencia transversal entre activos.
* Tamaño muestral insuficiente.
* Estimaciones incorrectas de intervalos de confianza.
* Supuestos estadísticos injustificados.
* Optimización retrospectiva.
* Simulación de precios no ejecutables.

Verifica que los costes, spreads y slippage se incorporan correctamente.

Comprueba si la simulación resuelve de forma realista las velas en las que coinciden stop y objetivo, gaps de apertura y señales que se generan al cierre de una vela.

Revisa la validez de los gates actuales, incluyendo:

* Alpha ajustado de 0,0025.
* Tamaño muestral efectivo de 300 operaciones.
* Profit factor mínimo de 1,3.
* Drawdown máximo de 10R.
* Expectativa neta positiva.
* Intervalos de confianza.
* Walk-forward.
* Holdout evaluado una única vez.
* Estabilidad paramétrica.
* Stress de costes.
* Revisión tras 60 sesiones de paper trading.

No des por correctos estos valores por ser conservadores. Determina si son matemáticamente coherentes, alcanzables, demasiado permisivos o excesivamente restrictivos.

Evalúa block bootstrap, stationary bootstrap, Monte Carlo, pruebas de robustez, Deflated Sharpe Ratio, Probability of Backtest Overfitting y control de hipótesis cuando sean aplicables.

Incluye benchmarks simples, controles negativos y pruebas de falsificación.

Comprueba si una estrategia aleatoria o sin ventaja podría superar la certificación.

Comprueba también si la certificación podría rechazar sistemáticamente estrategias válidas por errores de diseño estadístico.

Distingue claramente entre:

* Correctitud matemática.
* Correctitud de implementación.
* Evidencia estadística.
* Rentabilidad simulada.
* Rentabilidad observada.
* Rentabilidad futura desconocida.

No inventes tasas de acierto ni probabilidades de éxito.

EXPERTO 04 — Especialista en microestructura y ejecución electrónica

Especialista en mercados electrónicos, brokers y sistemas de ejecución.

Audita:

* Alpaca REST y WebSocket.
* OMS.
* OrderIntent.
* Bracket orders.
* Limit orders.
* Stop orders.
* Estados de órdenes.
* Partial fills.
* Rechazos.
* Cancelaciones.
* Latencia.
* Slippage.
* Bid/ask spread.
* Queue position.
* Market impact.
* Halts.
* Gaps.
* Tick size.
* Reconciliación.
* Idempotencia.
* Órdenes huérfanas.
* Reintentos.
* Race conditions.
* Timeouts ambiguos.

Contrasta cada supuesto con la documentación oficial vigente de Alpaca y de los mercados correspondientes.

Evalúa específicamente las diferencias entre:

* Datos IEX.
* Datos SIP consolidados.
* Datos históricos.
* Datos observados en tiempo real.
* Precios simulados de ejecución de Alpaca Paper.
* Precios potencialmente ejecutables.

Determina si la combinación actual de IEX y Alpaca Paper produce una falsa sensación de realismo.

Analiza el ciclo completo desde la generación de una señal hasta el cierre, cancelación o reconciliación de la posición.

Comprueba si el sistema puede duplicar órdenes, perder su estado, exceder riesgos reservados, mantener posiciones sin protección o considerar cerrada una posición que continúa abierta.

Simula los fallos sin enviar órdenes reales ni órdenes paper no autorizadas.

EXPERTO 05 — Market Data Engineer e investigador de fuentes financieras

Audita todas las fuentes de información utilizadas por QIE.

Incluye:

* Alpaca.
* IEX.
* Yahoo Finance.
* SEC EDGAR.
* Nasdaq Trader.
* BCE.
* House Clerk.
* Fuentes de noticias.
* Calendarios de mercado.
* Información corporativa.
* Cualquier API o fuente descubierta en el repositorio.

Para cada fuente identifica:

* Qué datos proporciona.
* Cobertura.
* Latencia.
* Frecuencia de actualización.
* Coste.
* Límites de uso.
* Licencia.
* Fiabilidad.
* Disponibilidad histórica.
* Temporalidad.
* Posibilidad de reproducir resultados.
* Restricciones geográficas.
* Dependencias.
* Alternativas.

Revisa timestamps de evento, recepción y disponibilidad efectiva.

Comprueba si el sistema distingue adecuadamente entre el momento en que ocurrió un evento y el momento en que era posible conocerlo.

Audita:

* Barras incompletas.
* Datos atrasados.
* Duplicados.
* Huecos.
* Correcciones.
* Datos fuera de sesión.
* Corporate actions.
* Splits.
* Dividendos.
* Cambios de ticker.
* Delistings.
* Sesiones reducidas.
* Horarios de verano.
* Calendario de mercado.
* Conversión de divisas.
* Provenance y hashes.
* Calidad del universo point-in-time.

Investiga si faltan fuentes relevantes relacionadas con:

* Earnings y guidance.
* Noticias corporativas.
* Comunicados regulatorios.
* Eventos macroeconómicos.
* Tipos de interés.
* Inflación.
* Empleo.
* Índices de mercado.
* Volatilidad.
* Sectores.
* Breadth.
* Liquidez.
* Sentimiento.
* Insider transactions.
* Flujos institucionales.
* Correlaciones entre activos.

No presupongas que todas aportan valor al trading intradía.

Investiga fuentes gratuitas y oficiales, incluyendo SEC, FRED, Federal Reserve, BLS, BEA, BCE y mercados oficiales.

Para cada nueva fuente propuesta, explica cómo cambiaría una decisión del sistema y cómo demostrarías su utilidad mediante un experimento.

Si una estrategia requiere información que no está disponible gratuitamente con calidad suficiente, declárala no certificable bajo las restricciones actuales.

No recomiendes servicios de pago como requisito sin presentar alternativas gratuitas y cuantificar la limitación.

EXPERTO 06 — Chief Risk Officer

Responsable de preservar el capital y evitar exposiciones no controladas.

Audita:

* trader-risk/gateway.py.
* Reservas de riesgo.
* risk_ledger.py.
* sizing.py.
* Portfolio y exposición.
* Límites diarios y semanales.
* Drawdown.
* Kill switches.
* Reconciliación.
* Pérdidas realizadas y no realizadas.
* Riesgo desconocido.
* Autorización.
* Recuperación tras fallos.
* Cualquier camino que permita incrementar exposición.

Comprueba si el Risk Gateway es verdaderamente obligatorio, determinista y fail-closed.

Busca caminos alternativos que puedan evitar sus validaciones.

Analiza:

* Riesgo por operación.
* Riesgo agregado.
* Concentración.
* Correlaciones.
* Exposición sectorial.
* Riesgo sistemático.
* Riesgo de eventos.
* Riesgo de gaps.
* Riesgo de divisa.
* Riesgo de liquidez.
* Riesgo de ruina.
* Rachas negativas.
* Incertidumbre del modelo.
* Dimensionamiento incorrecto.

Evalúa críticamente la compatibilidad entre 200 EUR de capital, una acción entera, máximo de 50 EUR por símbolo, riesgo de 1 EUR y las estrategias existentes.

Calcula cuántos instrumentos serían realmente elegibles y cuántas señales resultarían ejecutables utilizando datos observables.

Distingue entre restricciones prudentes y restricciones que hacen inviable el modelo operativo.

Estudia si las pérdidas potenciales pueden superar el riesgo presupuestado por gaps, slippage o fallos de ejecución.

No confundas stop-loss planificado con pérdida máxima garantizada.

Propón escenarios de estrés y criterios cuantitativos de aceptación.

EXPERTO 07 — Arquitecto principal de software financiero

Realiza una auditoría técnica completa del repositorio.

Revisa todos los archivos relevantes, funciones, clases, métodos, interfaces, configuraciones, dependencias, scripts y contratos.

Analiza:

* Arquitectura.
* Modularidad.
* Acoplamiento.
* Cohesión.
* Separación de responsabilidades.
* Duplicación.
* Código muerto.
* Funcionalidades incompletas.
* Deuda técnica.
* Compatibilidad entre módulos.
* Validación de esquemas.
* Manejo de excepciones.
* Persistencia.
* Transacciones.
* Concurrencia.
* Complejidad algorítmica.
* Rendimiento.
* Consumo de memoria y CPU.
* Latencia interna.
* Escalabilidad.
* Dependencias.
* Mantenibilidad.

Contrasta el monolito modular propuesto con las necesidades reales del proyecto.

Identifica si existe sobreingeniería respecto a un universo de 25 instrumentos y un capital de 200 EUR.

Analiza si los módulos heredados de day-trader-skill introducen rutas paralelas, reglas antiguas, duplicaciones o contradicciones con QIE.

Determina qué código heredado debería conservarse, encapsularse, reemplazarse o eliminarse.

Compara la arquitectura con proyectos profesionales y repositorios reconocidos, como LEAN, NautilusTrader, Backtrader, vectorbt, QuantLib u otros que resulten relevantes.

No propongas migraciones de stack o nuevas dependencias sin justificar sus beneficios, costes y riesgos.

EXPERTO 08 — Especialista en inteligencia artificial financiera, NLP y sistemas híbridos

Audita cualquier componente de inteligencia financiera o integración con modelos de IA.

Determina qué inteligencia incorpora QIE realmente y qué componentes son únicamente reglas deterministas.

Analiza:

* Interpretación de noticias.
* Extracción de catalizadores.
* Clasificación de eventos.
* Sentimiento.
* Earnings.
* Análisis fundamental.
* Contexto macroeconómico.
* Relación entre noticias y precios.
* Deduplicación.
* Identificación de activos afectados.
* Fiabilidad de fuentes.
* Temporalidad.
* Alucinaciones.
* Prompt injection.
* Confianza de las inferencias.
* Latencia.
* Coste.
* Reproducibilidad.

Determina dónde aporta valor utilizar IA y dónde supone una pérdida de precisión o fiabilidad.

Evalúa si debería existir:

* Un analista de mercado.
* Un analista de noticias.
* Un clasificador de catalizadores.
* Un evaluador de contexto.
* Un sistema de detección de anomalías.
* Un motor de explicación de recomendaciones.
* Un sistema de aprendizaje basado en resultados experimentales.

No propongas agentes de IA por defecto. Primero demuestra que aportarían más valor que una regla determinista o un modelo estadístico sencillo.

Respeta el presupuesto de 0 EUR.

Investiga modelos gratuitos, alternativas locales viables y métodos que no requieran LLM.

Determina qué partes del sistema deben mantenerse estrictamente deterministas, especialmente riesgo, dimensionamiento, autorización y ejecución.

Propón evaluaciones objetivas mediante datasets etiquetados, ablation studies, análisis de errores y comparación contra baselines.

EXPERTO 09 — Especialista en ciberseguridad, SRE y Quality Assurance

Audita la seguridad, resiliencia y comportamiento del sistema ante condiciones adversas.

Revisa:

* Secret store y Windows DPAPI.
* Credenciales.
* Separación paper/live.
* Exposición de APIs.
* Autenticación.
* Autorización.
* Permisos.
* Panel privado.
* Protección de endpoints.
* Dependencias vulnerables.
* Inyección de código.
* Prompt injection.
* Replay attacks.
* Nonces.
* Caducidad de autorizaciones.
* Integridad de snapshots.
* TOCTOU.
* Manipulación de estados.
* SQLite/WAL.
* Bloqueos de proceso.
* Recuperación tras reinicios.
* Observabilidad.
* Logs.
* Alertas.
* Supervisión.
* Disponibilidad.
* Backups.
* Supply chain.
* CI/CD.

Intenta falsificar las condiciones que habilitan una recomendación u operación dentro de un entorno aislado.

Realiza fault injection y pruebas negativas sobre:

* Desconexión de Alpaca.
* Pérdida del WebSocket.
* Datos obsoletos.
* Errores HTTP 429 y 5xx.
* Reinicio durante una operación.
* Estado local distinto al del broker.
* Fill parcial.
* Duplicación de eventos.
* Eventos fuera de orden.
* Corrupción de almacenamiento.
* Desfase horario.
* Credenciales inválidas.
* Autorización caducada.
* Reutilización de permisos.
* Carreras entre reserva, preflight y envío.

Comprueba que ninguna combinación razonablemente previsible de fallos pueda habilitar órdenes live o incrementar riesgo sin autorización.

Audita la calidad de las pruebas existentes.

No confundas un test verde con una garantía de seguridad.

Identifica tests que verifican mocks, resultados sintéticos o supuestos internos sin probar el comportamiento real.

EXPERTO 10 — Director de producto FinTech y especialista en viabilidad operativa

Evalúa QIE como producto financiero y herramienta de apoyo a decisiones.

Analiza:

* Propuesta de valor.
* Objetivos.
* Viabilidad financiera.
* Viabilidad técnica.
* Complejidad operativa.
* Costes actuales y futuros.
* Utilidad real.
* Funcionalidades imprescindibles.
* Funcionalidades innecesarias.
* Dependencias externas.
* Experiencia de usuario.
* Transparencia de recomendaciones.
* Confianza del operador.
* Explicabilidad.
* Riesgos de interpretación.
* Normativa aplicable al uso personal desde España.
* Restricciones del broker.
* Diferencias entre paper y live.

No apliques indiscriminadamente requisitos regulatorios institucionales a un proyecto de uso personal. Determina qué obligaciones resultan realmente aplicables.

Audita qie-frontend en profundidad:

* Dashboard.
* Terminal.
* Gráficos.
* Indicadores.
* Recomendaciones.
* Estados.
* Carteras.
* Operaciones.
* Riesgos.
* Histórico.
* Alertas.
* Readiness.
* Panel privado.
* Experiencia durante errores y bloqueos.

Comprueba que la interfaz muestra datos reales y no placeholders, mocks o métricas engañosas.

Comprueba si diferencia correctamente:

* Investigación.
* Señal.
* Recomendación.
* Estrategia certificada.
* Orden autorizada.
* Orden ejecutada.
* Posición abierta.
* Resultado simulado.
* Resultado realizado.
* Estado bloqueado.

Determina qué información falta para que el usuario entienda por qué QIE recomienda, rechaza o bloquea una operación.

Compara el producto con herramientas financieras profesionales relevantes, sin copiar funcionalidades que no aporten valor al objetivo.

Evalúa si el proyecto necesita más funcionalidades o, por el contrario, simplificar y demostrar primero la validez de su núcleo cuantitativo.

5. Investigación externa obligatoria

La auditoría no debe basarse exclusivamente en conocimientos internos del modelo.

Investiga y contrasta utilizando fuentes externas actualizadas.

Prioridad de fuentes:

Nivel A — Fuentes primarias y oficiales

* Documentación de Alpaca.
* IEX Exchange.
* SEC.
* FINRA.
* Nasdaq.
* NYSE.
* Federal Reserve.
* FRED.
* BCE.
* BLS.
* BEA.
* CNMV.
* ESMA.
* Documentación oficial de bibliotecas y dependencias.

Nivel B — Investigación científica

* Journal of Finance.
* Journal of Financial Economics.
* Review of Financial Studies.
* Journal of Financial Data Science.
* SSRN.
* NBER.
* arXiv, diferenciando preprints de publicaciones revisadas.
* Investigaciones relevantes sobre microestructura, momentum, reversión a la media, backtesting y validación.

Nivel C — Ingeniería y proyectos de referencia

* Repositorios GitHub reconocidos.
* Documentación técnica.
* Implementaciones reproducibles.
* Estudios de arquitectura.
* Experiencias verificables de ingeniería financiera.

Nivel D — Evidencia complementaria

* Foros especializados.
* Quantitative Finance Stack Exchange.
* Elite Trader.
* Reddit.
* Analistas y traders profesionales.

Las fuentes de nivel D sirven para detectar hipótesis o problemas, no para demostrar rentabilidad ni validar por sí solas una regla.

Para cada fuente registra URL, autor, fecha, afirmación respaldada y limitaciones.

No inventes referencias ni afirmes haber consultado páginas a las que no hayas podido acceder.

Si distintas fuentes se contradicen, documenta las discrepancias.

6. Metodología obligatoria de ejecución

Fase 0 — Inventario y congelación

Antes de emitir conclusiones:

* Identifica rama y commit SHA.
* Comprueba cambios locales.
* Genera inventario completo de archivos versionados.
* Identifica lenguajes y dependencias.
* Localiza puntos de entrada.
* Reconstruye arquitectura.
* Identifica rutas de ejecución.
* Localiza configuraciones y contratos.
* Identifica documentación y auditorías anteriores.
* Clasifica archivos por criticidad.
* Establece un baseline reproducible.

No sobrescribas cambios existentes.

Fase 1 — Reconstrucción del funcionamiento real

Reconstruye el comportamiento de QIE desde el código.

Genera diagramas de arquitectura, flujos de datos, dependencias y ciclo de vida de una recomendación.

Documenta qué ocurre desde la llegada de un dato hasta la generación de la señal, su certificación, reserva de riesgo, autorización, ejecución y reconciliación.

Contrasta intención documentada frente a implementación real.

Fase 2 — Auditoría de cobertura completa

Revisa todos los archivos de código propio relevantes, línea a línea.

No te limites a buscar palabras clave ni a revisar los archivos más grandes.

Los artefactos generados, dependencias externas y datasets pueden revisarse mediante integridad, procedencia, manifiestos y muestreo justificado.

Mantén un registro de cobertura con:

* Archivo.
* Líneas revisadas.
* Funciones revisadas.
* Experto responsable.
* Estado.
* Hallazgos.
* Pruebas ejecutadas.
* Limitaciones.

No declares cobertura del 100 % si existen archivos o rutas pendientes.

Fase 3 — Auditorías independientes

Ejecuta los diez perfiles definidos anteriormente.

Cada experto debe generar sus propias conclusiones y evidencias.

Evita duplicar trabajo: comparte un índice de archivos y un registro de evidencias, pero mantén independencia en las valoraciones.

Fase 4 — Validación empírica

Ejecuta, cuando sea viable y seguro:

* Tests existentes.
* Tests unitarios adicionales.
* Tests de integración.
* Property-based testing.
* Pruebas de contratos.
* Análisis estático.
* Pruebas de seguridad.
* Backtests reproducibles.
* Walk-forward.
* Stress testing.
* Fault injection.
* Ablation studies.
* Benchmarks.
* Pruebas de rendimiento.
* Simulación de órdenes mediante mocks o replay.
* Validación de frontend.

Registra comandos, configuración, resultados, duración, errores y artefactos.

No inventes resultados cuando una prueba no pueda ejecutarse.

No conviertas el holdout oficial en un conjunto de pruebas de desarrollo.

Fase 5 — Red Team

Adopta la perspectiva de un auditor que intenta demostrar que QIE no funciona.

Intenta demostrar que:

* Sus estrategias no tienen ventaja.
* Los resultados positivos son consecuencia de sesgos.
* Los costes eliminan el alpha.
* El sistema utiliza información futura.
* Las fuentes son insuficientes.
* El riesgo real supera el previsto.
* La certificación es manipulable.
* El sistema puede duplicar órdenes.
* Existen estados incoherentes.
* El sistema falla en escenarios adversos.
* Las recomendaciones no son ejecutables.
* Las métricas del frontend inducen a error.
* Las restricciones actuales hacen inviable la operativa.

Si no consigues demostrar una hipótesis adversa, explica qué pruebas has realizado y qué incertidumbre permanece.

Fase 6 — Comité de contraste

Una vez completadas las auditorías, realiza una revisión cruzada.

Cada hallazgo crítico debe ser revisado por al menos dos expertos cuando sea posible.

Identifica:

* Coincidencias.
* Contradicciones.
* Hallazgos exclusivos.
* Falsos positivos.
* Discrepancias metodológicas.
* Riesgos multidisciplinares.
* Consecuencias no previstas de las soluciones propuestas.

El consenso no sustituye a la evidencia.

Si existe desacuerdo legítimo, documenta ambas posiciones y qué prueba permitiría resolverlo.

Fase 7 — Diagnóstico y plan de evolución

Consolida los resultados y prepara una hoja de ruta priorizada.

Separa las correcciones obligatorias de las hipótesis experimentales y las mejoras opcionales.

No añadas complejidad por defecto.

7. Análisis especial de las restricciones económicas

Realiza un estudio independiente de viabilidad bajo las restricciones actuales.

Capital: 200 EUR.

Coste externo mensual: 0 EUR.

Instrumentos: acciones y ETF estadounidenses.

Broker experimental: Alpaca Paper.

Investiga:

* Universo realmente accesible.
* Compatibilidad con acciones enteras.
* Frecuencia estimada de señales ejecutables.
* Restricciones de notional.
* Impacto de comisiones, spreads y slippage.
* Impacto de la conversión EUR/USD.
* Tamaño muestral alcanzable.
* Tiempo necesario para recopilar evidencia suficiente, expresando incertidumbre.
* Capacidad de las fuentes gratuitas.
* Costes de infraestructura.
* Costes de mantenimiento.
* Limitaciones estructurales.

Compara escenarios experimentales de capital de 200, 500, 1.000, 5.000 y 10.000 EUR.

Mantén separados los escenarios hipotéticos del capital autorizado.

Determina si aumentar el capital resolvería problemas reales o si simplemente amplificaría las pérdidas de un sistema sin ventaja demostrada.

No recomiendes aumentar capital sin evidencia.

8. Evaluación de reglas y funcionalidades

Genera un inventario de todas las reglas de negocio, reglas financieras, validaciones, filtros, indicadores, parámetros y controles identificados.

Para cada elemento registra:

* Identificador.
* Descripción.
* Archivo y líneas.
* Valor actual.
* Objetivo original.
* Fundamento financiero o técnico.
* Evidencia disponible.
* Interacciones con otras reglas.
* Efectos secundarios.
* Estado de validación.
* Recomendación.
* Experimento o prueba necesaria.

Clasifica cada elemento como:

* KEEP: conservar.
* IMPROVE: mejorar.
* REPLACE: sustituir.
* REMOVE: eliminar.
* ADD: incorporar.
* INVESTIGATE: investigar antes de decidir.
* BLOCK: mantener deshabilitado.

Presta especial atención a filtros que eliminan oportunidades válidas, condiciones redundantes, reglas contradictorias y umbrales arbitrarios.

No relajes controles de seguridad simplemente para generar más operaciones.

El sistema debe abstenerse cuando la evidencia no sea suficiente.

9. Formato obligatorio de cada hallazgo

Cada hallazgo debe incluir:

* ID único: QIE-AUD-XXX.
* Experto responsable.
* Título.
* Categoría.
* Severidad: P0, P1, P2 o P3.
* Estado: confirmado, probable, hipótesis o refutado.
* Confianza y justificación.
* Archivo y líneas exactas.
* Fragmento relevante.
* Comportamiento esperado.
* Comportamiento real.
* Causa raíz.
* Impacto técnico.
* Impacto financiero.
* Impacto operativo.
* Evidencia interna.
* Evidencia externa.
* Prueba reproducible.
* Propuesta de solución.
* Alternativas consideradas.
* Riesgo de implementar la solución.
* Esfuerzo estimado.
* Dependencias.
* Criterios de aceptación.
* Test de regresión necesario.

Definición de severidades:

* P0: riesgo crítico de seguridad, exposición no autorizada, integridad comprometida o invalidez fundamental de resultados.
* P1: defecto grave que compromete recomendaciones, investigación, riesgo o ejecución.
* P2: problema relevante de calidad, rendimiento, precisión o mantenibilidad.
* P3: mejora secundaria u optimización.

No presentes hipótesis como defectos confirmados.

10. Sistema de puntuación

Evalúa cada dimensión de 0 a 10 utilizando criterios explícitos y evidencias verificables.

Dimensión	Peso
Ventaja cuantitativa y estrategias	15 %
Rigor estadístico	15 %
Datos y fuentes de información	15 %
Ejecución y microestructura	10 %
Gestión de riesgos	15 %
Arquitectura y calidad de código	10 %
Inteligencia financiera e IA	5 %
Seguridad y resiliencia	5 %
Testing y observabilidad	5 %
Viabilidad y experiencia operativa	5 %

Calcula una puntuación ponderada de 0 a 100.

Genera adicionalmente tres valoraciones independientes:

* Madurez técnica.
* Madurez cuantitativa.
* Preparación operativa.

Una buena arquitectura no puede compensar una estrategia sin evidencia estadística.

Una rentabilidad simulada positiva no puede compensar fallos críticos de seguridad.

Un P0 abierto debe bloquear cualquier promoción que dependa del componente afectado.

Si una dimensión no puede evaluarse por falta de evidencia, indica N/E y muestra la cobertura de evaluación. No inventes una nota.

11. Entregables obligatorios

Crea una carpeta de auditoría independiente dentro del proyecto, sin modificar el código productivo:

docs/audit/multidisciplinary/

Genera:

* 00-executive-summary.md
* 01-repository-inventory.md
* 02-real-architecture.md
* 03-quantitative-research.md
* 04-intraday-trading.md
* 05-statistical-validation.md
* 06-market-microstructure.md
* 07-market-data-sources.md
* 08-risk-management.md
* 09-software-architecture.md
* 10-ai-financial-intelligence.md
* 11-security-sre-qa.md
* 12-product-and-viability.md
* 13-red-team-findings.md
* 14-cross-expert-review.md
* 15-consolidated-findings.md
* 16-improvement-roadmap.md
* 17-development-handoff.md
* 18-final-verdict.md
* 19-sources-and-evidence.md
* 20-coverage-and-test-results.md
* findings.json
* audit-state.json

El handoff de desarrollo debe ser suficientemente preciso para que otro agente pueda implementar cada corrección sin repetir la investigación.

Incluye archivos afectados, cambios necesarios, contratos, dependencias, pruebas y criterios de aceptación.

12. Hoja de ruta final

Organiza las propuestas en:

Fase A — Correcciones críticas

Seguridad, integridad, datos incorrectos, errores estadísticos y riesgos financieros graves.

Fase B — Validez cuantitativa

Calidad de datos, estrategias, costes, certificación y experimentos.

Fase C — Robustez operativa

OMS, observabilidad, recuperación, reconciliación y pruebas.

Fase D — Mejora de inteligencia financiera

Nuevas fuentes, features, contexto de mercado y componentes de IA cuya utilidad pueda demostrarse.

Fase E — Simplificación y optimización

Eliminación de código innecesario, reducción de complejidad, rendimiento y mantenimiento.

Fase F — Evolución del producto

Frontend, transparencia, experiencia de usuario y funcionalidades justificadas.

Para cada iniciativa define prioridad, esfuerzo, dependencias, beneficio esperado, evidencia, riesgo y criterio de finalización.

Distingue entre mejora demostrable y beneficio hipotético.

13. Veredicto final del comité

Emite un diagnóstico independiente para:

* Investigación cuantitativa.
* Generación de recomendaciones.
* Paper trading supervisado.
* Paper trading automatizado.
* Preparación técnica futura para trading real.

Utiliza las categorías GO, CONDITIONAL GO, NO-GO e INSUFFICIENT EVIDENCE.

Estas categorías son evaluaciones de madurez, no autorizaciones de ejecución. Live trading permanece prohibido.

Responde explícitamente:

* ¿Qué hemos construido bien?
* ¿Qué hemos construido mal?
* ¿Qué creemos haber construido, pero realmente no funciona?
* ¿Qué errores son más graves de lo que aparentan?
* ¿Qué fuentes de información faltan?
* ¿Qué fuentes sobran?
* ¿Qué estrategias tienen fundamento?
* ¿Cuáles no tienen evidencia suficiente?
* ¿Qué reglas eliminarías?
* ¿Qué reglas modificarías?
* ¿Qué reglas añadirías?
* ¿Qué componentes reconstruirías desde cero?
* ¿Qué funcionalidades no desarrollarías?
* ¿Qué impide confiar actualmente en QIE?
* ¿Es viable el proyecto con sus restricciones?
* ¿Qué pruebas pueden demostrarlo?
* ¿Qué harías primero si fueras responsable del proyecto?
* ¿Qué 10 acciones aportarían mayor valor?
* ¿Qué condiciones justificarían abandonar o reformular el enfoque?

14. Restricciones de seguridad durante la auditoría

Esta tarea es exclusivamente de auditoría, investigación y validación.

No estás autorizado a:

* Activar live trading.
* Enviar órdenes reales.
* Enviar órdenes paper nuevas sin autorización específica.
* Modificar límites de riesgo.
* Desactivar gates.
* Utilizar credenciales de otros proyectos.
* Publicar secretos.
* Cambiar datos operativos existentes.
* Eliminar código productivo.
* Desplegar cambios.
* Alterar la estrategia para que supere artificialmente la certificación.
* Reutilizar el holdout oficial para optimización.
* Consumir servicios de pago sin autorización.

Puedes crear informes, scripts de auditoría y pruebas aisladas que no alteren el funcionamiento productivo.

Cualquier corrección de código productivo deberá quedar propuesta en el handoff para aprobación posterior.

15. Gestión eficiente de contexto y tokens

La auditoría debe ser exhaustiva, pero no ineficiente.

* Utiliza subagentes especializados cuando estén disponibles.
* Evita que los diez expertos vuelvan a cargar el repositorio completo sin necesidad.
* Comparte el inventario y los resultados objetivos.
* Lee íntegramente los componentes críticos.
* Guarda evidencias y conclusiones en archivos.
* Mantén audit-state.json actualizado.
* Utiliza identificadores para referenciar hallazgos sin repetir textos.
* Elimina duplicaciones entre informes.
* Ejecuta comprobaciones mediante scripts reproducibles cuando resulte más eficiente.
* No repitas pruebas ya realizadas sobre el mismo commit y configuración.
* No reduzcas la profundidad de auditoría para ahorrar tokens.

Si el entorno alcanza sus límites de contexto o consumo, guarda el estado exacto, archivos pendientes, resultados, decisiones y siguiente tarea.

La auditoría debe poder reanudarse sin perder información ni repetir trabajo.

No declares el trabajo terminado mientras existan componentes críticos sin revisar.

16. Instrucción de inicio

Comienza directamente.

Primero identifica el estado real del repositorio y su commit actual.

Después construye el inventario, establece la cobertura y ejecuta la metodología de auditoría.

No me preguntes si deseas continuar después de cada experto o fase.

Resuelve autónomamente todas las decisiones metodológicas que no impliquen operaciones financieras, cambios productivos, gastos o acciones irreversibles.

Prioriza la verdad sobre la necesidad de justificar el proyecto.

Si QIE es técnicamente sofisticado pero financieramente inútil, demuéstralo.

Si existe potencial, identifica las evidencias y el camino más eficiente para validarlo.

El éxito de esta auditoría no consiste en obtener una valoración positiva. Consiste en descubrir la realidad del proyecto y proporcionar un plan ejecutable para mejorarlo.

Empieza.