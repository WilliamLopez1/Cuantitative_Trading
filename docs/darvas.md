# Caja de Darvas

## La regla

Nicolas Darvas compraba acciones que marcaban máximos, hacían una pausa y volvían a subir. La pausa
es la "caja":

1. **Techo:** un máximo nuevo seguido de tres barras que no lo alcanzan.
2. **Suelo:** el mínimo desde ese techo, seguido de tres barras que no lo tocan.
3. **Compra:** una barra cierra por encima del techo.
4. **Venta:** una barra cierra por debajo del suelo. Cada caja nueva más arriba sube ese nivel.

La construcción sigue la de [Bulkowski](https://thepatternsite.com/Darvas.html) y
[ShareScope](https://www.sharescope.co.uk/sharescope_tutorial33.jsp). La señal se decide al cierre
de la barra y se ejecuta en la apertura de la siguiente.

## Variantes

Ocho por símbolo, fijadas y subidas al repositorio antes de ver ningún resultado.

| Versión | Variante | Diferencia |
|---|---|---|
| Intradía, 5 minutos | `darvas_c3_long` (principal) | Máximo por encima de la sesión anterior; solo compra |
| | `darvas_c3_long_vol` | Exige volumen de ruptura mayor que el habitual a esa hora (14 sesiones) |
| | `darvas_c3_longshort` | Añade la regla simétrica a la baja |
| | `darvas_c6_long` | Confirma con seis barras |
| Original, varios días | `darvas_252d_c3` (principal) | Máximo de un año |
| | `darvas_252d_c3_vol` | Exige volumen mayor que la media de 50 días |
| | `darvas_63d_c3` | Máximo de tres meses |
| | `darvas_52w_c3` | Cajas de semanas en lugar de días |

La versión intradía cierra todo al final del día y usa los límites de riesgo comunes. La original
mantiene la posición durante la noche, sin límites de pérdida aparte del suelo de la caja.

## Resultados

SPY y QQQ, barras de 5 minutos de Alpaca, hasta el 28 de octubre de 2025, netos de costos y
reinvirtiendo las ganancias. El periodo reservado (desde el 29 de octubre de 2025) no se ha leído.

### Intradía, desde el 4 de enero de 2016 (2.469 sesiones)

| Estrategia | SPY anual | SPY caída máx. | SPY aciertos | QQQ anual | QQQ caída máx. | QQQ aciertos |
|---|---|---|---|---|---|---|
| Darvas principal | −0,1 % | 14,1 % | 46 % de 600 | 1,6 % | 9,4 % | 47 % de 616 |
| Darvas con volumen | 0,5 % | 4,4 % | 48 % de 349 | 1,2 % | 5,0 % | 47 % de 349 |
| Darvas compra y corto * | −1,9 % | 20,2 % | 39 % de 473 | −2,2 % | 19,6 % | 38 % de 448 |
| Darvas con seis barras | −0,9 % | 18,7 % | 47 % de 452 | 1,0 % | 8,4 % | 50 % de 466 |
| Momentum (zona de ruido, VWAP) | 2,1 % | 13,7 % | 36 % de 2.159 | 6,5 % | 12,8 % | 38 % de 2.073 |
| Comprar y mantener | 13,4 % | 34,2 % | | 19,6 % | 35,6 % | |

\* Se detuvo en 2020 al alcanzar el límite de caída del 20 %. Sin ese límite, solo como comprobación,
el total es −25,7 % en SPY y −5,4 % en QQQ.

Los costos se llevan buena parte: la principal en QQQ gana en total un 32,4 % sin costos, un 16,8 %
con los estimados, un 2,6 % con el doble y pierde un 18,4 % con el triple.

### Original, desde el 4 de enero de 2017 (2.217 sesiones)

El primer año solo sirve para conocer el máximo anual. "Misma exposición" es tener siempre invertida
la fracción media que usó la regla, sin decidir nada.

| Variante | SPY anual | SPY misma exposición | SPY caída máx. | QQQ anual | QQQ misma exposición | QQQ caída máx. |
|---|---|---|---|---|---|---|
| Máximo de un año (principal) | 2,6 % | 3,6 % | 13,3 % | 4,0 % | 6,1 % | 17,6 % |
| Con volumen | 1,9 % | 2,5 % | 11,2 % | 1,8 % | 3,1 % | 13,1 % |
| Máximo de tres meses | 2,1 % | 4,4 % | 13,3 % | 3,9 % | 6,9 % | 18,7 % |
| Cajas semanales | −1,8 % | 6,3 % | 36,4 % | −2,0 % | 7,6 % | 33,5 % |
| Comprar y mantener | 13,5 % | | 34,2 % | 20,8 % | | 35,6 % |

La principal acertó 9 de 14 operaciones en SPY y 8 de 13 en QQQ, invertida el 26 % y el 28 % del
tiempo. Ninguna variante rinde más que su misma exposición sin señales.

## Conclusión: descartada

El validador (`docs/validacion.md`, PR 3) descarta las dos versiones, que fallan las tres pruebas:

| Versión | SPA de Hansen (p < 0,05) | Sharpe deflactado (> 0,95) | Walk-forward, IC 90 % (> 0) |
|---|---|---|---|
| Intradía | 0,246 | 0,175 | 0,20 [−0,21; 0,63] |
| Original, como exceso sobre la misma exposición | 1,000 | 0,010 | −0,56 [−1,10; 0,01] |

Se declaran 66 intentos: 50 anteriores (20 de momentum, 32 de régimen, 2 repetidos) y estos 16. Con
solo 8 intentos por versión el veredicto es el mismo.

## Límites

- Darvas elegía acciones en crecimiento con volumen inusual. SPY y QQQ son cestas: esta prueba no
  dice cómo funciona la regla sobre acciones sueltas, que exigiría datos sin sesgo de supervivencia.
- La versión original hace de 4 a 17 operaciones por variante. Son pocas para medir una ventaja
  pequeña.
- No se incluyen dividendos ni intereses del efectivo. La regla pasa gran parte del tiempo en
  efectivo, así que los intereses la mejorarían; también a la misma exposición.

## Reproducir

```bash
python -m cuantitative_trading.backtest.darvas \
    --bars /mnt/project-files/data/bars/alpaca/5m --out results/darvas-5m
```
