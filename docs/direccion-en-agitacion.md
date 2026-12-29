# ¿Se puede saber la dirección cuando el mercado está agitado?

Las secciones hasta "Criterios" se escribieron y subieron antes de calcular ningún resultado.

## Pregunta

Seis modelos basados en el precio no anticiparon la dirección mirando todos los días juntos
(`tipo-de-mercado.md`). Aquí se mira **solo dentro de los periodos agitados** y con información distinta:
crédito, miedo, amplitud, volumen y precio medio. Cada indicador entra con el **sentido fijado de antemano**, el
que propone la literatura o la práctica habitual. No se le da la vuelta después.

## A. Varios días: las 5 sesiones siguientes

Días en que el aviso de dos niveles dice alerta temprana o confirmado. Se decide al cierre, se entra en la
apertura siguiente y se sale 5 sesiones después, en la apertura.

| Indicador | Apunta a subida si... | Idea |
|---|---|---|
| Tendencia | subió en las últimas 252 sesiones | La tendencia larga continúa |
| Rebote | cayó en las últimas 5 sesiones | En pánico se vende de más ([Nagel][1]) |
| Amplitud | más de la mitad de los 9 sectores está sobre su media de 50 sesiones | Una subida ancha es más firme |
| Crédito | los bonos de alto riesgo ganan a los del Tesoro en 20 sesiones | El crédito suele notar antes el riesgo |
| Miedo pagado | el VIX supera más de lo normal a la volatilidad ya vista | Quien aguanta el miedo cobra una prima |

El crédito usa los fondos VWEHX (alto riesgo) y VFITX (Tesoro), que tienen historia desde antes de 1995. Los
sectores existen desde diciembre de 1998, así que todo empieza cuando los cinco indicadores están disponibles.

## B. Dentro del día: de las 12:00 al cierre

Sesiones que a las 12:00 ya son agitadas (percentil 67 de su propia historia). Se entra en la barra siguiente.

| Indicador | Apunta a subida si... |
|---|---|
| Mañana | el precio subió desde la apertura |
| Precio medio (VWAP) | el precio está por encima del precio medio ponderado por volumen del día |
| Hueco | abrió por encima del cierre anterior |
| Volumen | hubo más volumen en barras alcistas que en bajistas |
| Crédito | HYG gana a IEF desde la apertura |

**Tras la Fed**, aparte: ¿sigue hasta el cierre el movimiento de 14:00 a 14:30?

## Cómo se combinan

- Cada indicador se centra en su punto neutro, se divide por su desviación pasada y se limita a ±2.
- **Voto (principal):** la media simple de los cinco. No aprende nada, así que no puede ajustarse al pasado.
- **Logística (secundaria):** aprende los pesos, solo con días agitados anteriores y respuestas ya conocidas; se
  reentrena cada 252 sesiones y empieza con 300 días agitados.

## Medidas

- **Acierto ordenando (AUC):** probabilidad de que la señal sea mayor antes de una subida que antes de una
  bajada. 50 % es adivinar.
- **Suerte:** la señal se desplaza al azar 5.000 veces respecto a los rendimientos. Da el valor p y también cuánto
  habría que acertar para notarlo.
- **Dinero:** comprar o ir en corto según el signo de la señal, menos 4 puntos básicos por operación en varios
  días y 2 dentro del día. Se compara con comprar siempre en los mismos días agitados.

Comprobación previa en mercados inventados sin dirección: el voto da un falso positivo (p < 0,05) en el 6 % de los
casos con unos 1.600 días agitados y en el 7 % con unos 800, cuando debería ser el 5 %. Un valor p justo por debajo
de 0,05 se leerá con esa reserva.

## Criterios, fijados de antemano

Deben cumplirse en SPY **y** en QQQ, por separado en cada horizonte.

1. **Anticipa la dirección:** p < 0,05. El voto se juzga solo. Los cinco indicadores sueltos se corrigen entre
   sí con el método de Holm.
2. **Cubre los costos:** la ganancia neta media por operación tiene el intervalo del 95 % por encima de cero
   (bloques de 63 sesiones) y supera a comprar siempre.
3. Solo se propone una estrategia si se cumplen los dos. Si solo se cumple el primero, queda como información.

Se cuentan como intentos las señales medidas en dinero: voto y logística en dos horizontes y la regla de la Fed,
en dos símbolos. Son **10 intentos** (180 + 10 = 190). Nada desde el 2025-10-29 se usa.

[1]: https://www.nber.org/papers/w17653
