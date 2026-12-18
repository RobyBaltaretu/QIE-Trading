# B2 | Capacidad y potencia del control E03

18 de diciembre de 2026. Solo retornos sintéticos de desarrollo, una
operación por sesión, sin consultar datos ni holdout oficial. Este informe
no mide la rentabilidad de ORB. QIE-AUD-305 continúa abierto.

## Resultados reproducibles

Desde la raíz, en docs/audit/multidisciplinary/scripts, ejecutar con Python
aislado y sin dependencias nuevas.

```text
python -I docs/audit/multidisciplinary/scripts/E03_capacity.py
python -I docs/audit/multidisciplinary/scripts/E03_aggregate.py --seeds 100
python -I docs/audit/multidisciplinary/scripts/E03_aggregate.py --seeds 100 --sessions 766 --binary-positive-only
```

| Distribución | R medio teórico | Sesiones | Operaciones fuera de muestra | Intervalo positivo /100 | Desarrollo aceptado /100 |
|---|---:|---:|---:|---:|---:|
| Binaria | 0 | 640 | 189 | 0 | 0 |
| Mixta | 0 | 640 | 189 | 0 | 0 |
| Binaria | +0,15 | 640 | 189 | 16 | 0 |
| Mixta | +0,15 | 640 | 189 | 31 | 0 |
| Binaria | +0,15 | 766 | 315 | 27 | 8 |

Ninguna certificación. La última columna exige que solo quede pendiente el
holdout. En 766 sesiones hubo 91 fallos de estrés, 83 de drawdown base, 73
de intervalo y 57 de factor de beneficio. Las causas se solapan y el motor
puede devolver un rechazo antes de enumerar todos los demás motivos.

## Dos condiciones necesarias

El plan real reserva 325 sesiones iniciales y 126 finales y utiliza ventanas
completas de 63. Con 640 hay tres ventanas y faltan 111 operaciones para el
mínimo de 300. Con 765 hay cuatro ventanas. Con 766 hay cinco. Se necesitarían
300 de 315 posibles ejecuciones. El cero de falsos positivos del criterio
completo a 640 no demuestra calibración porque tampoco puede pasar un positivo.

En el control binario independiente de E03 la probabilidad de ganar es
(1 + 0,15) / 2,5 = 0,46. Los retornos netos son +1,5R y -1R. El estrés añade
0,02R de coste por operación. El factor de beneficio poblacional pasa de
1,2778 a 1,2360, por debajo de 1,3. Una muestra concreta puede superarlo.

La prueba calcula la distribución del drawdown actual en centésimas de R
y descarta trayectorias que exceden 1000. Desde d, una ganancia lleva a
max(0, d - 148) con peso 23 y una pérdida a d + 102 con peso 27. Se parte
de cero y se divide la suma de pesos al paso n por 50 elevado a n.
La probabilidad de sobrevivir 300 pasos es 0,154129617093. En una muestra
más larga también hay que sobrevivir los primeros 300. El resto de filtros
solo puede reducir esta probabilidad. El límite se aplica a la distribución
binaria i.i.d. definida aquí, no a otros controles, ni a una tasa empírica
garantizada en 100 semillas. La regresión enumera las 256 trayectorias de
ocho pasos y las compara con el drawdown real de QIE en cuatro umbrales.

## Propuesta pendiente

Conservar íntegros los controles financieros. Prerregistrar por separado
la potencia del contraste estadístico y una prueba de admisión financiera
con una distribución que cumpla las condiciones en población. Fijar tamaño,
costes y variantes antes de medir. Requiere decisión del propietario antes
de sustituir el criterio de 80 %. El test sobre barras con las 20 variantes
sigue pendiente. No ejecutar B3 con este diagnóstico.
