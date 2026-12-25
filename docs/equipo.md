# Cartera completa al estilo Scherman

Las pruebas anteriores juzgaban reglas sueltas. Scherman no trabaja así: junta cerca de 200 «vectores»
(una lógica, en un mercado y en una dirección) y lo que gestiona es el conjunto. Aquí se prueba **el proceso
entero**: crear muchos vectores, elegirlos, repartir el riesgo y apagarlos.

## Plan, fijado antes de ver resultados

### Datos

Yahoo encadena futuros sin ajustar. `backtest/futures.py` localiza cada cambio de contrato con las reglas de
vencimiento y elimina ese salto. Comprobado antes de probar ninguna regla: el volumen y el salto coinciden con
la fecha calculada en los 27 mercados, y la serie semanal se parece a la del ETF equivalente entre 0,84 y 0,99.

- 27 futuros desde septiembre de 2000 (platino y paladio desde 2010, porque antes repiten precios).
- Volatilidad: el ETF VIXY desde 2011, porque no hay historia gratuita del futuro del VIX.
- Tres pares con el riesgo igualado: gasóleo contra petróleo, oro contra plata, bono a 30 contra 10 años.
- Hasta el 2025-10-28. El periodo reservado no se descarga.

### Vectores: 8 lógicas × 2 direcciones × 31 series = 496

| Lógica | Entra (lado comprador) | Sale | Stop | Máximo |
|---|---|---|---|---|
| `ruptura_lenta` | Cierre mayor que los 50 anteriores | Menor que los 25 anteriores | 5 | 250 sesiones |
| `ruptura_media` | Mayor que los 20 anteriores | Menor que los 10 anteriores | 4 | 60 |
| `ruptura_rapida` | Mayor que los 10 anteriores | Menor que los 5 anteriores | 3 | 20 |
| `rebote_caidas` | Tres caídas seguidas con la media de 200 subiendo | Sobre la media de 5 | 4 | 10 |
| `rebote_rsi` | RSI de 4 menor que 25 | RSI de 4 mayor que 55 | 4 | 10 |
| `rebote_bandas` | Dos desviaciones bajo la media de 20 | Sobre la media de 20 | 4 | 20 |
| `golpe_seguir` | Subida de más de dos veces lo normal | A las 5 sesiones | 3 | 5 |
| `golpe_contra` | Caída de más de dos veces lo normal | A las 5 sesiones | 3 | 5 |

El lado vendedor es el espejo. El stop se mide en veces la volatilidad diaria (exponencial de 20 sesiones) y
se comprueba al cierre. Todo se decide al cierre y se opera en la apertura siguiente.

### Proceso, cada enero y solo con el pasado (2006 a 2025)

1. **Idea desnuda:** al menos 20 operaciones y factor de beneficio de 1,30 sin stop, después de costos.
2. **Con stop** sigue ganando.
3. **Ruido:** con los precios que ve la señal alterados un 15 % de su volatilidad (tres copias), conserva al
   menos la mitad de la ganancia.
4. **Vecinos:** con todos los parámetros un 20 % mayores y menores gana en ambos casos, y de media conserva
   la mitad.
5. **Riesgo igualado:** cada operación se dimensiona por la volatilidad de su mercado.
6. **Reparto:** más peso a la ventaja (acercada a la mitad hacia la media del grupo) y menos a lo que se
   parece a otros. Ninguno supera el triple del peso medio.
7. **Conjunto:** volatilidad buscada del 10 % anual y freno proporcional a la caída (al 10 % de caída, la
   mitad de exposición; nunca menos de un cuarto).
8. **Apagado:** un vector se retira hasta enero si la media de sus últimas 30 operaciones es peor que el 1 %
   de las simulaciones Monte Carlo de su pasado.

### Qué viene de él y qué es nuestro

- **De él:** el equipo de vectores en ambas direcciones, casi todos esos mercados, los tres pares, elegir según
  el comportamiento de cada mercado, el factor de 1,30, el ruido y los vecinos del 10 al 20 %, el stop, las dos
  capas de reparto y la vigilancia por 30 operaciones y Monte Carlo. También la regla de tres caídas (que dice
  no usar), el RSI de 4 con salida en 55 y las bandas, que cita como herramientas.
- **Nuestro:** los parámetros concretos, las rupturas de precio, los golpes, exigir la mitad de la ganancia, los
  bonos a 10 años y las divisas distintas del yen, la revisión anual y el nivel de riesgo. Él incuba un año con
  dinero real; aquí lo sustituye medir siempre años que la elección no vio.
- **Lo que falta frente a él:** plazos de horas (solo hay barras diarias), cacao, opciones y sus propias reglas,
  que no publica.

### Costos

Un tick por lado (de 2 a 6 en los mercados con poca liquidez) y 2,50 USD de comisión por contrato. Mantener al
cambiar de contrato paga otros dos lados. Los resultados son rendimientos sobre el efectivo.

### Hipótesis y criterio

**La cartera elegida cada año solo con el pasado gana dinero en los años siguientes, y gana más de lo que
ganaría el mismo proceso en mercados sin patrones.**

- **Mercados sin patrones:** se barajan los días, los mismos para todos los mercados a la vez, y se repite el
  proceso completo 500 veces. Conserva la subida de fondo, el parecido entre mercados y las épocas de calma y
  tensión. Así la suerte de elegir entre 496 vectores está dentro de la comparación.
- **Candidata**, si cumple todo: (1) intervalo del 95 % del Sharpe sobre cero; (2) p < 0,05 contra los mercados
  barajados; (3) positiva en las dos mitades (2006 a 2015 y 2016 a 2025); (4) positiva con el doble de costos y
  también operando un día más tarde.
- **Aprobada:** además pasa el validador del proyecto.
- **Descartada:** cualquier otro caso.

Intentos: 109 anteriores, más el proceso principal (`equipo`) y dos controles: `equipo_pesos_iguales` (sin el
reparto del paso 6) y `todos_sin_elegir` (los 496, sin filtros). Total, **112**. Los 496 vectores no se cuentan
uno a uno porque ninguno se elige mirando el resultado: los elige el proceso, y el barajado lo mide.

**Contaminación conocida:** el rebote en índices y la tendencia en oro, petróleo y bonos ya se habían mirado en
este proyecto. Los demás mercados y pares, no.

### Después, y solo como cálculo

Qué capital haría falta para operar la cartera con los contratos más pequeños, y qué queda con 1000 USD en ETF,
solo comprando y sin apalancamiento.
