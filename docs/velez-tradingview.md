# Script de TradingView "Velez · apertura y tendencia (5 min)"

Reglas del script de William, sin cambiar ningún número. No es momentum: combina una ruptura en la
apertura con un retroceso a favor de la tendencia.

| Parte | Regla |
|---|---|
| Apertura (9:30 a 10:00) | Vela elefante a favor de la media de 200: rango de 2 veces el promedio de 20 velas, cuerpo del 70 % y cierre en el 25 % extremo. Una al día |
| Retroceso (10:00 a 15:30) | Media de 20 sobre la de 200 y subiendo; tres o más máximos seguidos más bajos que tocan la media de 20. Al revés para ventas |
| Entrada | Orden stop 1 centavo más allá de la vela; vale una vela |
| Stop | Otro extremo de la elefante, o el mínimo del retroceso |
| Salida | Al ganar una vez el riesgo (1R), stop a la entrada; después, cierre al otro lado de la media de 20, o fin del día |
| Tamaño | Riesgo del 1 % del capital, hasta 4 veces el capital, tres operaciones al día |

## Casos, fijados antes de ver resultados

Cinco por símbolo, en QQQ (donde lo vio William) y SPY. Después de verlos se añadió `apertura_con_1000`.
Con los 154 intentos anteriores son **166**.

| Caso | Qué cambia |
|---|---|
| `script` (principal) | Nada: compras y ventas, 25 000 USD, hasta 4 veces el capital |
| `script_sin_apalancar` | Máximo 1 vez el capital |
| `solo_apertura`, `solo_retroceso` | Una sola de las dos entradas |
| `posible_con_1000` | 1000 USD, solo compras, sin apalancar, fracciones y sin comisión |
| `apertura_con_1000` (añadido después) | Igual, solo con la entrada de apertura |

`script_tradingview` repite el principal como lo calcula TradingView. Es una comparación, no otra
estrategia: recorre velas de 5 minutos con [su supuesto](https://www.tradingview.com/pine-script-docs/concepts/strategies/)
sobre el orden de los precios, y paga los costos del script (0,0045 USD por acción y 1 centavo de
deslizamiento). Los demás casos ejecutan las mismas órdenes minuto a minuto y pagan medio centavo de
spread, 0,5 puntos básicos de deslizamiento y las tasas de venta.

## Resultados

Del 4 de enero de 2016 al 28 de octubre de 2025, netos de costos y reinvirtiendo. El periodo reservado no
se ha leído. "R" es lo que arriesga cada operación.

| QQQ | Anual | Sin costos | Caída máx. | Operaciones | Aciertos | Ganancia media | Pérdida media |
|---|---|---|---|---|---|---|---|
| `script` | −7,0 % | 19,7 % | 62,8 % | 3.357 | 30,6 % | 1,70 R | 0,91 R |
| `script_tradingview` | 0,9 % | 18,5 % | 47,7 % | 3.359 | 31,5 % | 1,68 R | 0,85 R |
| `script_sin_apalancar` | −1,5 % | 5,3 % | 26,7 % | 3.357 | 30,6 % | 1,70 R | 0,91 R |
| `solo_apertura` | 10,0 % | 14,2 % | 13,4 % | 653 | 40,0 % | 1,65 R | 0,83 R |
| `solo_retroceso` | −16,0 % | 5,2 % | 83,4 % | 2.859 | 28,2 % | 1,74 R | 0,93 R |
| `posible_con_1000` | −0,8 % | 2,3 % | 20,3 % | 1.951 | 31,0 % | 1,66 R | 0,90 R |
| `apertura_con_1000` | 1,6 % | 2,1 % | 5,3 % | 355 | 41,4 % | 1,65 R | 0,82 R |
| Comprar y mantener | 19,6 % | | 35,6 % | | | | |

En SPY pierden todos: `script` un 22,4 % anual, `solo_apertura` un 2,4 % y `apertura_con_1000` un 0,1 %.

### Por qué se ve bien en TradingView

- **Se ve poco tiempo.** El plan básico muestra [unas 5.000 velas](https://www.tradingview.com/support/solutions/43000480679),
  cerca de 64 sesiones de 5 minutos. En ventanas de ese largo, `script_tradingview` en QQQ da entre −22 % y
  +31 %, y es positivo en el 47 % de ellas.
- **La racha reciente es buena.** Del 29 de octubre al 24 de diciembre de 2026, fechas ya vistas en el
  proyecto, da +17,5 % en 40 sesiones mientras QQQ bajó un 5,0 %. La parte de apertura pierde un 0,5 %.
- **Los costos se multiplican por el apalancamiento.** Con 0,5 puntos básicos por orden el script pierde un
  7,0 % anual; sin ese deslizamiento gana un 5,1 %, y con 1 punto pierde un 17,4 %. El deslizamiento es una
  estimación, no una medida.

### La apertura en QQQ

Es lo mejor de esta prueba, pero no se da por buena:

- Aguanta peores costos: 8,2 % anual con 1 punto básico por orden y 4,5 % con 2.
- Usa hasta 4 veces el capital y ventas en corto. Con 1000 USD y sin eso queda en 1,6 % anual.
- Las 20 mejores de 653 operaciones suman más que toda la ganancia.
- De 2016 a 2021 ganó todos los años; de 2022 a 2025: −0,1 %, −7,1 %, 11,7 % y 3,8 %.
- La misma regla pierde en SPY.

## Conclusión: script descartado; apertura sin demostrar

| Prueba (mejor caso: `solo_apertura` en QQQ) | Resultado | Criterio | ¿Pasa? |
|---|---|---|---|
| SPA de Hansen | p = 0,014 | < 0,05 | Sí |
| Sharpe deflactado por 166 intentos | 0,550 | > 0,95 | No |
| Sharpe en walk-forward, IC 90 % | 0,71 [0,19; 1,21] | > 0 | Sí |

## Reproducir

```bash
python -m cuantitative_trading.backtest.velez_script \
    --bars /mnt/project-files/data/bars/alpaca/1m --out results/velez-tradingview
```
