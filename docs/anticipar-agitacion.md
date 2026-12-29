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
