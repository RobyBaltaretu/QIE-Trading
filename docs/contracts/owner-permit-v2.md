# Permiso del propietario v2

Estado: implementación parcial en `RESEARCH_ONLY`. No se emiten órdenes.

- El permiso de una recomendación exacta contiene `recommendation_hash`,
  `approved_at`, `expires_at`, `nonce` aleatorio de 128 bits y HMAC-SHA256 de
  la operación completa y de estos campos con dominio `QIE/owner-permit/v3`. La clave de 256 bits se guarda
  con DPAPI del usuario en `QIE/secrets/owner-permit.dpapi`, separada del token
  web y de las credenciales de Alpaca.
- `oms.build_intent` exige la clave y verifica el HMAC con comparación de tiempo
  constante antes de construir el intent. Un MAC ausente, cambiado o firmado
  con otra clave se rechaza.
- `paper_orchestrator.execute` carga la clave del almacén local. La validación
  y vinculación de la reserva consume el nonce con UNIQUE en
  `reservations.sqlite3`, dentro de la misma transacción de `BOUND`. Un segundo
  intento con la misma reserva no puede reutilizar el permiso aunque se recree
  `oms.sqlite3`. Una caída entre reserva y OMS deja riesgo ocupado; C4 debe
  reconciliar ese caso antes de habilitar envíos.
- `owner-permit-issue` exige terminal interactivo, frase exacta y una reserva
  ACTIVE vigente. El archivo corto de permiso se cifra con DPAPI; el comando
  permanece bloqueado por `PAPER_POLICY_APPROVED=False` hasta que los
  checkpoints y la aprobación específica permitan el programa paper.
- El dry-run usa una clave efímera solo para previsualizar y bloquea todo POST.
  El panel no convierte la aprobación general del programa en permiso de una
  orden: `owner_authorized` global permanece falso.

La propuesta ya no acepta autorización, hash de permiso, sesión ni frescura.
El gateway comprueba la sesión y la edad. La preparación solo produce
PREVIEW_ONLY. La configuración de ejecución se retiró y el transporte urllib
rechaza mutaciones incluso con una configuración fabricada. Las pruebas
usan transportes simulados. C5 requiere integrar la verificación por orden
antes de habilitar una ruta de escritura.

## QIE-AUD-907 / preflight v2

Solo se admite en el OMS un informe firmado con HMAC-SHA256. La clave se deriva
con el dominio QIE/preflight/v2 de la clave del permiso. El ensayo usa una clave
efimera y el bit preview_only firmado. La firma incluye los hashes ordenados de
cuenta, activo, reloj, ordenes y posiciones, la entrada completa, la recomendacion
liberada y el resultado. Una evaluacion sin firma solo sirve para diagnostico.
El colector y el transporte son parte de la frontera de confianza. La firma local
no acredita por si sola la autenticidad del broker. C5 sigue bloqueado.

## Firma v3 dentro del contrato de permiso

El HMAC abarca todos los campos de RecommendationRelease, además de fecha,
caducidad y nonce. El sobre cifrado conserva su formato. Un HMAC v2 que solo
cubría el identificador deja de verificar. No existe conversión automática.
La reserva incluye una copia de la operación en la misma transacción. El CLI
exige una copia íntegra y coincidente con la reserva ACTIVE, muestra la orden
completa y comprueba su vigencia tras recibir la frase. Las reservas anteriores
sin copia, las previsualizaciones y las copias corruptas no permiten emitir.
La huella local de la copia detecta corrupción accidental. No es una firma
de origen del broker. La política de emisión sigue desactivada.
