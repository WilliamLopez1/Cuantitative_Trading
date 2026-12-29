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

Cinco por símbolo, en QQQ (donde lo vio William) y SPY. Con los 154 intentos anteriores son **164**.

| Caso | Qué cambia |
|---|---|
| `script` (principal) | Nada: compras y ventas, 25 000 USD, hasta 4 veces el capital |
| `script_sin_apalancar` | Máximo 1 vez el capital |
| `solo_apertura`, `solo_retroceso` | Una sola de las dos entradas |
| `posible_con_1000` | 1000 USD, solo compras, sin apalancar, fracciones y sin comisión |

`script_tradingview` repite el principal como lo calcula TradingView. Es una comparación, no otra
estrategia: recorre velas de 5 minutos con [su supuesto](https://www.tradingview.com/pine-script-docs/concepts/strategies/)
sobre el orden de los precios, y paga los costos del script (0,0045 USD por acción y 1 centavo de
deslizamiento). Los demás casos ejecutan las mismas órdenes minuto a minuto y pagan medio centavo de
spread, 0,5 puntos básicos de deslizamiento y las tasas de venta.
