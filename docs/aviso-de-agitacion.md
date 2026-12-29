# ¿El aviso de alta volatilidad llega antes, a tiempo o tarde?

Las secciones hasta "Criterios" se escribieron y subieron antes de calcular ningún resultado.

## Pregunta

La regla acierta el 78 % (SPY) y el 76 % (QQQ) de las veces si las próximas 20 sesiones serán agitadas. Pero
la agitación dura, así que puede acertar solo repitiendo lo que ya pasa. Lo difícil es el **cambio** de
calmado a agitado. ¿Cuánto tarda en avisar? ¿Ayuda el VIX, que recoge la volatilidad que esperan los
inversores?

## Cuándo empieza de verdad un periodo agitado

Se decide a posteriori, mirando el futuro, y solo sirve para poner nota.

1. Un día es agitado si la volatilidad de las 21 sesiones centradas en él supera el percentil 67 de la
   historia de la volatilidad de 20 sesiones hasta ese día.
2. Se unen los periodos agitados separados por menos de 10 sesiones. Cuentan los que duran al menos 10 y
   llegan tras al menos 20 en calma.
3. **El inicio** es la sesión, entre las 21 primeras del periodo, que mejor separa 40 sesiones tranquilas
   antes de 20 movidas después (máxima verosimilitud de un cambio de varianza). Solo cuenta
   si la volatilidad de esas 20 es al menos 1,5 veces la de las 40 anteriores.

## Avisos que se comparan

Todos usan solo datos hasta el cierre y avisan cuando su medida supera el percentil 67 de **su propia**
historia. Así todos pasan un tiempo parecido avisando y ninguno gana por avisar siempre.

| Aviso | Medida |
|---|---|
| **Regla actual** | Volatilidad de las últimas 20 sesiones |
| Regla rápida | Volatilidad con más peso en lo reciente (vida media de 5 sesiones) |
| VIX | Nivel del VIX al cierre |
| Modelo sin VIX | Logística con la volatilidad de 5, 20 y 60 sesiones y el último rendimiento |
| **Modelo con VIX** | Lo mismo, más el nivel del VIX y su cambio en 5 sesiones |

Los dos modelos predicen si las 20 sesiones siguientes serán agitadas, se reentrenan cada año solo con
respuestas ya conocidas y necesitan 1.000 sesiones para empezar. Todos se evalúan en las mismas fechas,
hasta el 2025-10-28. El mismo VIX se usa para SPY y QQQ.

## Medidas

- **Antes:** el aviso ya estaba encendido al cierre previo al inicio. **A tiempo:** se enciende en las 5
  primeras sesiones. **Tarde:** después, dentro de las 60 siguientes. **Nunca:** no se enciende.
- **Suerte:** un aviso encendido el 20 % de los días tranquilos acertará "antes" el 20 % de las veces sin saber
  nada. Se compara con 5.000 desplazamientos al azar de la serie de avisos.
- **Caída ya sufrida:** parte de la caída máxima de las 60 sesiones siguientes que ya había ocurrido al
  cierre del aviso, en los inicios con caída superior al 5 %.
- **Falsas alarmas:** encendidos tras los que las 20 sesiones siguientes no fueron agitadas.
- **Aviso en calma (AUC):** solo en días en que la regla actual dice calma, la probabilidad de que la medida
  sea mayor antes de 20 sesiones agitadas que antes de 20 tranquilas. 50 % es adivinar. Usa todos los días y
  no solo los pocos inicios, por eso decide.

## Criterios, fijados de antemano

Deben cumplirse en SPY **y** en QQQ. Intervalos del 95 % por bootstrap de bloques de 63 sesiones.

- **Un aviso se adelanta** si avisa antes con más frecuencia que por suerte (p < 0,05).
- **El VIX ayuda** si el AUC en calma del modelo con VIX supera al del modelo sin VIX, con el intervalo de la
  diferencia por encima de cero.
- **Se cambia el aviso actual** por el modelo con VIX si además tarda de mediana menos que la regla y no da
  más falsas alarmas al año.
- No son estrategias, así que no suman intentos. Nada desde el 2025-10-29 se usa.

## Resultados

Protocolo en el commit `6e1b569`. SPY desde enero de 2000 (18 inicios) y QQQ desde marzo de 2006 (13
inicios), hasta el 2025-10-28.

| SPY / QQQ | Regla actual | Regla rápida | VIX | Modelo sin VIX | Modelo con VIX |
|---|---|---|---|---|---|
| Antes | 11 / 8 % | 6 / 8 % | 17 / 31 % | 0 / 77 % | 0 / 77 % |
| A tiempo | 61 / 46 % | 94 / 85 % | 72 / 62 % | 50 / 23 % | 61 / 23 % |
| Tarde o nunca | 28 / 46 % | 0 / 8 % | 11 / 8 % | 50 / 0 % | 39 / 0 % |
| Retraso mediano, sesiones | 3 / 4 | 0 / 1 | 0 / 1 | 5,5 / antes | 3 / antes |
| Caída ya sufrida, mediana | 48 / 63 % | 22 / 48 % | 17 / 20 % | 56 / 0 % | 45 / 0 % |
| Falsas alarmas al año | 1,5 / 0,9 | 2,9 / 2,0 | 2,6 / 3,8 | 1,5 / 12,3 | 1,2 / 9,4 |
| Tiempo encendido | 32 / 17 % | 32 / 17 % | 31 / 25 % | 15 / 55 % | 16 / 51 % |
| p de avisar antes | 0,99 / 0,95 | 1,00 / 0,95 | 0,95 / 0,42 | 1,00 / 0,08 | 1,00 / 0,04 |
| AUC en calma | 0,65 / 0,67 | 0,68 / 0,69 | 0,75 / 0,67 | 0,65 / 0,72 | 0,70 / 0,74 |

Retraso 0 significa que avisa al cierre de la primera sesión agitada.

- **Ningún aviso se adelanta** en los dos símbolos con más frecuencia que por suerte.
- **El VIX ayuda en SPY, no demostrado en QQQ.** Sube el AUC en calma 0,059 [0,022; 0,101] en SPY y 0,019
  [−0,009; 0,051] en QQQ. No cumple el criterio.
- **No se cambia el aviso actual** por el modelo con VIX.
- **La regla rápida**, que solo mira precios, es la más regular: avisa en las cinco primeras sesiones, o
  antes, en 18 de 18 inicios en SPY y 12 de 13 en QQQ. A cambio duplica las falsas alarmas. No tenía un criterio
  propio, así que es una candidata y no una conclusión.

### Límites

- Son pocos inicios: un solo caso mueve los porcentajes 6 u 8 puntos.
- Los inicios se eligen tras 20 sesiones en calma, cuando los avisos suelen estar apagados. Eso hace más
  exigente la comparación con la suerte. El AUC en calma, entre 0,65 y 0,75, muestra que las medidas sí
  distinguen semanas de más y de menos riesgo, aunque no el día del cambio.
- Los dos modelos no pasaron el mismo tiempo encendidos que los demás, como se pretendía: al reentrenar
  cambia su escala. En QQQ avisaban la mitad de los días, así que su 77 % "antes" vale poco.
- Falsa alarma significa que las 20 sesiones siguientes no fueron agitadas; algunas acompañan sustos cortos.
- No se probó la curva del VIX (VIX3M) ni el VXN, propio del Nasdaq.

## Reproducir

```bash
python -m cuantitative_trading.market_type.warning --prices /mnt/project-files/data/daily/yahoo \
    --vix /mnt/project-files/data/daily/futuros/VIX.parquet --out results/aviso-agitacion
```
