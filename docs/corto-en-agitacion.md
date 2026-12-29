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
