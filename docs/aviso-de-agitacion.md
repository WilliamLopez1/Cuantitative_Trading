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
