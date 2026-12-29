# ¿Ir en corto cuando el mercado está agitado?

Las secciones hasta "Criterios" se escribieron y subieron antes de calcular ningún resultado.

## Pregunta

En los periodos agitados, ¿conviene quedarse en efectivo o tomar una parte en corto? Con 1000 USD el
corto se hace comprando un ETF inverso: **SH** contra SPY y **PSQ** contra QQQ.

## Qué se compara

El aviso de agitado no cambia (`riesgo-por-agitacion.md`): volatilidad de 20 sesiones por encima del
percentil 67 de su historia. En calma, todas las versiones tienen el 100 % en el índice.

| Versión | En agitado |
|---|---|
| Mitad (ya probada, solo referencia) | 50 % índice, 50 % efectivo |
| **Efectivo** | 100 % efectivo |
| **Corto (principal)** | 50 % ETF inverso, 50 % efectivo |
| **Corto con tendencia** | Como corto si el índice cerró bajo su media de 200 sesiones; si no, efectivo |

Son 3 versiones × 2 símbolos = **6 intentos nuevos** (174 + 6 = 180).

- Precios **reales** de SH y PSQ, que incluyen sus gastos y su desgaste, desde el 2006-06-22 hasta el
  2025-10-28.
- Decisión al cierre, compra en la apertura siguiente, margen de 10 puntos antes de reajustar, efectivo en
  letras del Tesoro, sin comisión. Costo de 2 puntos básicos en el índice y 3 en el ETF inverso; se
  repite con 10 en ambos.
- **Repetición larga**, desde 1995 en SPY y 2001 en QQQ, con un ETF inverso **simulado**: el contrario del
  rendimiento diario, más dos veces el interés, menos 0,9 % anual. Sirve de apoyo, no decide.
- **Gastos y desgaste:** diferencia anual entre el ETF real y el contrario exacto del índice.

## Criterios, fijados de antemano

Cada versión en corto se compara con **efectivo**, porque solo difieren en la parte corta. Deben cumplirse
en SPY **y** en QQQ con los ETF reales.

- **El corto aporta:** la diferencia de Sharpe tiene el intervalo del 95 % por encima de cero (bootstrap de
  bloques de 63 sesiones) y la caída máxima no es mayor.
- **El corto perjudica:** el intervalo queda por debajo de cero en ambos.
- En otro caso, no hay prueba de que aporte y se prefiere el efectivo, que es más simple.
- Los umbrales no se ajustan después. Nada desde el 2025-10-29 se usa.

## Resultados

Protocolo en el commit `fb25a33`. ETF reales, 2006-06-22 a 2025-10-28, netos de costos.

| Versión | Anual SPY | Sharpe SPY | Caída SPY | Anual QQQ | Sharpe QQQ | Caída QQQ |
|---|---|---|---|---|---|---|
| Siempre 100 % | 11,3 % | 0,57 | 55,2 % | 16,5 % | 0,73 | 53,4 % |
| Mitad | 10,2 % | 0,69 | 34,2 % | 16,4 % | 0,86 | 40,0 % |
| Efectivo | 8,7 % | 0,70 | 15,2 % | 15,8 % | 0,90 | 28,1 % |
| **Corto** | 6,1 % | 0,39 | 25,5 % | 14,0 % | 0,74 | 27,2 % |
| Corto con tendencia | 6,7 % | 0,44 | 24,5 % | 14,5 % | 0,78 | 27,2 % |

| Diferencia de Sharpe frente a efectivo | SPY, IC 95 % | QQQ, IC 95 % |
|---|---|---|
| Corto | −0,31 [−0,51; −0,11] | −0,17 [−0,32; −0,01] |
| Corto con tendencia | −0,26 [−0,45; −0,07] | −0,13 [−0,24; +0,00] |

- **Corto: perjudica**, según el criterio fijado, en ambos símbolos.
- **Corto con tendencia: no hay prueba de que aporte.** Perjudica en SPY; en QQQ el intervalo toca el cero.
- Con costos de 10 puntos básicos y en la repetición larga simulada las diferencias tienen el mismo signo.

**Por qué:** en los días agitados el índice subió de media un 14,8 % anual en SPY y un 12,6 % en QQQ. La
agitación junta las caídas con los rebotes más fuertes, y el aviso no distingue unos de otros.

**Desgaste:** en los días agitados, el vaivén por sí solo le restó al ETF unos 4,5 puntos anuales en SPY y
6,8 en QQQ, medidos como media simple menos crecimiento compuesto. No es un costo de gestión: afecta a todo
lo que se mueve mucho. Los gastos (cerca del 0,9 % anual) quedan más que cubiertos por el interés que cobra
el fondo. El problema principal fue la dirección, no el ETF.

**Límite:** la versión en efectivo parece buena en este periodo, pero no se ha comparado con una cantidad
fija igual en promedio, y en la repetición larga su caída máxima es del 36 % en SPY y del 64 % en QQQ. No
queda aprobada.

## Reproducir

```bash
python -m cuantitative_trading.market_type.shorting --prices /mnt/project-files/data/daily/yahoo \
    --out results/corto-agitacion
```
