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

El plan de arriba se subió en el commit `29bb435`, antes de la primera ejecución.

## Resultados: 2001-05-01 a 2025-10-28

| Serie | Anual | Sharpe | Peor caída | Exceso | p por desplazamiento |
|---|---|---|---|---|---|
| `rebote` (principal) | 2,2 % | 0,59 | 12,0 % | 0,31 [−0,08; 0,69] | 0,012 |
| `rebote_media_creciente` | 2,1 % | 0,46 | 13,9 % | 0,23 [−0,16; 0,60] | 0,016 |
| `rebote_salida_rsi` | 2,6 % | 0,56 | 16,2 % | 0,27 [−0,11; 0,64] | 0,017 |
| `rebote_4_huecos` | 3,6 % | 0,55 | 14,4 % | 0,24 [−0,14; 0,60] | 0,023 |
| Principal en 17 países | 1,2 % | 0,38 | 8,8 % | 0,12 [−0,24; 0,48] | 0,069 |
| Los nueve sectores siempre comprados | 9,4 % | 0,58 | 52,6 % | | |

La principal hizo 1693 operaciones, acertó el 69 % y ganó de media un 0,35 % en cada una. Solo tiene
invertido el 11 % del capital de media.

| Criterio de candidata | Resultado | ¿Cumple? |
|---|---|---|
| 1. Intervalo sobre cero y p < 0,05 | Desde −0,08; p = 0,012 | **No**, falla el intervalo |
| 2. Réplica en países | 0,12 y p = 0,069 | Sí |
| 3. Dos mitades | 0,36 y 0,26 | Sí |
| 4. Costos y vecinos | 0,28 con el triple; vecinos entre 0,16 y 0,33 | Sí |
| 5. Mejora el núcleo | De 0,84 a 0,86, dentro del ruido | Sí, por muy poco |

**Veredicto: DESCARTADA con las reglas fijadas**, y es la pieza con mejor apoyo hasta ahora. El validador
también la rechaza (SPA p = 0,083 y Sharpe deflactado 0,85 con 109 intentos). Los criterios no se cambian
después de ver el resultado.

- **El efecto parece real y pequeño.** Aparece en ocho de nueve sectores con ganancia neta, en los países, en
  las dos mitades y con todos los parámetros vecinos.
- **Apenas añade al núcleo**, que ya contiene la misma regla en QQQ: su correlación es de 0,34.
- Las salidas y la tendencia que cita Scherman no mejoran la versión original.

## Reproducir

```bash
python -m cuantitative_trading.backtest.rebound download --prices data/daily/yahoo
python -m cuantitative_trading.backtest.rebound run --prices data/daily/yahoo --out results/rebote \
    --core results/capital-1000/returns_variants.csv
```
