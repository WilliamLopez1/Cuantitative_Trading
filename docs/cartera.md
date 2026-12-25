# Cartera de sistemas

Prueba la idea central de Iván Scherman: no buscar un sistema ganador, sino juntar varios poco
correlacionados con el riesgo repartido. Sus sistemas no son públicos, así que aquí se usan las dos
reglas que el proyecto ya tiene, **sin cambiarles nada**.

## Plan, fijado antes de ver resultados

**Reglas.** Momentum intradía `noise_L14_k1_vwap` ([backtest.md](backtest.md)) y retroceso de varios
días `retroceso_d3_t200` ([scherman.md](scherman.md)).

**Mercados.** QQQ, oro (GLD), petróleo (USO) y bonos largos (TLT). SPY queda fuera porque se mueve casi
igual que QQQ. En oro, petróleo y bonos nadie del proyecto ha probado nada antes.

**Carteras.** Cada regla en cada mercado es un "sistema".

| Cartera | Sistemas | Reparto |
|---|---|---|
| `nucleo_riesgo` | 2, solo QQQ | Riesgo igualado |
| `nucleo_iguales` | 2, solo QQQ | Mismo dinero |
| `cartera_riesgo` (**principal**) | 8, cuatro mercados | Riesgo igualado |
| `cartera_iguales` | 8, cuatro mercados | Mismo dinero |
| `nuevos_riesgo` | 6, sin QQQ | Riesgo igualado |

`nuevos_riesgo` es la prueba más limpia: las reglas se eligieron sin haber visto esos mercados.

**Riesgo igualado.** El peso es inverso a la volatilidad de una posición abierta: la de la sesión
(apertura a cierre) para momentum y la de cierre a cierre para retroceso, exponencial con vida media de
20 sesiones y solo con datos anteriores. No se usa la volatilidad de la ganancia del sistema, porque un
sistema parado parecería no tener riesgo y recibiría demasiado dinero. Los pesos suman 1, sin
apalancamiento, y una posición abierta conserva el peso con que se compró.

**Costos.** Cada sistema se simula con su parte de 100 000 USD, de modo que pagan el mínimo por orden.

**Periodo.** Alpaca 5 minutos, hasta el 2025-10-28; las primeras 200 sesiones solo calientan medias. El
periodo reservado (desde el 2025-10-29) no se lee.

**Intentos.** El proyecto lleva 74. Se suman 11: cinco carteras y seis sistemas en mercados nuevos.
Total: **85**.

**Qué cuenta como éxito de la principal.** Todo a la vez:

1. El validador la acepta sobre el exceso, que resta a cada sistema su exposición media al mercado.
2. Su Sharpe supera al de momentum en QQQ solo, con el intervalo del 95 % de la diferencia sobre cero.
3. `nuevos_riesgo` tiene un Sharpe del exceso positivo, con el intervalo del 95 % sobre cero.
4. Resiste la prueba de Scherman: con ruido del 10 % y 20 % del rango de cada barra (20 repeticiones
   por nivel) el Sharpe mediano conserva al menos el 70 % del original, y con cada parámetro movido
   ±20 % sigue siendo positivo.

Las diez combinaciones vecinas del punto 4 son diagnóstico y no pueden elegirse aunque salgan mejor.
