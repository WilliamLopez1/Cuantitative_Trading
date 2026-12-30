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
