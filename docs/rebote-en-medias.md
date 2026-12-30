# Rebotes en medias móviles a favor de la tendencia

Idea de William: comprar cuando el precio vuelve a la media y rebota en tendencia alcista, y al revés en bajista.

## Qué es nuevo

El retroceso de Vélez (`velez-tradingview.md`) usaba velas de 5 minutos, su media de 20, entrada por ruptura y hasta
4 veces el capital. Aquí las medias y la tendencia son las de una hora, las del gráfico de William, con barras de 15
minutos, sin apalancar, y se comprueba si la media hace algo que no haga cualquier otro nivel cercano.

## Plan, fijado antes de ver resultados

Mismos datos (2016 a 2025-10-28), costos, stop de 2 ATR y cierre diario que en `indicadores.md`. El tramo reservado
no se lee.

- **Tendencia:** la de `estado-y-entrada.md`, ADX(14) de 60 minutos de 25 o más y EMA 20 respecto a EMA 50.
- **Compra**, en tendencia alcista: la barra anterior cerró sobre la media, esta la toca o la cruza por abajo, y
  cierra otra vez sobre ella y por encima de su apertura. Se entra en la apertura siguiente. **Venta:** al revés.
- La media y la tendencia son las conocidas antes de empezar la barra del toque.
- **Salida:** un cierre al otro lado de la media, el stop o el fin del día.

| Regla | Media de una hora |
|---|---|
| `rebote_20` (**principal**) | EMA 20 |
| `rebote_50` | EMA 50 |

2 reglas × SPY y QQQ = **4 intentos**, 277 + 4 = **281**.

**Criterio:** el validador del proyecto, y superar al cruce de medias de 9 y 21 solo. Se repite en los otros 29 ETF.

**¿Atrae la media el rebote?** (no es una estrategia) La misma señal en niveles paralelos, desplazados de −1,5 a 1,5
ATR de una hora respecto a cada media. Si la media es especial, en el desplazamiento cero el precio debe respetar más
el nivel (cerrar de vuelta tras tocarlo) y rendir más en las dos horas siguientes que en sus vecinos. Rendimientos
menos el habitual a esa hora, con error agrupado por día; se compara el cero con la media de los demás niveles.

El plan se subió en el commit `ced9312`, antes de la primera ejecución, y no se cambió nada después.

## Resultados: 2016 a 2025-10-28, netos de costos

| | QQQ `rebote_20` | QQQ `rebote_50` | SPY `rebote_20` | SPY `rebote_50` |
|---|---|---|---|---|
| Anual | 1,1 % | 0,3 % | −0,9 % | 1,0 % |
| Sharpe [95 %] | 0,36 [−0,30; 0,88] | 0,15 [−0,57; 0,68] | −0,44 [−1,21; 0,20] | 0,59 [0,01; 1,03] |
| Peor caída | 3,8 % | 11,0 % | 9,4 % | 2,2 % |
| Operaciones al año | 23 | 12 | 23 | 9 |
| Acierto; necesario | 33 %; 28 % | 32 %; 29 % | 28 %; 33 % | 37 %; 23 % |
| Ganancia; pérdida media | 0,71 %; 0,28 % | 0,74 %; 0,31 % | 0,43 %; 0,22 % | 0,66 %; 0,20 % |

El cruce de medias de 9 y 21 solo ganó un 10,3 % en QQQ y un 6,2 % en SPY en las mismas fechas.

- **Ninguna regla gana de forma clara en los dos mercados.** `rebote_50` es positiva en ambos, pero en SPY son unas
  87 operaciones en casi diez años y en QQQ apenas gana.
- **En los otros 29 ETF** cada regla gana en 7, y la media por operación es −0,028 % y −0,035 % después de costos.
- **La media no atrae el rebote.** En los 31 ETF, el 19,6 % de los toques rebota en la media de 20 y el 20,1 % en los
  niveles paralelos; en la de 50, 19,6 % en ambos. Lo que rinde después tampoco se distingue (t de 0,3 y −0,7). En SPY
  y QQQ ocurre lo mismo.

**Validador, 281 intentos: descartadas.** SPA p = 0,12; Sharpe deflactado 0,09; walk-forward 0,46 [−0,10; 0,88]. El
periodo reservado no se ha usado. **Intentos: 281.**

## Reproducir

```bash
python -m cuantitative_trading.backtest.bounce --bars /mnt/project-files/data/bars/alpaca/5m \
    --others /mnt/project-files/data/bars/alpaca/5m_ajustado --out results/rebote-en-medias
```
