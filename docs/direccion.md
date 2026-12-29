# ¿Hacia dónde va el mercado? Dirección en todo momento

Las secciones hasta "Criterios" se escribieron y subieron antes de calcular ningún resultado.

## Pregunta

William pide determinar la dirección siempre, no solo en agitación. Se usan **todos los días**, lo que da bastante
más capacidad de detectar algo que los periodos agitados, tres horizontes de varios días y dos momentos del día.

El listón es alto a propósito. [Goyal, Welch y Zafirov][1] volvieron a examinar 29 indicadores publicados: más de
un tercio ya no son significativos y solo unos pocos funcionan con datos que no se usaron para elegirlos.

## A. Varios días: 5, 21 y 63 sesiones (una semana, un mes, tres meses)

Se decide al cierre y se entra en la apertura siguiente. El sentido de cada indicador es fijo.

| Indicador | Apunta a subida si... |
|---|---|
| Tendencia | en 252 sesiones rindió más que el efectivo |
| Rebote | cayó en las últimas 5 sesiones |
| Amplitud | más de la mitad de los 9 sectores está sobre su media de 50 sesiones |
| Crédito | los bonos de alto riesgo ganan a los del Tesoro en 20 sesiones |
| Miedo pagado | el VIX supera más de lo normal a la volatilidad ya vista |
| Curva de tipos | el tipo a 10 años supera al de 3 meses |
| Cíclicos | tecnología, industria y consumo ganan a alimentación y eléctricas en 63 sesiones |
| Cobre y oro | el cobre gana al oro en 63 sesiones |
| Cambio de mes | las sesiones siguientes incluyen la última del mes o las tres primeras (solo a 5 sesiones) |

## B. Dentro del día

- **De las 12:00 al cierre:** mañana, VWAP, hueco, volumen y crédito, definidos como en `direccion-en-agitacion.md`.
- **Última media hora:** ¿siguen el sentido de la primera media hora, y el del día hasta las 15:30? Ambos se miden
  desde el cierre anterior ([Gao y otros][2]; [Baltussen y otros][3]).

Aviso: la señal de las 12:00 ya se vio por separado en días agitados y en calma, y en calma parecía ordenar la tarde.
Para SPY y QQQ no es una prueba nueva; por eso se exige confirmarla en otros fondos.

## Cómo se combinan

- **Voto (principal):** media simple de todos, ya divididos por su tamaño típico. No aprende nada.
- **Logística y árboles:** aprenden solo con respuestas ya conocidas, desde 1.000 días, y se reentrenan cada 252. Los
  árboles respetan el sentido fijado.

## Pruebas

- **Acierto ordenando (AUC).** No depende de que la bolsa suba más veces de las que baja: 50 % es adivinar.
- **Suerte.** Se desplaza la señal respecto a los rendimientos con **todos** los desfases posibles de más de un año.
  Así se conservan la persistencia y el solapamiento.
- **Muchas pruebas a la vez.** Los indicadores se comparan con el máximo de todos en cada desfase, y ese valor p se
  multiplica por el número de horizontes (3, o 2 dentro del día). El voto y los modelos se multiplican igual.
- **Contra decir siempre "sube".** Diferencia de aciertos con su intervalo del 95 %.
- **Dinero, solo para el voto y lo que cumpla el criterio 1.** Varios días: comprado cuando la señal es positiva y en
  efectivo cuando no, en tramos escalonados, 2 puntos básicos por cambio, contra estar siempre comprado. Dentro del
  día: a favor de la señal, 2 puntos básicos por operación.

Comprobación previa en 300 mercados inventados sin dirección: alguna de las señales pasa la corrección conjunta en
el 5, 5 y 7 % de los casos a 5, 21 y 63 sesiones, y el voto en el 6 %. Lo esperado es un 5 %.

## Criterios, fijados de antemano

1. **Señal:** p corregida < 0,05 en SPY **y** en QQQ.
2. **Estable:** AUC sobre 50 % en las dos mitades de la historia, en los dos.
3. **Se repite:** p < 0,05 en IWM **y** EFA (varios días) o IWM **y** DIA (dentro del día).
4. **Útil:** el intervalo del 95 % de la mejora del Sharpe frente a estar siempre comprado (varios días), o de la
   ganancia neta por operación (dentro del día), queda por encima de cero en SPY y QQQ.

Con 1 a 3 la señal anticipa la dirección. Solo con 1 a 4 se propone como estrategia. Cada señal medida en dinero,
por símbolo y horizonte, suma un intento a los 212. Nada desde el 2025-10-29 se usa.

[1]: https://ideas.repec.org/a/oup/rfinst/v37y2024i11p3490-3557..html
[2]: https://www3.nd.edu/~zda/intramom.pdf
[3]: https://pure.eur.nl/en/publications/hedging-demand-and-market-intraday-momentum/
