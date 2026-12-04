# Permiso del propietario v2

Estado: implementación parcial en `RESEARCH_ONLY`. No se emiten órdenes.

- El permiso de una recomendación exacta contiene `recommendation_hash`,
  `approved_at`, `expires_at`, `nonce` aleatorio de 128 bits y HMAC-SHA256 de
  estos campos con dominio `QIE/owner-permit/v2`. La clave de 256 bits se guarda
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

Pendiente: la propuesta puede autodeclarar `paper_program_authorized`, hashes y
frescura (E06 T10); `config.execution_config(True, True)` sigue siendo un
constructor programático de configuración, aunque por sí solo ya no permite
un intent sin HMAC. Se requiere conectar el permiso emitido a un flujo de
recomendación y preflight con evidencia real, y unidad transaccional C4. No
declarar A8 completo ni habilitar paper por este cambio.
