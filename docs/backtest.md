# Backtest de momentum intradía

## Cómo ejecutarlo

```bash
python -m cuantitative_trading.backtest.run \
    --bars /mnt/project-files/data/bars/<fuente>/5m --interval 5m --out results/<nombre>
```

Genera cuatro archivos. Con los mismos datos y código, el resultado es idéntico.

| Archivo | Contenido |
|---|---|
| `returns_variants.csv` | Rendimiento diario neto de **todas** las variantes, una columna por variante |
| `returns_reference.csv` | Lo mismo para las dos referencias |
| `summary.csv` | Métricas, intervalos del 95 %, costos desglosados y total con costos ×0, ×1, ×2 y ×3 |
| `manifest.json` | Huella SHA-256 de los datos, fechas, costos y límites usados |

## Qué se prueba

Las 9 variantes por símbolo están fijadas en `default_variants` antes de ver resultados.

- **Zona de ruido** (8 variantes; la principal es 14 sesiones, banda 1,0 y salida por VWAP):
  regla de [Zarattini, Aziz y Barbon (2024)](https://alexandria.unisg.ch/server/api/core/bitstreams/a99aba00-f967-49b3-aceb-f544dc386e0b/content).
  Diferencias con el artículo: sin apalancamiento (allí hasta 4×), sin tamaño según
  volatilidad y con costos por defecto más altos.
- **Primera media hora** (1 variante): regla de
  [Gao, Han, Li y Zhou (2018)](https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414).

Referencias: comprado toda la sesión cada día (`intraday_long`, mismos costos y límites) y
comprar y mantener (`buy_and_hold`, sin dividendos, por lo que subestima su rendimiento).

## Cómo se evita la información futura

- La señal usa barras cerradas y se ejecuta en la apertura de la barra siguiente.
- El tamaño se calcula con el último cierre conocido, no con el precio de ejecución.
- Cada ejecución repite el cálculo ocultando el futuro y falla si alguna señal cambia.
- El último 20 % de las sesiones queda fuera por defecto (`--holdout`).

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

## Límites conocidos

- Las órdenes se llenan enteras; no hay ejecuciones parciales ni impacto en el mercado.
- El cierre de las 16:00 se aproxima con el cierre de la última barra más costos.
- Las tasas y comisiones actuales se aplican a todo el histórico.
- Los intervalos del 95 % no corrigen por haber probado varias variantes.
