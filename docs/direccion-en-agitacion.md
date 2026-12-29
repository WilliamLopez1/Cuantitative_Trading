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

## Resultado de la primera parte y corrección de la cuenta

Ninguna señal cumple el criterio 1 en SPY y QQQ a la vez: **la dirección no queda demostrada**. La tabla también
midió en dinero los cinco indicadores sueltos, no solo el voto y la logística. Por eso la cuenta correcta es de
15 señales en dos símbolos, **30 intentos** y no 10 (180 + 30 = 210).

El rebote no acierta más de lo normal (AUC 0,507 y 0,528), pero gana 21 y 39 puntos básicos netos por operación,
con el intervalo sobre cero. Se vio después de mirar muchas filas, así que es una pista y no un resultado.

## Confirmación del rebote en otros mercados

Esta sección se escribió y subió antes de calcularla. La regla queda **congelada**: en días agitados del propio
mercado, comprar si cayó en las últimas 5 sesiones y corto si subió; entrar en la apertura siguiente y salir 5
sesiones después; 4 puntos básicos por operación.

Mercados: los 9 sectores XL\* y los 17 países EW\*. Ya se usaron para el aviso de dos niveles, pero nunca para
esta regla. No son independientes de SPY: comparten las mismas crisis. Cada día se promedian los mercados agitados
de su grupo y se remuestrean bloques de 63 fechas, para no contar 26 veces la misma crisis.

Se confirma solo si en los **dos** grupos el intervalo del 95 % queda por encima de cero en:

1. la ganancia neta media de la regla;
2. la diferencia entre el rendimiento de 5 sesiones tras una caída y tras una subida.

También se informa, sin ser criterio: ventaja sobre comprar siempre, la versión que solo compra tras caídas (la única
posible con 1000 USD), el resultado sin 2008 ni 2020 y el de los días de calma. Suma 2 intentos (**212**).

Comprobación previa en 400 mercados inventados sin rebote: con 26 años de datos, cada intervalo queda por encima de
cero un 4,5 % de las veces, cuando debería ser un 2,5 %. Es algo permisivo; por eso se exigen los dos criterios en
los dos grupos.

## Resultado de la confirmación

**No confirmado como estrategia; sí se repite como información.** Medias en puntos básicos por operación de 5
sesiones, con su intervalo del 95 %.

| Grupo | 1. Ganancia neta de la regla | 2. Tras caída menos tras subida | Tras caída | Tras subida |
|---|---|---|---|---|
| Sectores | 12,0 [0,5; 23,3] | 30,7 [11,3; 49,7] | 38,3 [14,9; 62,2] | 7,7 [−14,1; 28,8] |
| Países | 10,5 [−1,2; 22,4] | 29,3 [12,6; 46,3] | 32,7 [6,5; 58,8] | 3,3 [−22,2; 27,0] |

- El criterio 2 se cumple en los dos grupos. El 1 falla en países, por poco, así que la regla no pasa.
- La regla no supera a comprar siempre: −5,9 [−26,7; 14,5] en sectores y −3,7 [−29,1; 21,9] en países.
- Tras una subida, lo que sigue no se distingue de cero. **No hay señal para ir en corto.**
- Suben después el 57 % de las veces tras una caída y el 54 % tras una subida (sectores y países). La diferencia está más
  en el tamaño del rebote que en la frecuencia; por eso el AUC casi no la ve.
- Comprar solo tras caídas da 17,0 [4,5; 28,7] y 14,4 [1,9; 26,0], contando como cero los días en efectivo.
  Es lo que daría comprar siempre (17,9 y 14,2) estando dentro menos tiempo. No era un criterio: es una hipótesis.
- Sin 2008 ni 2020 el criterio 2 se mantiene. En calma la diferencia es bastante menor (9,2 y 4,9).

Dentro del día, el movimiento de la mañana ordena la tarde en QQQ (AUC 0,554; p de Holm 0,016), pero no en SPY
(0,513) y no cubre los costos. En los días de calma ordena la tarde en los dos, tampoco con ganancia
demostrable. El movimiento tras la Fed no sirve (AUC 0,505 y 0,472), aunque con 77 días solo se vería un efecto grande.

Límite: con esta cantidad de datos, en varios días solo se detecta una señal con AUC de unos 0,54 (SPY) o 0,55
(QQQ). Una ventaja menor puede existir y no verse. Las operaciones de 5 sesiones se solapan; las cifras son medias
por operación, no el resultado de una cuenta.
