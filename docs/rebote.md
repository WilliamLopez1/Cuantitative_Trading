# Rebote de pocos días en ETF de acciones

Tercera pieza de la [cartera](cartera.md), pensada para [1000 USD](capital-1000.md): solo compra, admite
fracciones y opera poco.

## Plan, fijado antes de ver resultados

### Hipótesis

Las acciones tienden a rebotar en pocos días. Sale de dos indicios propios: con datos anteriores a 2016,
SPY hizo lo contrario de su tendencia de 5 días ([tendencia.md](tendencia.md)), y la regla de retroceso ganó
algo en SPY y QQQ ([scherman.md](scherman.md)). También la usa Scherman para el S&P 500.

Como la idea nació mirando SPY, QQQ, IWM, EFA y EEM, **esos cinco no se usan**. Se prueba en mercados que
el proyecto no ha mirado nunca.

### Datos

Precios diarios de Yahoo ajustados por dividendos, hasta el 2025-10-28. El periodo reservado no se descarga.

- **Principal:** los nueve sectores de EE. UU. con historia desde 1998 (XLB, XLE, XLF, XLI, XLK, XLP, XLU,
  XLV, XLY).
- **Réplica:** 17 ETF de países con historia desde 1996 (EWA, EWC, EWD, EWG, EWH, EWI, EWJ, EWK, EWL, EWM,
  EWN, EWO, EWP, EWQ, EWS, EWU, EWW).

Periodo: 2001-05 a 2025-10-28, desde que los precios van en centavos.

### Regla

Es `retroceso_d3_t200` sin tocar nada: compra en la apertura siguiente a tres cierres seguidos a la baja, si
el precio está sobre su media de 200 sesiones, y vende en la apertura siguiente a cerrar sobre la media de 5.
Cada sector recibe un noveno del capital. Costos de [capital-1000.md](capital-1000.md): sin comisión.

| Variante | Cambio |
|---|---|
| `rebote` (**principal**) | Ninguno |
| `rebote_media_creciente` | La media de 200 tiene que subir, como lo define Scherman |
| `rebote_salida_rsi` | Vende cuando el RSI de 4 sesiones supera 55, salida que él cita |
| `rebote_4_huecos` | Hasta cuatro posiciones del 25 %; entran antes los sectores que más han caído |

El proyecto lleva 105 intentos; con estos cuatro, **109**.

### Qué cuenta como éxito de la principal

El exceso resta la misma exposición media a cada mercado.

- **Aprobada:** el validador la acepta con 109 intentos.
- **Candidata** a dinero ficticio, si cumple todo:
  1. Sharpe del exceso con el intervalo del 95 % sobre cero y p < 0,05 al desplazar la señal en el tiempo.
  2. La misma regla en los 17 países tiene exceso positivo y p < 0,10.
  3. Exceso positivo en las dos mitades (antes y después de agosto de 2013).
  4. Sharpe neto positivo con el triple de costos y exceso positivo con los seis vecinos (2 o 4 caídas,
     medias de 160 o 240, salida sobre la media de 4 o 6).
  5. A medias con el núcleo de 1000 USD, sube su Sharpe.
- **Descartada:** cualquier otro caso.
