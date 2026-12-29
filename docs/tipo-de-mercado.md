# Tipo de mercado: qué se mide y cómo

Este protocolo se escribió antes de calcular ningún resultado.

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
