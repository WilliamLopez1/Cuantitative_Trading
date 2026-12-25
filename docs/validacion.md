# Validación estadística

Decide si la ventaja de una estrategia es real o fruto de la suerte y de haber probado muchas
variantes. Responde **ACEPTAR**, **DESCARTAR** o **NO CONCLUYENTE**.

## Uso

```bash
python -m cuantitative_trading.validation rendimientos.csv --name momentum \
    --holdout-start 2025-10-29 --baseline momentum.json
```

El CSV tiene una fila por sesión, con la fecha en la primera columna, y una columna por variante
probada. Los valores son rendimientos simples diarios **netos de costos** (0.001 = 0,1 %) y 0.0 los
días sin operaciones. Incluye todas las variantes probadas, también las malas: ocultarlas invalida la
corrección. Si faltan algunas, declara el total con `--n-trials`.

`--baseline` guarda los rendimientos fuera de muestra para vigilar en vivo cuándo reentrenar.

## Criterios

Los umbrales están en `Criteria` y se fijan antes de ver los resultados.

| Paso | Prueba | Criterio |
|---|---|---|
| 1 | Datos suficientes | 379 sesiones de desarrollo y 63 reservadas |
| 2 | SPA de Hansen: ¿alguna variante gana, contando todas las probadas? | p < 0,05 |
| 3 | Sharpe deflactado de la mejor variante | > 0,95 |
| 4 | Walk-forward: elige con el pasado y mide los 63 días siguientes | Límite inferior del IC 90 % del Sharpe > 0 |
| 5 | Periodo reservado, una sola vez | p < 0,10, dividido entre las estrategias que lo han usado |

- **DESCARTAR**: falla algún paso del 2 al 4, y entonces el periodo reservado no se abre, o la
  estrategia no gana en el 5. Significa que no hay pruebas suficientes de ventaja, no que se haya
  demostrado su ausencia.
- **NO CONCLUYENTE**: faltan datos, o gana en el periodo reservado sin alcanzar el umbral.
- **ACEPTAR**: supera todo. Habilita la prueba con dinero ficticio, no el uso de dinero real.

El Sharpe deflactado se aparta de la fórmula publicada en un punto: la dispersión entre intentos se
limita a la que produciría el azar, 1/√sesiones. Sin esa cota, probar variantes que pierden mucho
subía el umbral hasta impedir que se aceptara una buena.

Los intervalos usan bootstrap estacionario, que conserva la dependencia entre días. La probabilidad de
sobreajuste (PBO) solo informa: también ronda el 50 % si todas las variantes son igual de buenas.

## Periodo reservado

`validation_ledger.json` recuerda qué fechas se han usado. Una estrategia no puede repetir la prueba
final sobre ellas y cada estrategia adicional afronta un umbral más duro. El registro debe
conservarse y compartirse: borrarlo o cambiar el nombre de la estrategia anula la protección.

Si los datos terminan antes de `--holdout-start`, solo se evalúa el desarrollo: puede descartar, pero
nunca aceptar.

Propuesta para SPY y QQQ: reservar del 2025-10-29 al 2026-10-28. Las fechas posteriores ya se han
visto, así que el CSV debe terminar el 2026-10-28.

## Cuánto acierta

Resultados con **series simuladas**, no con datos de mercado: 1260 sesiones (5 años), colas gruesas,
volatilidad agrupada y 500 repeticiones por caso. El Sharpe es anual y neto.

| Caso simulado | Acepta | No concluyente | Descarta |
|---|---|---|---|
| Sin ventaja, 1 variante | 0.6 % | 1.0 % | 98.4 % |
| Sin ventaja, 20 variantes | 0.0 % | 0.2 % | 99.8 % |
| Sin ventaja, 100 variantes poco correlacionadas | 0.0 % | 0.2 % | 99.8 % |
| Pierde por costos (Sharpe -1), 20 variantes | 0.0 % | 0.0 % | 100.0 % |
| Ventaja que desaparece al 80 % (Sharpe 2) | 9.0 % | 40.6 % | 50.4 % |
| Ventaja real, Sharpe 1, 20 variantes | 21.4 % | 20.4 % | 58.2 % |
| Ventaja real, Sharpe 2, 20 variantes | 74.4 % | 19.4 % | 6.2 % |
| Ventaja real, Sharpe 3, 20 variantes | 95.6 % | 4.2 % | 0.2 % |
| Una buena (Sharpe 2) entre 20 | 54.2 % | 13.4 % | 32.4 % |
| Una buena (Sharpe 2) y 19 que pierden (Sharpe -2) | 53.2 % | 13.0 % | 33.8 % |
| Una sin ventaja y 19 que pierden (Sharpe -2) | 0.0 % | 0.0 % | 100.0 % |
| Una buena (Sharpe 3) entre 20 | 95.4 % | 3.6 % | 1.0 % |

Es un filtro exigente: una ventaja real con Sharpe 1 solo se acepta una de cada cinco veces con cinco años de datos.
Se reproduce con `python scripts/calibrate_validation.py --runs 500`.

## Límites

- No detecta errores del backtest: si las señales usan información futura o los costos son
  demasiado bajos, el validador lo toma por ventaja.
- Compara con no operar. Si una variante mantiene parte del capital invertida en el mercado, resta antes
  esa misma exposición; de lo contrario se toma la subida del mercado por ventaja.
- El walk-forward elige entre variantes ya calculadas. Un modelo que se ajusta a los datos debe
  reentrenarse en cada tramo con `walk_forward_splits`.
- Una ventaja que desaparece justo antes del periodo reservado aún puede pasar por suerte cerca de
  una de cada diez veces.

## Referencias

- Hansen (2005), *A Test for Superior Predictive Ability*.
- Bailey y López de Prado (2014), *The Deflated Sharpe Ratio*.
- Politis y Romano (1994), *The Stationary Bootstrap*; Politis y White (2004), con la corrección de 2009.
- Bailey, Borwein, López de Prado y Zhu (2015), *The Probability of Backtest Overfitting*.
