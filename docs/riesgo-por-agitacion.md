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

## Resultados

Protocolo en el commit `510dfe8`. SPY desde febrero de 1995 y QQQ desde marzo de 2001, hasta el
2025-10-28. Momentum desde 2016.

### Varios días: mejora las peores rachas, pero no cumple todo

"Fija" es la misma inversión media, sin mirar la agitación.

| Regla | Inversión media | Anual (fija) | Sharpe (fija) | Peores rachas (fija) | Mejora, IC 95 % | Caída máxima (fija) | p |
|---|---|---|---|---|---|---|---|
| Dos niveles, SPY | 81 % | 9,4 % (10,0 %) | 0,58 (0,53) | −7,1 % (−8,9 %) | [0,7; 3,2] | 40,1 % (48,6 %) | 0,086 |
| Dos niveles, QQQ | 92 % | 12,1 % (12,4 %) | 0,59 (0,56) | −11,4 % (−12,8 %) | [0,1; 3,1] | 62,4 % (56,8 %) | 0,965 |
| Gradual, SPY | 81 % | 9,2 % (10,0 %) | 0,58 (0,53) | −7,1 % (−8,9 %) | [0,5; 3,7] | 41,6 % (48,7 %) | 0,119 |
| Gradual, QQQ | 91 % | 12,1 % (12,4 %) | 0,59 (0,56) | −11,3 % (−12,7 %) | [0,2; 2,8] | 58,7 % (56,3 %) | 0,555 |

- **Reduce el riesgo: no cumple.** Las peores rachas mejoran en ambos símbolos, pero la caída máxima no
  llega a p < 0,05 en ninguno y en QQQ empeora.
- **Sale gratis: cumple** en Sharpe. En dinero gana algo menos que la cantidad fija.
- **Mejora la rentabilidad por riesgo: no cumple.** El intervalo del Sharpe incluye el cero.
- Con costos de 10 puntos básicos o efectivo al 0 % las conclusiones no cambian.

**Decisión según los criterios: no se adopta.**

### Otros mercados

Las peores rachas mejoran con el intervalo sobre cero en IWM, EFA y EEM con las dos reglas; en GLD y TLT,
solo con la gradual y por poco. La caída máxima baja con p < 0,05 en IWM, EFA y EEM (por ejemplo, IWM pasa
de 53 % a 38 %), no en GLD ni TLT. El Sharpe no mejora con claridad en ninguno.

### Dentro del día: sin efecto claro

Ninguna regla mejora las peores rachas con el intervalo sobre cero, en ningún símbolo. "Víspera" en QQQ baja
la caída máxima de 4,4 % a 3,4 % (p = 0,002), pero en SPY no (p = 0,17). **No se adopta.**

### Por qué falló en QQQ (mirado después, no cambia el veredicto)

La regla compara con la historia del propio ETF, y QQQ nació en 1999. En 2001 toda su historia era muy
agitada, así que aquella crisis le parecía normal. En los episodios posteriores a 2011 la regla lo hizo mejor.
Desde 2003 la caída máxima sería de 40 % frente a 50 %. Corregir la regla ahora sería ajustarla a lo ya visto:
hace falta otra prueba, fijada antes y en mercados que aún no se han mirado.

## Reproducir

```bash
python -m cuantitative_trading.market_type.sizing --prices /mnt/project-files/data/daily/yahoo \
    --bars /mnt/project-files/data/bars/alpaca/5m --out results/riesgo-agitacion
```
