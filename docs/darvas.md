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
