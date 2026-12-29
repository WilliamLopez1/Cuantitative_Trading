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

## Resultados

Protocolo en el commit `f3f91ab`. Sectores desde enero de 2001 y países desde abril de 1998: 435 inicios en
26 mercados, muchos en las mismas crisis.

| Conjunto de los 26 | Valor | IC 95 % |
|---|---|---|
| Avisa en la primera semana o antes, regla actual | 60 % | [52; 69] |
| Avisa en la primera semana o antes, regla rápida | 94 % | [92; 97] |
| **Diferencia** | **+34 puntos** | [27; 42] |
| 20 sesiones siguientes agitadas, tras calma | 11 % | [9; 14] |
| Tras alerta temprana | 40 % | [34; 46] |
| Tras confirmado | 60 % | [52; 68] |
| **Alerta menos calma** | **+29 puntos** | [24; 34] |
| **Confirmado menos alerta** | **+20 puntos** | [12; 28] |

1. **Llega antes: cumple.** También por separado en los 26 mercados. El retraso mediano baja de 3,5 sesiones
   a menos de 1.
2. **Cada nivel dice algo distinto: cumple.** El orden se repite en los 26.
3. **No cansa: cumple.** 1,9 alertas tempranas falsas al año en el mercado mediano (de 1,0 a 3,0).

**Decisión: se adoptan los dos niveles como información.** Sectores, países y los 7 mercados ya vistos dan
cifras parecidas.

### Límites

- **No anticipa.** La alerta temprana suele encenderse con los primeros días movidos, no antes.
- Seis de cada diez alertas tempranas no van seguidas de 20 sesiones agitadas. En torno al 70 % llega a
  confirmado en ese plazo, aunque sea por poco tiempo.
- Aquí los porcentajes son probabilidades directas; el 78 % y el 76 % de `tipo-de-mercado.md` son aciertos
  equilibrados y no se comparan con estos.
- No dice si el precio subirá o bajará, ni demuestra que operar con el aviso gane dinero.
- El año reservado sigue sin abrir.

## Reproducir

```bash
python -m cuantitative_trading.market_type.levels --prices /mnt/project-files/data/daily/yahoo \
    --out results/aviso-dos-niveles
```
