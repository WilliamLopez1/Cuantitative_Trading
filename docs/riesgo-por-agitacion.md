# Invertir menos cuando el mercado está agitado

Las secciones hasta "Criterios" se escribieron y subieron antes de calcular ningún resultado.

## Pregunta

La agitación se anticipa con una regla simple (`tipo-de-mercado.md`). ¿Reducir la inversión cuando la
regla avisa evita caídas, más de lo que se evitaría invirtiendo **siempre** menos?

La comparación justa es contra una **cantidad fija igual a la inversión media de la regla**. Invertir la
mitad siempre también reduce las caídas, y no requiere ningún modelo.

## Varios días: SPY y QQQ, solo compras

- Agitado: la volatilidad de 20 sesiones supera el percentil 67 de su historia hasta ese día.
- **Dos niveles (principal):** 100 % invertido en calma y 50 % en agitado.
- **Gradual:** `mín(100 %, mediana histórica de la volatilidad / volatilidad actual)`.
- Se decide al cierre y se opera en la apertura siguiente, solo si la inversión se aleja más de 10
  puntos del objetivo. Lo no invertido rinde como las letras del Tesoro a 3 meses.
- Costo de 2 puntos básicos por importe negociado; se repite con 10 y con efectivo al 0 %.
- Sin apalancamiento, sin cortos, sin comisión y con fracciones: viable con 1000 USD.
- Desde que hay 500 sesiones de historia hasta el 2025-10-28. Repetición sin cambios en EFA, EEM, IWM,
  GLD y TLT.

## Dentro del día: momentum en SPY y QQQ

- Base: `noise_L14_k1_vwap`, solo compras, sin comisión y con spread, deslizamiento y tasas. Se quitan los
  cortes por pérdida del motor para que las versiones difieran solo en el tamaño.
- **Mediodía (principal):** si a las 12:00 la sesión es agitada, mitad de tamaño hasta el cierre.
- **Víspera:** si la regla diaria decía agitado al cierre anterior, mitad de tamaño todo el día.
- Comparación: la misma base multiplicada siempre por el tamaño medio de la regla.

Son 2 reglas × 2 símbolos × 2 horizontes = **8 intentos nuevos** (166 + 8 = 174 en el proyecto).

## Medidas

- **Peores rachas:** media del 5 % peor de los rendimientos a 20 sesiones. Es la que decide, porque la
  caída máxima es un solo episodio.
- **Caída máxima**, y con qué frecuencia la mejoraría la misma regla aplicada en fechas al azar (5.000
  desplazamientos circulares de la serie de avisos).
- **Sharpe** sobre las letras del Tesoro en varios días, y sobre cero dentro del día.
- Diferencias con intervalos del 95 % por bootstrap de bloques de 63 sesiones, las mismas fechas en ambas.

## Criterios, fijados de antemano

Se aplican a cada regla y horizonte por separado, y deben cumplirse en SPY **y** en QQQ.

- **Reduce el riesgo:** las peores rachas mejoran con el intervalo por encima de cero, y la caída máxima
  es menor con p < 0,05 frente a fechas al azar.
- **Sale gratis:** el Sharpe no es menor que el de la cantidad fija.
- **Mejora la rentabilidad por riesgo:** el intervalo de la diferencia de Sharpe queda por encima de cero.
- Se adopta si reduce el riesgo y sale gratis. Los umbrales (67, 50 %, 20 sesiones) no se ajustan después.
- Nada desde el 2025-10-29 se usa.
