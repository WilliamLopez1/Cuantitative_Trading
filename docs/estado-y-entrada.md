# Primero el estado, después la entrada; y divergencias

Idea de William: determinar si el mercado está en tendencia o lateral y elegir la entrada según eso, porque no
todos los indicadores sirven para todo. Además, probar las divergencias.

## Qué es nuevo respecto a `indicadores.md`

Allí el estado salía de las mismas barras que la señal y la pareja estado e indicador estaba fijada a mano. Aquí
el estado se mira en un plazo mayor, la pareja se **aprende con años pasados y se mide en el año siguiente**, y se
añaden las divergencias. Contaminación conocida: ya se vio que el cruce de medias con ADX de 15 minutos gana sobre
todo en lateral, no en tendencia.

## Plan, fijado antes de ver resultados

Barras de 15 minutos, mismos datos, costos, stop de 2 ATR y cierre diario que en `indicadores.md`. El periodo
reservado no se lee.

**Estado:** ADX(14) en barras de 60 minutos ya cerradas. De 25 o más, tendencia, alcista o bajista según la media
exponencial de 20 respecto a la de 50. Menor que 20, lateral. Entre ambos, indefinido.

### 1. ¿Dura el estado lo suficiente? (no es una estrategia)

Con cuatro detectores (ADX de 60 y de 15 minutos, Choppiness de 14 con 38,2 y 61,8, y eficiencia de Kaufman de 20
con 0,4 y 0,2), en SPY, QQQ y los 31 ETF:

- **Persistencia:** probabilidad de seguir en el mismo estado una y dos horas después.
- **Tendencia futura:** eficiencia de las dos horas siguientes tras tendencia menos la de tras lateral.
- **Ganancia al seguirla:** rendimiento de las dos horas siguientes a favor de la tendencia detectada.

Se comparan con 20 mercados barajados: cada barra se cambia por la misma hora de otro día, lo que borra cualquier
tendencia real.

### 2. Divergencias

Como el indicador de divergencias de TradingView: un pivote del oscilador es el extremo de 5 barras a cada lado, y
se compara con el pivote anterior, a entre 5 y 60 barras. Alcista: el precio marca un mínimo más bajo y el
oscilador uno más alto. Bajista: al revés. Osciladores: RSI(14) y línea del MACD(12, 26).

**El pivote se conoce 5 barras después.** TradingView lo dibuja en su sitio, hacia atrás. Se opera con ese retraso, y
como información se mide también la entrada imposible en el pivote. Salida: divergencia contraria, stop o fin del día.

### 3. Reglas que cuentan como intentos

| Regla | Qué hace |
|---|---|
| `aprendida` (**principal**) | Cada enero elige, para cada contexto, el indicador con mejor t neta en los años anteriores de SPY y QQQ juntos; si ninguna llega a t = 1 con 50 operaciones, no opera ese contexto. Opera desde 2019 |
| `medias_en_tendencia` | Cruce de 9 y 21 solo a favor de la tendencia de 60 minutos |
| `rsi_en_lateral` | RSI solo en lateral |
| `div_rsi`, `div_macd` | Divergencias, en cualquier estado |

Contextos: señal a favor de la tendencia, en contra, en lateral y en indefinido. Candidatos: `medias`, `macd`,
`rsi`, `estocastico`, `bollinger`, `div_rsi`, `div_macd`.

5 reglas × SPY y QQQ = 10, más las divergencias en 5 minutos, 4: **14 intentos**, 263 + 14 = **277**.

**Criterio:** el validador del proyecto. Además, `aprendida` debe superar al cruce de medias solo en las mismas
fechas, desde 2019, con intervalo del 95 % de la diferencia sobre cero. Las divergencias se repiten en los otros
29 ETF.

El plan se subió en el commit `1c55364`, antes de la primera ejecución, y no se cambió nada después.

## Resultados: 2016 a 2025-10-28

### 1. El estado dura, pero no anticipa

| Detector, QQQ | Sigue en tendencia a la hora | A las 2 horas | Lo mismo en mercados barajados, 2 horas | Seguir la tendencia 2 horas |
|---|---|---|---|---|
| ADX 60 min | 95 % | 91 % | 91 % | 0,010 % |
| ADX 15 min | 85 % | 73 % | 74 % | 0,008 % |
| Choppiness | 52 % | 29 % | 35 % | 0,017 % |
| Eficiencia | 62 % | 46 % | 44 % | 0,021 % |

- **Hay tiempo de sobra para operar**, pero el estado dura igual en un mercado barajado, donde no hay tendencias que
  seguir. La duración viene de cómo se calcula el indicador, que mira muchas barras pasadas.
- **Tras "tendencia" el mercado no va más recto que tras "lateral".** La diferencia de eficiencia en las dos horas
  siguientes queda entre −0,017 y 0,006 en SPY y QQQ, y en los 31 ETF es cero o ligeramente negativa.
- Seguir la tendencia detectada da antes de costos, en QQQ, menos que el costo de operar, unos 0,017 %, salvo con la
  eficiencia, que apenas lo pasa; y está dentro de lo que dan los mercados barajados.

### 2. Divergencias

| SPY y QQQ, 15 minutos, dos horas después | Acierto | Rendimiento medio antes de costos |
|---|---|---|
| RSI, en el pivote (imposible) | 77 % | 0,270 % |
| RSI, al confirmarse | 50 % | 0,023 % (t 1,4) |
| MACD, en el pivote (imposible) | 76 % | 0,273 % |
| MACD, al confirmarse | 50 % | 0,025 % (t 1,6) |

En los 31 ETF pasa lo mismo: 76 % y 77 % en el pivote, 50 % al confirmarse, con 0,011 % de media. El acierto que se
ve en el gráfico nace de colocar la señal en un mínimo que solo se conoce después.

### 3. Reglas, netas de costos

| Regla | QQQ anual | Sharpe | SPY anual | Sharpe |
|---|---|---|---|---|
| `aprendida` (principal), desde 2019 | 5,6 % | 0,65 | 5,4 % | 0,79 |
| Referencia: `medias` sola, desde 2019 | 14,1 % | | 9,2 % | |
| `medias_en_tendencia` | 2,8 % | 0,63 | 1,5 % | 0,45 |
| `rsi_en_lateral` | 0,3 % | 0,10 | −1,8 % | −0,61 |
| `div_rsi` 15 min; 5 min | 2,6 %; −5,5 % | 0,42; −0,64 | 1,1 %; −5,8 % | 0,22; −0,88 |
| `div_macd` 15 min; 5 min | 2,5 %; −3,0 % | 0,46; −0,38 | −2,3 %; −1,7 % | −0,58; −0,26 |

- **`aprendida` no supera a usar siempre las medias.** En QQQ es peor de forma demostrable (diferencia diaria entre
  −0,06 % y −0,01 %); en SPY no se distingue. De sus 22 elecciones, 13 fueron las medias.
- **`medias_en_tendencia`** gana más por operación (QQQ 0,070 % frente a 0,046 %; SPY 0,039 % frente a 0,027 %), pero
  descarta cuatro de cada cinco operaciones y gana mucho menos al año.
- **Indicador por contexto:** de 28 combinaciones, la única que resiste la corrección es negativa, el estocástico en
  lateral. El RSI en lateral, la pareja de manual, pierde. Las medias son positivas en los cuatro contextos.
- `div_rsi` a favor de la tendencia da 0,18 % por operación, con 179 operaciones y p corregido de 0,19. En los 29 ETF
  restantes no destaca. No se sigue: elegirla ahora sería escogerla por haberla visto.
- **Repetición de las divergencias en los otros 29 ETF:** netas ganan en 5 (15 minutos) y en 2 o 3 (5 minutos).

**Validador, 277 intentos: descartadas.** SPA p = 0,13; Sharpe deflactado 0,20; walk-forward 0,20 [−0,32; 0,68]. El
periodo reservado sigue sin abrirse. **Intentos: 277.** El cruce de medias de 9 y 21 en 15 minutos, sin filtro, sigue
siendo la única candidata, no aprobada.

## Reproducir

```bash
python -m cuantitative_trading.backtest.context --bars /mnt/project-files/data/bars/alpaca/5m \
    --others /mnt/project-files/data/bars/alpaca/5m_ajustado --out results/estado-y-entrada
```

## Gráfico del último año

El 2026-12-29 William pidió ver los estados en QQQ con velas de 5 minutos, del 2025-12-30 al 2026-12-29. Muestra solo
precio, estado, ADX, medias y nivel de agitación. **Los precios y estados de ese tramo del periodo reservado ya se
han visto**; no se ha calculado en él ninguna señal, acierto ni ganancia. `slow_view()` da los valores de cada vela.
