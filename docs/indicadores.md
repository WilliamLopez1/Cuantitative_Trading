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

El plan se subió en el commit `880a82e`, antes de la primera ejecución. Después solo se corrigió un fallo: el
estado quedaba vacío en las primeras barras, sin historia para la media de 50.

## Resultados: 2016 a 2025-10-28, netos de costos

| Regla | QQQ 5 min | SPY 5 min | QQQ 15 min | SPY 15 min |
|---|---|---|---|---|
| `combinada` (principal) | 3,1 % | −4,6 % | −2,1 % | −4,4 % |
| `medias` | −7,3 % | −5,3 % | **10,3 %** | **6,2 %** |
| `macd` | −20,5 % | −17,3 % | −0,4 % | 0,8 % |
| `rsi` | −10,2 % | −8,1 % | −3,9 % | −4,7 % |
| `estocastico` | −18,5 % | −17,4 % | −13,5 % | −9,2 % |
| `bollinger` | −13,5 % | −15,3 % | −6,9 % | −7,3 % |

**Sobrecompra y sobreventa: descartadas.** Pierden en los ocho casos cada una de las tres, y casi siempre también
sin costos. En el estudio de señales, ninguna de las 40 combinaciones de señal, estado y plazo se distingue de cero
tras corregir por su número, ni en SPY y QQQ ni en los 31 ETF. Separar por alcista, bajista o lateral no las arregla.

**`medias` en 15 minutos** es la única que gana en SPY y QQQ a la vez:

| | QQQ | SPY |
|---|---|---|
| Anual neto (sin costos) | 10,3 % (14,6 %) | 6,2 % (10,2 %) |
| Sharpe [95 %] | 0,98 [0,42; 1,53] | 0,83 [0,19; 1,45] |
| Peor caída | 10,8 % | 17,2 % |
| Operaciones al año; duración mediana | 228; 135 min | 239; 135 min |
| Acierto; necesario para empatar | 42,8 %; 38,2 % | 40,9 %; 37,2 % |
| Ganancia media; pérdida media | 0,61 %; 0,38 % | 0,46 %; 0,27 % |
| Neto por operación, largos; cortos | 0,052 %; 0,039 % | 0,034 %; 0,019 % |
| Con el doble; triple de costos | 6,2 %; 2,3 % | 2,5 %; −1,2 % |
| Una barra más tarde | 7,4 % | 5,1 % |

- **Repetición en los otros 29 ETF:** antes de costos gana en 27, con 0,028 % por operación y t = 5,1 con error
  agrupado por día. El efecto parece real. Después de costos solo ganan 8, y la media es −0,010 %: en la mayoría
  de los mercados el costo es mayor que la ventaja. Los que ganan son sobre todo índices y tecnología.
- **Depende de los años agitados:** 2020 y 2022 dan cerca del 70 % de la suma de QQQ y casi toda la de SPY.
- **Depende de pocas operaciones:** sin las 20 mejores, QQQ gana 0,013 % por operación y SPY 0,003 %.
- **Vecinos en 15 minutos:** 12 y 26, 8,9 % en QQQ y 6,3 % en SPY; 7 y 17, 8,8 % y 2,6 %; 5 y 13, 1,1 % y 3,1 %.
  Con 9 y 21 en 10 minutos, 5,3 % y 1,3 %; en 30, 7,5 % y 4,2 %. Todos ganan. No se cambia la regla por esto.
- Correlación diaria con momentum VWAP: 0,37 en QQQ y 0,32 en SPY. No es la misma señal, pero ambas siguen
  tendencias del día.

### Validador, con 249 intentos

| Prueba | Resultado | Criterio | ¿Pasa? |
|---|---|---|---|
| SPA de Hansen | p = 0,008 | < 0,05 | Sí |
| Sharpe deflactado | 0,590 | > 0,95 | No |
| Sharpe en walk-forward, IC 90 % | 0,56 [0,04; 1,08] | > 0 | Sí |

**Veredicto: no aprobada.** Pasa dos de las tres pruebas. El periodo reservado sigue sin abrirse.

### Con 1000 USD

Cuenta de efectivo, solo la primera señal del día para no usar dinero sin liquidar, y cortos comprando el ETF
inverso con un costo supuesto de 0,025 % por orden. No se usaron precios de PSQ ni de SH: se supone que copian el
movimiento contrario.

| | Anual | Sharpe [95 %] | Peor caída | Acierto | Ganancia; pérdida media |
|---|---|---|---|---|---|
| QQQ y PSQ | 7,2 % | 0,78 [0,20; 1,33] | 16,3 % | 43,8 % | 6,70; 4,30 USD |
| SPY y SH | 1,0 % | 0,17 [−0,45; 0,77] | 20,0 % | 40,2 % | 5,00; 3,20 USD |

QQQ comprado y mantenido ganó un 19,6 % anual, con caída del 35,6 %.

**Intentos:** 24 fijados, 12 vecinos y retrasos, y 2 casos con 1000 USD añadidos después: 225 + 38 = **263**. Con
263 el Sharpe deflactado sería aún algo menor.

## Reproducir

```bash
python -m cuantitative_trading.backtest.indicators --bars /mnt/project-files/data/bars/alpaca/5m \
    --others /mnt/project-files/data/bars/alpaca/5m_ajustado --out results/indicadores
```
