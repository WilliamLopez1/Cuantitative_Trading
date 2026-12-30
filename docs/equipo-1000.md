# Equipo de sistemas para 1000 USD

El [equipo diario de futuros](equipo.md) pide cientos de miles de dólares, y sus versiones en ETF no demostraron
ventaja. Aquí se cambia el planteamiento: pocos sistemas, con lógicas distintas, que se reparten bien 1000 USD en
una cuenta de efectivo. Se juzga el conjunto, no cada regla.

## Plan, fijado antes de ver resultados

### El equipo

| Bolsillo | Sistema | Qué hace | Origen |
|---|---|---|---|
| 1 | **Rotación** | Cada fin de mes compra los 4 mercados más fuertes entre 28 (9 sectores, 17 países, oro y bonos largos), un cuarto cada uno. Fuerza: media de la ganancia sobre el efectivo a 3, 6 y 12 meses. Si es negativa, ese hueco queda en efectivo | **Nuevo** |
| 2 | Rebote | Compra sectores tras tres caídas en tendencia alcista, un noveno cada uno | [rebote.md](rebote.md) |
| 2 | Momentum | Compra QQQ dentro del día con la zona de ruido y VWAP, una entrada | [capital-1000.md](capital-1000.md) |
| 2 | Cruce 9/21 | QQQ, o su inverso PSQ, con las medias de 9 y 21 en 15 minutos, primera señal del día | `docs/indicadores.md`, PR 10 |

### Cómo caben en 1000 USD

- **Solo compras**, con fracciones, sin comisión y sin deuda. Las bajadas se juegan con un ETF inverso.
- **Dinero liquidado:** el rebote tiene preferencia en su bolsillo. Lo que no ocupa se reparte a medias entre los
  dos sistemas de dentro del día. Lo que vende por la mañana no se vuelve a usar hasta el día siguiente.
- **Riesgo igualado:** cada enero, cada bolsillo pesa lo contrario de su volatilidad pasada.
- **Stop siempre:** dos veces el movimiento de un mes en la rotación, cuatro veces el de un día en el rebote y los
  propios de cada regla dentro del día.
- **Apagado:** un sistema se para hasta enero si sus últimas 30 operaciones son peores que el 1 % de los sorteos de
  su pasado. Necesita 60 operaciones previas. En enero se vuelve a juzgar.

### Qué viene de Scherman y qué es nuestro

De él: el equipo de lógicas y plazos distintos, igualar el riesgo, el stop, la vigilancia de 30 operaciones y la
regla de tres caídas (que dice no usar). Nuestro: la rotación, las dos reglas de QQQ, los bolsillos y los umbrales.
Con cuatro sistemas esto es una versión pequeña de su idea, no una copia de sus cerca de 200.

### Datos y costos

Diarios de Yahoo ajustados por dividendos, desde 1998; antes de existir GLD y TLT, el futuro del oro y el fondo
VUSTX. QQQ en barras de 5 minutos de Alpaca desde 2016. Todo es ganancia **sobre el efectivo** y termina el
2025-10-28. El periodo reservado no se lee. Costo por lado: 2,5 puntos básicos, 5,5 en países; los de dentro del día,
los de sus documentos. El costo de PSQ es supuesto. Los 17 países son los que siguen cotizando.

### El problema de juntar piezas que ya fueron bien

El rebote, el momentum y el cruce se eligieron porque ganaron en estos mismos años. Sumarlos **hereda ese sesgo**, y
ninguna prueba sobre los mismos datos lo elimina. Se trata así:

- La rotación nunca se ha mirado en el proyecto. Se prueba aparte desde 2001 contra 1000 rotaciones al azar, que
  tienen el mismo número de mercados y las mismas reglas.
- El Sharpe deflactado cuenta todos los intentos: 281 anteriores, el equipo y la rotación sola. Total, **283**.
- Aunque pase todo, lo más que puede ser es candidata, hasta medirla con datos nuevos.

### Criterio

El exceso resta la misma exposición media a los mercados de cada sistema. El equipo se mide de 2017 a octubre de 2025.
Es **candidato** si cumple todo:

1. Intervalo del 95 % del Sharpe del exceso sobre cero.
2. La rotación gana al azar con p < 0,05 desde 2001.
3. Exceso positivo en las dos mitades (hasta mayo de 2021 y después).
4. Exceso positivo con el doble de costos, y con un día de retraso en los sistemas de varios días.
5. Sin el sistema que más aporta, el Sharpe del exceso conserva al menos la mitad.

**Aprobado para dinero ficticio con prioridad** si además pasa el validador con 283 intentos. En otro caso,
**descartado**. Se informa de las mezclas para caídas del 10, 15, 20 y 30 %, que no cambian el veredicto.

El plan de arriba se subió en el commit `8923d2c`, antes de la primera ejecución.

## Resultados, sobre el efectivo y después de costos

| Serie | Anual | Sharpe [95 %] | Peor caída | Sharpe del exceso [95 %] |
|---|---|---|---|---|
| **`equipo_1000`**, desde 2017 | 5,5 % | 0,87 [0,23; 1,54] | 8,6 % | 0,48 [−0,14; 1,09] |
| Rotación sola, desde 2017 | 7,1 % | 0,54 | 28,2 % | −0,02 |
| Rotación sola, desde 2001 | 6,9 % | 0,51 | 28,2 % | 0,03 [−0,34; 0,40] |
| QQQ comprado, desde 2017 | 18,9 % | 0,87 | 36,3 % | |

| Criterio | Resultado | ¿Cumple? |
|---|---|---|
| 1. Exceso con intervalo sobre cero | Desde −0,14 | **No** |
| 2. Rotación contra 1000 al azar | p = 0,071 | **No** |
| 3. Dos mitades | 0,74 y 0,20 | Sí |
| 4. Doble de costos; un día tarde | 0,03; 0,58 | Sí, el primero por muy poco |
| 5. Sin rotación, el sistema que más dinero aporta | 0,62 | Sí |
| Validador con 283 intentos | SPA p = 0,115; Sharpe deflactado 0,07 | **No** |

**Veredicto: DESCARTADO.**

- **La mezcla funciona como mezcla.** Los sistemas casi no se parecen (correlaciones entre −0,02 y 0,08, salvo 0,40
  entre rebote y rotación) y la peor caída es la cuarta parte de la de QQQ.
- **Lo que falta es ventaja en las piezas.** La rotación gana lo mismo que tener los 28 mercados comprados. El rebote
  no aporta nada desde 2017 y pasó 746 sesiones apagado.
- **La parte que supera al mercado viene del cruce 9/21.** Sin él, el Sharpe del exceso baja de 0,48 a 0,05. Es
  justo la pieza elegida después de ver estos años, la más expuesta al sesgo heredado.
- Con 283 intentos, probar más variantes sobre 2016 a 2025 ya no puede convencer casi de nada. La evidencia nueva
  tiene que venir de datos nuevos.

Límites de caída (con la ganancia pasada recortada a la mitad): 10 %, 35 % equipo y el resto en efectivo; 15 %, 55 %;
20 %, 75 %; 30 %, 85 % equipo y 15 % QQQ fijo. A cinco años, 1000 USD quedarían entre 995 y 1107, 992 y 1173, 987 y
1241, y 1013 y 1434 USD, sin contar los intereses ni el 10 % de casos de cada extremo.

## Reproducir

```bash
python -m cuantitative_trading.backtest.cash_team --prices data/daily/yahoo --bars data/bars/alpaca/5m \
    --crosses results/indicadores/QQQ_1000usd.csv --out results/equipo-1000
```
