# Tendencia lenta en oro, petróleo y bonos

Segunda pieza de la [cartera de sistemas](cartera.md). El núcleo de QQQ gana con movimientos de horas y
rebotes de días; se busca algo que gane con los de meses.

## Plan, fijado antes de ver resultados

### Hipótesis

Lo que ha subido más que el efectivo en los últimos meses tiende a seguir haciéndolo, y al revés. No
sale de nuestros datos: la documentaron [Moskowitz, Ooi y Pedersen (2012)][1] en 58 mercados y
[Hurst, Ooi y Pedersen][2] en 67 desde 1880.

[1]: https://doi.org/10.1016/j.jfineco.2011.11.003
[2]: https://fairmodel.econ.yale.edu/ec439/hurst.pdf

### Datos

Precios diarios de Yahoo, ajustados por dividendos, hasta el 2025-10-28. El periodo reservado (desde el
2025-10-29) ni se descarga.

| Mercado | Serie | Desde |
|---|---|---|
| Oro | Futuro GC=F y, desde noviembre de 2004, GLD | 2000-08 |
| Petróleo | USO | 2006-04 |
| Bonos largos | Fondo VUSTX y, desde julio de 2002, TLT | 1986-05 |

Comprobado antes de usarlos, sin calcular ninguna estrategia: GLD, USO y TLT coinciden con los cierres
de Alpaca desde 2016 (diferencia mediana de 0,01 a 0,02 %), VUSTX tiene una correlación mensual de 0,99
con TLT, y el futuro del oro de 0,996 con GLD. No se usa el futuro del petróleo: la serie continua no
descuenta el costo de pasar de un contrato a otro, que en petróleo es enorme.

Todo se mide como **exceso sobre el interés del efectivo** (letra a 13 semanas), porque ganar lo mismo
que una letra no es ventaja.

### Paso 2: medir cada mercado

Antes de la regla, con datos **anteriores a 2016**: ¿el signo del exceso de los últimos 5, 21, 63 y 252
días anticipa el de los días siguientes? Se mide en los tres mercados y en otros 13 ETF (SPY, EFA, EEM,
IWM, SLV, DBB, DBA, UNG, IEF, FXE, FXY, FXB, FXA).

El contraste desplaza las posiciones en el tiempo cientos de veces. Conserva la exposición y las
subidas del mercado y solo rompe la coincidencia entre señal y fecha.

**Pasa** si, a 252 días, el conjunto es positivo en los dos grupos y p < 0,10 en al menos uno.

### Regla

- El último día de cada mes, para cada mercado: media de los signos del exceso a 1, 3 y 12 meses (21, 63
  y 252 sesiones). Positiva, compra; negativa, vende en corto.
- Tamaño inverso a la volatilidad (vida media de 60 sesiones). Sin apalancamiento.
- Se ejecuta al cierre del día siguiente.
- Costos: 0,03 % de lo negociado, mínimo de 1 USD por orden sobre 100 000 USD y 1 % anual por el
  préstamo de los cortos.

Cuatro variantes: `tendencia` (**principal**), `tendencia_sin_cortos`, `tendencia_12m` y
`tendencia_12m_sin_cortos`. El proyecto lleva 99 intentos; con ellas, **103**.

Periodo de la prueba: 2001-09 a 2025-10-28, desde que hay dos mercados con un año de historia.

### Qué cuenta como éxito de la principal

- **Aprobada:** el validador la acepta con 103 intentos.
- **Candidata:** no la acepta, pero cumple todo esto. Solo da derecho a seguirla con dinero ficticio.
  1. Pasa el paso 2.
  2. Sharpe neto de al menos 0,30, y p < 0,05 en el contraste por desplazamiento.
  3. La misma regla en los otros 13 mercados tiene Sharpe positivo y p < 0,10.
  4. Conserva al menos el 70 % del Sharpe con ruido del 10 y 20 % de la volatilidad diaria (mediana de 20
     repeticiones), y es positiva con cada cambio de ±20 % en plazos o volatilidad, otro día del mes
     (+5, +10, +15 sesiones) o dos días más de retraso.
  5. A medias con el núcleo de QQQ (octubre de 2016 a octubre de 2025), sube el Sharpe del núcleo y baja
     su peor caída.
- **Descartada:** cualquier otro caso.

Los vecinos del punto 4 son diagnóstico y no pueden elegirse.

**Potencia, calculada antes.** Si el Sharpe verdadero fuera 0,4, el promedio histórico por mercado, 24
años darían un estadístico t cercano a 2 y la prueba lo detectaría al 5 % unas 6 de cada 10 veces. Un
"no" sería información, no una demostración de que la tendencia no existe.

El plan de arriba se subió en el commit `8131911`, antes de medir nada. No cambió después.

## Resultados

### Paso 2: pasa

Sharpe de seguir el signo del pasado, con datos anteriores a 2016 y sin costos. Entre paréntesis, p del
contraste por desplazamiento.

| Plazo | Oro | Petróleo | Bonos | Los tres | Otros 13 |
|---|---|---|---|---|---|
| 5 días | 0,42 (0,07) | 0,36 (0,15) | −0,32 (0,97) | −0,20 (0,55) | −0,62 (0,98) |
| 21 días | 0,19 (0,25) | 0,47 (0,09) | 0,08 (0,43) | 0,12 (0,15) | 0,15 (0,10) |
| 63 días | 0,11 (0,42) | 0,79 (0,02) | 0,21 (0,20) | 0,21 (0,06) | 0,27 (0,03) |
| 252 días | 0,65 (0,01) | 0,29 (0,26) | 0,06 (0,78) | 0,22 (0,28) | 0,60 (0,02) |

- **En meses hay tendencia**, sobre todo en el grupo amplio.
- **En días, las acciones hacen lo contrario.** SPY tiene −0,77 a 5 días (p = 1,00): tiende a rebotar. Es lo
  que Scherman afirma del S&P 500 y explica por qué la regla de retroceso encaja en acciones.

### Regla: 2001-09-04 a 2025-10-28, neta y sobre el efectivo

| Serie | Anual | Sharpe | Peor caída | p por desplazamiento |
|---|---|---|---|---|
| `tendencia` (principal) | 1,0 % | 0,16 [−0,23; 0,54] | 24,7 % | 0,32 |
| `tendencia_sin_cortos` | 1,9 % | 0,31 [−0,08; 0,70] | 20,4 % | 0,45 |
| `tendencia_12m` | 1,2 % | 0,16 [−0,24; 0,56] | 33,2 % | 0,43 |
| `tendencia_12m_sin_cortos` | 3,4 % | 0,42 [0,02; 0,82] | 20,5 % | 0,36 |
| Principal en otros 13 mercados | 1,6 % | 0,27 [−0,13; 0,65] | 17,7 % | 0,08 |

| Criterio de candidata | Resultado | ¿Cumple? |
|---|---|---|
| 1. Paso 2 | p = 0,02 en los otros 13 | Sí |
| 2. Sharpe ≥ 0,30 y p < 0,05 | 0,16 y 0,32 | No |
| 3. Réplica positiva y p < 0,10 | 0,27 y 0,08 | Sí |
| 4. Ruido y vecinos | 0,17 y 0,16 con ruido; vecinos entre 0,11 y 0,35 | Sí |
| 5. Mejora el núcleo | Sharpe de 1,12 a 0,66 y caída de 7,4 a 8,1 % | No |

**Veredicto: DESCARTADA.** El validador también la rechaza (Sharpe deflactado 0,40 con 103 intentos).

- **La tendencia existe, pero tres mercados no bastan para cobrarla.** La réplica con 13 es algo mejor. Los
  estudios que la respaldan usan decenas de futuros.
- **Comprar oro ya ganaba.** Las variantes sin cortos parecen mejores, pero al quitar la exposición media
  su ventaja es nula (Sharpe de −0,04 y 0,03).
- **Desde 2016 apenas gana**: el Sharpe de la principal es 0,08, frente a 0,21 antes.
- Decidir a mitad de mes habría dado un Sharpe de 0,32 a 0,35. Es diagnóstico: muestra cuánto depende el
  resultado del día elegido, y no puede escogerse.

## Reproducir

```bash
python -m cuantitative_trading.backtest.trend download --prices data/daily/yahoo
python -m cuantitative_trading.backtest.trend measure --prices data/daily/yahoo --out results/tendencia
python -m cuantitative_trading.backtest.trend run --prices data/daily/yahoo --out results/tendencia \
    --core results/cartera/returns_variants.csv
```
