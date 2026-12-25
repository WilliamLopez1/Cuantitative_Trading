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

El plan de arriba se subió en el commit `aed0602`, antes de la primera ejecución. Después solo cambió
una cosa: la comparación con momentum en QQQ usaba por error la versión con un octavo del capital, que
paga más costos. Ahora usa todo el capital. La corrección perjudica a las carteras.

## Resultados: 2016-10-19 a 2025-10-28 (2269 sesiones)

Netos de costos y reinvirtiendo, sobre 100 000 USD. "Caída mala" es el percentil 95 de la peor caída
en 2000 historias remuestreadas. "Exceso" es el Sharpe tras restar la misma exposición al mercado, con
su intervalo del 95 % sin corregir por intentos.

| Cartera | Anual | Sharpe | Peor caída | Caída mala | Exceso | Sharpe menos momentum QQQ |
|---|---|---|---|---|---|---|
| `nucleo_riesgo` | 6,1 % | 1,12 | 7,4 % | 9,7 % | 0,94 [0,38; 1,49] | 0,15 [−0,19; 0,49] |
| `nucleo_iguales` | 6,0 % | 1,10 | 7,1 % | 9,9 % | 0,90 [0,34; 1,47] | 0,14 [−0,26; 0,53] |
| `cartera_riesgo` (principal) | 0,9 % | 0,58 | 5,7 % | 5,2 % | 0,35 [−0,25; 0,93] | −0,38 [−0,97; 0,19] |
| `cartera_iguales` | 1,3 % | 0,61 | 4,0 % | 6,2 % | 0,40 [−0,18; 0,99] | −0,35 [−0,93; 0,24] |
| `nuevos_riesgo` | −0,2 % | −0,11 | 8,8 % | 10,5 % | −0,27 [−0,93; 0,36] | −1,08 [−1,92; −0,24] |
| Momentum QQQ solo | 7,6 % | 0,96 | 10,5 % | 14,7 % | | |
| Comprar y mantener QQQ | 20,5 % | 0,93 | 35,6 % | | | |

Cada sistema por separado, con un octavo del capital:

| Mercado | Momentum: anual / Sharpe | Retroceso: anual / Sharpe |
|---|---|---|
| QQQ | 5,7 % / 0,74 | 3,9 % / 0,54 |
| Oro (GLD) | −1,7 % / −1,36 | 3,4 % / 0,65 |
| Petróleo (USO) | −1,5 % / −0,18 | 0,4 % / 0,09 |
| Bonos (TLT) | −1,6 % / −1,38 | 0,9 % / 0,28 |

## Conclusiones

- **La cartera principal no cumple el plan.** Falla los puntos 1, 2 y 3. Solo pasa el 4: con ruido
  conserva el 91 % (10 %) y el 88 % (20 %) del Sharpe, y las diez combinaciones vecinas son positivas.
- **El fallo es momentum fuera de QQQ.** Sin costos gana cerca de un 1 % anual en oro y bonos y
  pierde en petróleo; los costos se llevan más. En los tres saltó el límite de caída del 20 % (oro y
  bonos en 2017, petróleo en 2020) y el sistema quedó parado. Diversificar con sistemas que pierden no ayuda.
- **El núcleo de QQQ es lo mejor hasta ahora**: baja la peor caída del 10,5 % al 7,4 % a cambio de
  ganar 6,1 % en vez de 7,6 % al año. **Validador: DESCARTAR**, porque el Sharpe deflactado con 85
  intentos es 0,64 (se pide > 0,95). Sí pasa SPA (p = 0,0085) y walk-forward (0,97 [0,49; 1,48]), pero
  las dos reglas se habían elegido viendo ya estas fechas en QQQ, así que esas dos pruebas son optimistas.
- **Igualar el riesgo apenas cambia algo** frente a repartir el mismo dinero.
- **La correlación entre las reglas es casi cero** en todos los mercados, salvo momentum en oro y bonos
  (0,32). La idea de combinar es válida; faltan sistemas que ganen por sí mismos.
- Retroceso fue positivo en los cuatro mercados, pero ninguno por separado es concluyente en el exceso.

## Límites

- El peor tramo del petróleo (2020-04-21, 22 y 24) está fuera porque los datos venían incompletos.
- Los costos se ajustaron para SPY y QQQ; en USO y TLT el deslizamiento real puede ser mayor.
- Sin dividendos ni intereses del efectivo. Afecta sobre todo a comprar y mantener TLT.
- La suma de pesos llega a 1,04 algún día, porque una posición abierta conserva su peso de compra.

## Reproducir

```bash
python -m cuantitative_trading.backtest.portfolio \
    --bars /mnt/project-files/data/bars/alpaca/5m --out results/cartera
python -m cuantitative_trading.backtest.portfolio \
    --bars /mnt/project-files/data/bars/alpaca/5m --out results/cartera --noisy 20 --workers 3
```
