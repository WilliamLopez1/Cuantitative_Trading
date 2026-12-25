# Backtest de momentum intradía

## Cómo ejecutarlo

```bash
python -m cuantitative_trading.backtest.run \
    --bars /mnt/project-files/data/bars/<fuente>/5m --interval 5m --out results/<nombre>
```

Con datos de Yahoo añade `--unreliable-volume`: su volumen no es fiable y se omiten las
variantes que usan VWAP, incluida la principal. Solo se usan las sesiones presentes en todos
los símbolos; las quitadas constan en el manifiesto.

Genera cuatro archivos. Con los mismos datos y código, el resultado es idéntico.

| Archivo | Contenido |
|---|---|
| `returns_variants.csv` | Rendimiento diario neto de **todas** las variantes, una columna por variante |
| `returns_reference.csv` | Lo mismo para las dos referencias |
| `summary.csv` | Métricas, intervalos del 95 %, costos desglosados y total con costos ×0, ×1, ×2 y ×3 |
| `manifest.json` | Huella SHA-256 de los datos, fechas, costos y límites usados |

## Qué se prueba

Las 10 variantes por símbolo están fijadas antes de ver resultados, salvo donde se indica.

- **Zona de ruido** (8 variantes; la principal es 14 sesiones, banda 1,0 y salida por VWAP):
  regla de [Zarattini, Aziz y Barbon (2024)](https://alexandria.unisg.ch/server/api/core/bitstreams/a99aba00-f967-49b3-aceb-f544dc386e0b/content).
  Diferencias con el artículo: sin apalancamiento (allí hasta 4×), sin tamaño según
  volatilidad y con costos por defecto más altos.
- **Primera media hora** (1 variante): regla de
  [Gao, Han, Li y Zhou (2018)](https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414).

- **Mitad y mitad** (1 variante): 50 % comprado y mantenido y 50 % en la regla principal, sin
  apalancamiento, con reequilibrio anual. Se añadió después de ver los resultados de las otras
  nueve, aunque el peso se fijó antes de probarla.

Referencias: comprado toda la sesión cada día (`intraday_long`, mismos costos, sin paradas por pérdidas) y
comprar y mantener (`buy_and_hold`, sin dividendos, por lo que subestima su rendimiento).

## Cómo se evita la información futura

- La señal usa barras cerradas y se ejecuta en la apertura de la barra siguiente.
- El tamaño se calcula con el último cierre conocido, no con el precio de ejecución.
- Cada ejecución repite el cálculo ocultando el futuro y falla si alguna señal cambia.
- El último 20 % de las sesiones queda fuera por defecto (`--holdout`), o el periodo que
  fijen `--dev-end` y `--reserved-end`.

## Supuestos

| Supuesto | Valor | Origen |
|---|---|---|
| Mercado | SPY y QQQ | Elección inicial, sin confirmar |
| Capital | 100 000 USD | Elección inicial, sin confirmar |
| Comisión | 0,005 USD/acción, mínimo 1 USD | [IBKR Pro, tarifa fija](https://www.interactivebrokers.com/en/pricing/commissions-stocks.php) |
| Tasa SEC (ventas) | 20,60 USD por millón | [FINRA, desde el 4 de abril de 2026](https://www.finra.org/sites/default/files/2026-03/Information-Notice-20260317.pdf) |
| Tasa TAF (ventas) | 0,000195 USD/acción | [Fuente secundaria](https://dollarsahead.com/finra-trading-activity-fee/) |
| Spread | 1 centavo | Mínimo habitual; no medido |
| Deslizamiento | 0,5 puntos básicos por orden | Estimación; no medido |
| Exposición máxima | 1× el capital | Elección prudente |
| Pérdida diaria máxima | 1 % | Elección prudente |
| Caída máxima | 20 %, deja de operar | Elección prudente |

## Resultados con histórico largo (Alpaca, 5 minutos)

Desarrollo: 2.469 sesiones, del 4 de enero de 2016 al 28 de octubre de 2025, netas de costos.
El año reservado (29 de octubre de 2025 a 28 de octubre de 2026) no se ha mirado.

| Estrategia | SPY total | SPY Sharpe (95 %) | QQQ total | QQQ Sharpe (95 %) |
|---|---|---|---|---|
| Zona de ruido principal (14, 1,0, VWAP) | +22,8 % | 0,36 (-0,22 a 0,91) | +85,8 % | 0,84 (0,33 a 1,36) |
| Primera media hora | -19,3 % | -1,20 (-2,12 a -0,44) | -19,5 % | -0,94 (-1,75 a -0,18) |
| Referencia: comprado toda la sesión | -4,8 % | 0,03 (-0,51 a 0,56) | +0,7 % | 0,09 (-0,46 a 0,61) |
| Referencia: comprar y mantener | +242,2 % | 0,78 (0,20 a 1,44) | +477,9 % | 0,91 (0,34 a 1,53) |

- La variante principal no supera a `intraday_long` con un intervalo del 95 % que excluya el
  cero, ni en SPY ni en QQQ. Rinde menos que comprar y mantener.
- Con costos dobles queda en -19,7 % (SPY) y +20,8 % (QQQ); con triples pierde en ambos.
- Los intervalos no están corregidos por haber probado 20 variantes.
- La primera media hora se detuvo por la caída máxima del 20 % en 2018 (SPY) y 2019 (QQQ).
- `intraday_long` no lleva paradas por pérdidas. En la primera versión sí las llevaba, se detenía
  en 2018 y la comparación favorecía a las estrategias; se corrigió tras ver esos resultados.

### Crecimiento compuesto

El motor reinvierte: cada operación se dimensiona con el capital acumulado hasta ese momento.

| Neto de costos | SPY anual compuesto | SPY caída máxima | QQQ anual compuesto | QQQ caída máxima |
|---|---|---|---|---|
| Comprar y mantener | 13,4 % | 34,2 % | 19,6 % | 35,6 % |
| Mitad comprar y mantener, mitad zona de ruido | 8,1 % | 20,9 % | 14,2 % | 15,0 % |
| Mitad comprar y mantener, mitad efectivo | 7,0 % | 17,5 % | 10,5 % | 18,0 % |
| Solo zona de ruido | 2,1 % | 13,7 % | 6,5 % | 12,8 % |

Frente a dejar esa mitad en efectivo, la mejora diaria de QQQ es de 0,4 a 2,2 puntos básicos
(95 %, sin corregir por pruebas múltiples); la de SPY no se distingue de cero. No se incluyen
dividendos, intereses del efectivo ni impuestos.

## Primera ejecución con datos reales (Yahoo, 5 minutos)

30 sesiones, del 29 de octubre al 11 de diciembre de 2026, netas de costos. **No es
concluyente:** las primeras 14 o 28 sesiones solo sirven para calibrar la zona de ruido, así
que sus variantes operaron entre 2 y 9 días.

| Estrategia | SPY | QQQ | Días con operaciones (SPY / QQQ) |
|---|---|---|---|
| Zona de ruido, 14 sesiones, banda 1,0 | +2,8 % | +3,4 % | 8 / 9 |
| Zona de ruido, 14 sesiones, banda 1,5 | +2,8 % | +1,6 % | 4 / 5 |
| Zona de ruido, 28 sesiones, banda 1,0 | +1,1 % | +1,2 % | 2 / 2 |
| Zona de ruido, 28 sesiones, banda 1,5 | +0,9 % | -0,1 % | 2 / 2 |
| Primera media hora | -3,3 % | -1,9 % | 29 / 29 |
| Referencia: comprado toda la sesión (con paradas por pérdidas) | -5,2 % | -1,2 % | 30 / 30 |
| Referencia: comprar y mantener | -8,3 % | -10,6 % | 1 / 1 |

Ninguna variante supera a `intraday_long` con un intervalo del 95 % que excluya el cero.
Estas fechas ya se han visto y no pueden formar parte del periodo reservado. Con un histórico
largo se desarrolla hasta el 28 de octubre de 2025 y se reserva el año siguiente:
`--dev-end 2025-10-28 --reserved-end 2026-10-28`. El tramo reservado se exporta en
`returns_variants_with_reserved.csv`, sin mostrar sus resultados.

## Límites conocidos

- Las órdenes se llenan enteras; no hay ejecuciones parciales ni impacto en el mercado.
- El cierre de las 16:00 se aproxima con el cierre de la última barra más costos.
- Las tasas y comisiones actuales se aplican a todo el histórico.
- Los intervalos del 95 % no corrigen por haber probado varias variantes.
