# Un aviso de agitación en dos niveles

Las secciones hasta "Criterios" se escribieron y subieron antes de calcular ningún resultado.

## Idea

En SPY y QQQ la regla rápida avisó antes que la actual, con el doble de falsas alarmas
(`aviso-de-agitacion.md`). Eso se vio después, así que se comprueba en mercados donde no se ha medido.

| Nivel | Cuándo |
|---|---|
| **Calma** | Ninguna de las dos reglas está encendida |
| **Alerta temprana** | Solo la rápida: volatilidad con vida media de 5 sesiones sobre su percentil 67 |
| **Confirmado** | La actual: volatilidad de 20 sesiones sobre su percentil 67 |

Las reglas, los umbrales y la definición del inicio no cambian.

## Mercados

- **Deciden 26:** los sectores XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV y XLY, y los países EWA, EWC, EWD, EWG, EWH, EWI,
  EWJ, EWK, EWL, EWM, EWN, EWO, EWP, EWQ, EWS, EWU y EWW.
- SPY, QQQ, IWM, EFA, EEM, GLD y TLT solo informan: ya se miraron con alguna de estas reglas.
- Desde que hay 500 sesiones de historia hasta el 2025-10-28. Los 26 comparten crisis, así que no son 26 pruebas
  independientes: los intervalos remuestrean bloques de 63 fechas, las mismas en todos los mercados a la vez.

## Criterios, fijados de antemano

Los dos niveles se adoptan **como información**, no como estrategia, si se cumplen los tres:

1. **Llega antes:** la regla rápida avisa en las 5 primeras sesiones, o antes, en más inicios que la actual,
   con el intervalo del 95 % de la diferencia por encima de cero.
2. **Cada nivel dice algo distinto:** la frecuencia con que las 20 sesiones siguientes son agitadas sube de
   calma a alerta y de alerta a confirmado, con ambos intervalos por encima de cero.
3. **No cansa:** en el mercado mediano, como mucho 3 alertas tempranas falsas al año. Falsa: se enciende la
   alerta desde calma y las 20 sesiones siguientes no son agitadas.

No suma intentos de estrategia. Nada desde el 2025-10-29 se usa.
