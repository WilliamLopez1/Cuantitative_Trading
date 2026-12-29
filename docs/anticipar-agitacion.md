# ¿El calendario y la curva del VIX ayudan a anticipar la agitación?

Las secciones hasta "Criterios" se escribieron y subieron antes de calcular ningún resultado. Son dos
preguntas separadas, una por horizonte.

## A. Dentro del día: calendario de eventos

Se conocen de antemano las fechas de las reuniones **programadas** de la Fed (anuncio a las 14:00), la
inflación y el empleo (8:30, antes de abrir). Están en `market_type/events.csv`, tomadas de los archivos de la
Reserva Federal y de la oficina de estadísticas laborales (BLS). Se excluyen las reuniones de emergencia de
marzo de 2020 y la programada para el 18 de marzo de 2020, cancelada tres días antes. En el cierre del
gobierno de 2025 solo cuenta la inflación del 24 de octubre, reprogramada con antelación.

- **Víspera:** al cierre anterior, ¿será agitada la sesión entera?
- **12:00:** ¿será agitado lo que queda de sesión? Es la hora previa a los anuncios de la Fed.
- "Agitada" es la definición de `tipo-de-mercado.md`: volatilidad de barras de 5 minutos por encima del
  percentil 67 de las sesiones anteriores.
- **Modelo base:** logística con la volatilidad de la sesión anterior, la media de 5 y de 20 sesiones y, a
  las 12:00, la de la mañana. **Modelo con calendario:** lo mismo más tres marcas, una por tipo de evento.
- Alpaca, 5 minutos, desde 2016. Las primeras 750 sesiones solo entrenan; se reentrena cada 252.

## B. Varios días: VIX de un mes frente al de tres meses

- **Medida:** logaritmo de VIX / VIX3M y su cambio en 5 sesiones. Por encima de 1 (curva invertida) los
  inversores temen más lo inmediato que lo lejano. Datos desde julio de 2006.
- Se predice si las 20 sesiones siguientes serán agitadas, **solo en días que el aviso de dos niveles llama
  calma**. Ahí es donde hace falta anticiparse.
- **Base:** la volatilidad de 5, 20 y 60 sesiones y el último rendimiento. Se compara la base con y sin curva
  (**principal**) y la base más el nivel del VIX con y sin curva (¿aporta algo que el VIX no diga ya?).
- Las primeras 750 sesiones desde 2006 solo entrenan; se reentrena cada 252 con respuestas ya conocidas.
- **Alarma de curva invertida:** se enciende cuando VIX / VIX3M supera 1, un umbral natural y no ajustado. Se
  mide como los demás avisos: antes, a tiempo, tarde y falsas alarmas.

## Criterios, fijados de antemano

Deben cumplirse en SPY **y** en QQQ. Intervalos del 95 % por bootstrap de bloques de 20 sesiones en A y de 63
en B.

- **El calendario ayuda** en una hora si reduce la log-loss con el intervalo por encima de cero.
- **La curva ayuda** si sube el AUC en calma de la base con el intervalo de la diferencia por encima de cero.
- **La alarma de curva se adelanta** si avisa antes con más frecuencia que por suerte (p < 0,05).
- Además se informa del tamaño: una mejora real puede ser demasiado pequeña para servir.
- Son 3 marcas de calendario y 1 medida de la curva; no se añaden otras después de ver resultados.
- No suman intentos de estrategia. Nada desde el 2025-10-29 se usa.

## Resultados

Protocolo en el commit `0b23483`.

### A. El calendario ayuda: cumple en las dos horas y en los dos símbolos

Unas 1.590 sesiones fuera de muestra, desde 2019.

| Caso | Mejora en log-loss, IC 95 % | AUC sin y con calendario |
|---|---|---|
| Víspera, SPY | 1,8 % [0,5; 3,0] | 0,724 → 0,741 |
| Víspera, QQQ | 1,6 % [0,2; 3,0] | 0,704 → 0,722 |
| 12:00, SPY | 7,5 % [5,0; 9,9] | 0,790 → 0,825 |
| 12:00, QQQ | 6,4 % [4,0; 8,6] | 0,778 → 0,813 |

Frecuencia de tardes agitadas (de 12:00 al cierre), y lo que esperaba el modelo sin calendario:

| Día | Sesiones | SPY | QQQ | Modelo sin calendario, SPY / QQQ |
|---|---|---|---|---|
| Sin evento | 1.397 | 31 % | 31 % | |
| Empleo | 72 | 46 % | 43 % | 44 / 42 % |
| Inflación | 75 | 45 % | 47 % | 36 / 36 % |
| **Fed** | 50 | **80 %** | **80 %** | 17 / 18 % |

- **La Fed es lo que más pesa.** El mercado suele esperar quieto por la mañana, así que mirar solo el precio
  engaña justo ese día. Desde la víspera, la sesión entera es agitada el 70 % (SPY) y el 72 % (QQQ).
- La inflación suma algo. En los días de empleo el modelo sin calendario ya acertaba a las 12:00, porque el dato
  sale antes de abrir. Estos desgloses son descriptivos; el criterio se aplicó a las tres marcas juntas.
- Son unos 8 días de la Fed al año. La mejora se concentra en pocas sesiones.

### B. La curva del VIX: no demostrado

| Cambio del AUC en calma | SPY, IC 95 % | QQQ, IC 95 % |
|---|---|---|
| Curva sobre la base (principal) | +0,013 [−0,016; 0,042] | +0,018 [−0,012; 0,047] |
| Curva sobre base y VIX | −0,007 [−0,032; 0,016] | +0,007 [−0,028; 0,037] |

| Alarma de curva invertida | SPY | QQQ |
|---|---|---|
| Inicios | 15 | 13 |
| Antes / a tiempo / tarde o nunca | 13 / 67 / 20 % | 15 / 54 / 31 % |
| p de avisar antes | 0,51 | 0,41 |
| Falsas alarmas al año | 2,7 | 5,0 |

- **No ayuda** según el criterio, y **la alarma no se adelanta** más que por suerte.
- En calma con la curva invertida, la agitación llegó más a menudo (25 frente a 13 % en SPY; 13 frente a 7 %
  en QQQ). Es una pista sin contraste estadístico y ocurre en pocos días.
- Con tan pocos cambios de régimen, no se descarta una ayuda pequeña.

**Decisión:** el calendario se adopta como información dentro del día. La curva del VIX no se añade.

## Fuentes

- [Calendario de la Fed](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) y sus páginas
  históricas de 2016 a 2020.
- Archivos de la BLS: [inflación](https://www.bls.gov/bls/news-release/cpi.htm) y
  [empleo](https://www.bls.gov/bls/news-release/empsit.htm). Son las fechas de publicación real; solo se conoce
  un cambio de calendario en el periodo evaluado, el del cierre del gobierno de 2025.

## Reproducir

```bash
python -m cuantitative_trading.market_type.anticipate --prices /mnt/project-files/data/daily/yahoo \
    --bars /mnt/project-files/data/bars/alpaca/5m --vix /mnt/project-files/data/daily/futuros \
    --out results/anticipar-agitacion
```
