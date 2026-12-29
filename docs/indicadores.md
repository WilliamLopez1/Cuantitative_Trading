# Indicadores clásicos dentro del día: sobrecompra, sobreventa y medias móviles

## Qué es nuevo

Ya se habían probado la desviación respecto a la media de la sesión con un detector de razón de varianzas
(`regimen.md`), el retroceso a la media de 20 (`velez-tradingview.md`), VWAP y momentum (`backtest.md`), y RSI
de 4 y bandas en barras de 65 minutos y diarias dentro de una cartera (`horas.md`, `equipo.md`). Aquí son nuevos:
el estocástico, el MACD, el cruce de medias, el ADX como detector de estado, y el RSI y las bandas de Bollinger
en barras de 5 y 15 minutos con largos y cortos.

## Plan, fijado antes de ver resultados

Números de manual, sin ajustar ninguno. Los indicadores se calculan seguidos de un día al siguiente, como en
TradingView. Se decide con la barra cerrada y se opera en la apertura de la siguiente. Sin entradas en la última
media hora y sin dormir con posición.

**Estado del mercado:** con ADX(14) de 25 o más hay tendencia, alcista si la media exponencial de 20 está sobre
la de 50 y bajista si está debajo. Con ADX menor que 20, lateral. Entre 20 y 25, indefinido.

| Regla | Largo | Corto | Salida |
|---|---|---|---|
| `medias` | EMA 9 cruza sobre EMA 21 | Cruza debajo | Cruce contrario |
| `macd` | MACD(12, 26) cruza sobre su señal de 9 | Cruza debajo | Cruce contrario |
| `rsi` | RSI(14) vuelve a subir de 30 | Vuelve a bajar de 70 | RSI llega a 50 |
| `estocastico` | %K(14, 3) cruza sobre %D(3) por debajo de 20 | Cruza debajo por encima de 80 | %K llega a 50 |
| `bollinger` | El cierre vuelve a entrar por la banda inferior (20, 2) | Por la superior | Media de 20 |
| `combinada` (**principal**) | Alcista y EMA 9 sobre EMA 21, al empezar a coincidir o al abrir el día. Lateral: señal de `rsi` | Bajista y EMA 9 debajo. Lateral: `rsi` | Cruce contrario de las medias (o RSI en 50 si entró por `rsi`), o que el estado pase al contrario |

Todas llevan un stop a 2 veces el ATR(14) de la entrada. Todo el capital, sin apalancar, sin comisión, con medio
centavo de spread, 0,5 puntos básicos de deslizamiento por orden y tasas de venta.

**Intentos:** 6 reglas × 2 plazos (5 y 15 minutos) × SPY y QQQ = 24. Con los 225 anteriores, **249**. Largos y
cortos se muestran por separado como información; elegir solo un lado contaría como intento nuevo.

**Criterio:** validador del proyecto (SPA, Sharpe deflactado y walk-forward). Una regla que gane, neta, en SPY y
QQQ a la vez con el mismo plazo se repite sin cambios en los otros 29 ETF.

**Estudio de señales** (no es una estrategia): rendimiento en la dirección de la señal a 30 y 60 minutos, por
estado, menos el habitual a esa hora, en los 31 ETF y en SPY y QQQ. Error agrupado por día y corrección de Holm
por todas las celdas.

Datos: Alpaca, 5 minutos, del 2016-01-04 al 2025-10-28. El periodo reservado no se lee.
