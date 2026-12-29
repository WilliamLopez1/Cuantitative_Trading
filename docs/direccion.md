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

## Resultados

**Ninguna señal cumple los criterios 1 a 3.** Tampoco hay ninguna que acierte de forma demostrable más que decir
siempre "sube".

### Varios días

| Horizonte | "Siempre sube" acierta (SPY / QQQ) | Mejor señal o modelo en aciertos (SPY / QQQ) | Señales que cumplen el criterio 1 |
|---|---|---|---|
| 5 sesiones | 59,1 % / 58,0 % | por debajo en todos los casos | ninguna |
| 21 sesiones | 65,9 % / 64,0 % | logística en SPY: +0,1 puntos [−1,7; 2,3] | ninguna |
| 63 sesiones | 69,9 % / 70,1 % | por debajo en todos los casos | ninguna |

- **Cambio de mes:** pasa en QQQ (p corregida 0,015), no en SPY (0,22). En IWM y EFA el AUC es 0,50.
- **Cobre y oro:** lo más cercano a un mes en SPY (AUC 0,558; p 0,031 sin corregir, 0,54 corregida). Tampoco pasa.
- **Curva de tipos:** ordena al revés de lo fijado (AUC 0,39 a 63 sesiones). Darle la vuelta después de verlo sería
  elegir el resultado. Además, en 25 años la curva solo tuvo unos pocos ciclos.
- **Voto en dinero:** Sharpe 0,67 frente a 0,47 en SPY a 5 sesiones, diferencia 0,21 [−0,09; 0,50]. No se
  demuestra en ningún horizonte ni símbolo, y gana menos dinero que estar siempre comprado.

### Dentro del día

| Señal a las 12:00 | SPY (p corregida) | QQQ (p corregida) | IWM (p) | DIA (p) |
|---|---|---|---|---|
| Voto | AUC 0,525 (0,031) | 0,539 (0,002) | 0,514 (0,106) | 0,488 (0,834) |
| Árboles | 0,535 (0,031) | 0,547 (0,002) | 0,535 (0,008) | 0,495 (0,619) |
| Logística | 0,526 (0,111) | 0,551 (0,002) | 0,506 (0,355) | 0,490 (0,744) |

El voto y los árboles cumplen los criterios 1 y 2, pero **fallan el 3**: el voto en IWM y DIA, los árboles en DIA. En
dinero, el voto deja −0,7 puntos básicos netos por operación en SPY [−3,2; 2,1] y 1,0 en QQQ [−2,2; 4,4]. La
última media hora no muestra nada (AUC entre 0,49 y 0,51 en SPY y QQQ).

### Lectura

La única ventaja firme es que la bolsa sube más veces de las que baja, y más cuanto más se espera. Con estos datos
se habría detectado un AUC de unos 0,53 a una semana, 0,55 a 0,58 a un mes y 0,52 a las 12:00. A tres meses hay tan
pocos periodos independientes que solo se vería un efecto grande.

Se midieron 13 combinaciones en dinero: 212 + 13 = **225 intentos**. El año reservado sigue sin abrir.
