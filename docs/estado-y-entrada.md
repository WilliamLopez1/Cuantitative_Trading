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
