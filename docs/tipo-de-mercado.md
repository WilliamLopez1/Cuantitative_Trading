# Tipo de mercado: qué se mide y cómo

El protocolo, hasta la sección de criterios, se escribió antes de calcular ningún resultado (commits
`2a0c7c0` y `f0c4106`). La volatilidad dentro del día se añadió después.

## Dos preguntas distintas

1. **Describir:** hoy, con lo que se sabe al cierre, ¿en qué tipo de mercado estamos?
2. **Anticipar:** ¿ese dato dice algo sobre las próximas 20 sesiones?

Un modelo puede acertar la primera y no servir para la segunda.

## Dos horizontes

- **Varios días:** barras diarias y fases de unos dos meses, para posiciones de días o semanas.
- **Dentro del día:** qué tipo de sesión es la de hoy, con barras de 5 minutos.

## Varios días: la respuesta correcta

Se decide a posteriori, mirando también el futuro, y solo sirve para poner nota.

- **Dirección:** en la ventana de 41 sesiones centrada en el día (20 antes, la propia y 20 después),
  `t = suma de rendimientos / (desviación × √41)`. **Alcista** si t ≥ 1, **bajista** si t ≤ −1 y
  **lateral** en otro caso.
- **Volatilidad:** **agitado** si la volatilidad de esa ventana supera el percentil 67 de las
  ventanas ya terminadas ese día; si no, **calmado**.
- **Para anticipar:** las mismas definiciones sobre las 20 sesiones siguientes, sin nada del pasado.

## Dentro del día: la respuesta correcta

- **Describir:** la sesión completa, de apertura a cierre, es **alcista** si
  `t = suma de rendimientos de 5 minutos / (desviación × √barras)` ≥ 1, **bajista** si t ≤ −1 y
  **lateral** en otro caso. En un paseo aleatorio, cerca del 32 % de las sesiones tendría dirección.
- **Anticipar:** la misma cuenta solo con lo que queda de sesión.
- Se pregunta a las 10:30, a las 12:00 y a las 14:00. **La de las 12:00 decide**; las otras informan.
- Solo sesiones completas. Datos de Alpaca de 2016 al 2025-10-28; las tres primeras campañas (750
  sesiones) solo entrenan.
- El control sin fases cambia al azar el signo de cada movimiento de 5 minutos.

## Modelos

Todos usan solo datos hasta el cierre del día, se reentrenan cada año con lo anterior y descartan del
entrenamiento las sesiones cuya respuesta aún no se conocería.

| Modelo | Idea |
|---|---|
| Regla simple | La misma `t`, con las últimas 20 sesiones o con lo que va de día |
| Markov oculto | Hay 3 estados invisibles que se turnan; se deduce cuál está activo |
| Kalman | Hay una tendencia de fondo escondida en el ruido y se estima cada día |
| Punto de cambio bayesiano | Calcula cuánto hace que empezó la fase actual y su tendencia |
| Logística combinada | Aprende a combinar todo lo anterior con otros indicadores |
| Árboles combinados | Lo mismo, permitiendo relaciones no lineales |

Cada modelo se traduce a probabilidades de las tres direcciones con una regresión logística
entrenada solo con el pasado.

## Notas

- **Acierto equilibrado:** media del acierto en alcista, bajista y lateral. Al azar da 33 %. Evita
  premiar a quien siempre dice "alcista".
- **Mejora en log-loss:** cuánto mejoran las probabilidades frente a usar las frecuencias pasadas.
- **Control sin fases:** lo mismo sobre un mercado al azar, sin tendencias. Como parte de la ventana ya
  se conoce, parte del acierto es automática.
- Intervalos del 95 % con bootstrap por bloques: 63 sesiones en varios días y 5 dentro del día.

## Criterios, fijados de antemano

Se aplican por separado a cada horizonte.

- Se elige el modelo con mayor mejora media en log-loss al describir, entre SPY y QQQ.
- **Describe con precisión** si en ambos su acierto equilibrado es ≥ 60 % y supera al de la regla
  simple con el intervalo de la diferencia por encima de cero.
- **Anticipa** si en ambos la mejora en log-loss tiene el intervalo por encima de cero.
- En varios días, el modelo elegido se repite sin cambios en EFA, EEM, IWM, GLD y TLT.
- Nada desde el 2025-10-29 se usa.

## Resultados

SPY y QQQ. Varios días: predicciones de 2003 (SPY) y 2009 (QQQ) al 2025-10-28. Dentro del día: unas 1.580
sesiones de cada uno desde 2019. En los dos horizontes la mejor nota en log-loss es de la logística combinada.

### Dirección: describe, pero no más que sobre el azar

Acierto equilibrado (33 % es adivinar):

| Caso | Regla simple | Logística | Diferencia, IC 95 % | Logística sobre un mercado al azar |
|---|---|---|---|---|
| Varios días, SPY | 56,9 % | 60,8 % | +4,0 [−0,9; +8,6] | 62,7 % |
| Varios días, QQQ | 59,4 % | 63,0 % | +3,6 [−0,0; +6,9] | 63,8 % |
| 12:00, SPY | 63,7 % | 67,1 % | +3,4 [+1,2; +5,8] | 66,9 % |
| 12:00, QQQ | 67,0 % | 69,4 % | +2,4 [+0,2; +4,6] | 70,1 % |

- **Varios días: no cumple** el criterio de describir con precisión, por poco: el intervalo toca el cero.
- **Dentro del día: lo cumple** a las 12:00 en ambos.
- Pero el mismo modelo acierta igual en un mercado sin tendencias. El acierto viene de que parte de la
  ventana ya se conoce, no de haber encontrado fases.

### Dirección: no anticipa

Ningún modelo cumple el criterio en ningún horizonte. El acierto de la logística sobre lo que viene va
del 34 % al 36 %, y sus probabilidades son peores que las frecuencias pasadas. En varios días, tras
"alcista" SPY subió de media un 0,8 % en 20 sesiones y tras "bajista", un 0,9 %.

### Volatilidad: describe y anticipa

Acierto equilibrado (50 % es adivinar) de la **regla simple**, que compara la volatilidad reciente con su
propia historia:

| Caso | Describe | Anticipa | Mejora en log-loss al anticipar, IC 95 % |
|---|---|---|---|
| Varios días, SPY | 89,1 % | 78,2 % | 0,37 [0,25; 0,47] |
| Varios días, QQQ | 86,3 % | 75,9 % | 0,26 [0,11; 0,38] |
| 12:00, SPY | 79,1 % | 71,5 % | 0,19 [0,15; 0,23] |
| 12:00, QQQ | 78,7 % | 70,7 % | 0,17 [0,13; 0,21] |

Los modelos complejos apenas la mejoran, así que se prefiere la regla. Las caídas de más del 5 % en las 20
sesiones siguientes ocurrieron el 15,4 % de las veces tras "agitado" y el 4,6 % tras "calmado" en SPY;
15,8 % y 7,0 % en QQQ.

### Otros mercados

Misma receta en EFA, EEM, IWM, GLD y TLT. Dirección: describe entre 61 % y 65 %, y la mejora al anticipar
nunca queda por encima de cero. Volatilidad: la regla anticipa con mejora clara en EFA, EEM, IWM y TLT; en
GLD no (0,08 [−0,07; 0,25]).

### ¿Podría el método no ver fases que sí existen?

Con mercados **simulados** de 8.200 sesiones y fases reales, el filtro de Kalman las anticipa en 5 o 6 de
cada 6 simulaciones cuando la tendencia diaria es al menos 0,2 veces la volatilidad diaria. Con 0,1 veces
solo lo logra en 1 de 6. La logística es menos sensible. En SPY y QQQ Kalman no mejora nada. Por tanto,
se descartan fases marcadas de este tipo, no una tendencia débil.

## Reproducir

```bash
python -m cuantitative_trading.market_type.run --prices /mnt/project-files/data/daily/yahoo \
    --vix /mnt/project-files/data/daily/futuros/VIX.parquet --shuffles 5 --out results/diario
python -m cuantitative_trading.market_type.intraday --bars /mnt/project-files/data/bars/alpaca/5m \
    --shuffles 3 --out results/intradia
```
