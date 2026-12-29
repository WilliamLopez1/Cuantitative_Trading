# Cuantitative_Trading

Trading cuantitativo intradía. Esta primera parte descarga barras de 1 a 5 minutos, comprueba su
calidad y las guarda en un formato único.

**Supuesto inicial:** ETF líquidos de EE. UU. (SPY y QQQ), sin bróker elegido.

## Instalación

Requiere Python 3.11 o superior.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## Uso

```bash
ct-data download --source yahoo --exclude-incomplete     # SPY y QQQ en 5m, últimos 28 días
ct-data download SPY --source alpaca --start 2020-01-01  # años de histórico
ct-data check --source yahoo --interval 5m               # revisa lo guardado, sin red
```

| Fuente | Histórico de 1 a 5 minutos | Requisitos |
|---|---|---|
| `alpaca` | Desde 2016 | Claves gratuitas en `APCA_API_KEY_ID` y `APCA_API_SECRET_KEY`, o añadidas por el proxy en la nube |
| `yahoo` | Unos 29 días en 1m y 58 en 2m y 5m; 728 en 60m | Ninguno; API no oficial, sirve para pruebas |

Las claves van en variables de entorno, nunca en el repositorio. Los datos se guardan en
`CT_DATA_DIR` (por defecto `./data`, excluido de git).

Las cuatro suspensiones de todo el mercado de marzo de 2020 no cuentan como huecos.

### Defectos conocidos de Alpaca

Vistos al descargar SPY y QQQ desde 2016. Los días afectados necesitan `--exclude-incomplete`:

- 2 de febrero de 2016: faltan 9 minutos en ambos (se descarta en 1m).
- 22 de febrero de 2016: faltan 50 minutos en QQQ (se descarta en 1m y 5m).
- SPY pierde 5 minutos el 5 de mayo de 2021 y 4 el 5 de junio de 2023; se conservan con aviso.

### Defectos conocidos de Yahoo

Vistos al descargar SPY y QQQ el 25 de diciembre de 2026:

- A SPY le faltan los últimos 14 minutos de los días con cierre anticipado (27 de noviembre y 24 de
  diciembre de 2026). Esas sesiones necesitan `--exclude-incomplete`.
- El volumen no es fiable: hay barras con volumen cero aunque el precio se mueve, y la suma de las
  barras de 1m no coincide con la de las de 5m (2,4 veces en SPY y 6,3 en QQQ). No lo uses para
  señales ni para estimar costos.

## Formato de las barras

`<raíz>/bars/<fuente>/<intervalo>/<SÍMBOLO>.parquet`, con un informe `.quality.json` al lado.

- Índice `timestamp` en `America/New_York`, que marca el **inicio** de la barra. La barra de 5m de las
  09:30 solo se conoce a las 09:35.
- Columnas `open`, `high`, `low`, `close` y `volume` en float64.
- Solo sesión regular, con festivos y cierres anticipados del calendario de Nueva York.
- Precios ajustados por splits, no por dividendos.
- Los huecos no se rellenan.
- En 60m (solo Yahoo) las barras empiezan a las 09:30 y la última, la de las 15:30, dura media hora.

```python
from cuantitative_trading.data import load_bars

bars = load_bars("SPY", "5m", source="yahoo")
```

## Controles de calidad

Los datos con errores no se guardan. Si la fuente entrega sesiones incompletas, `--exclude-incomplete`
las descarta enteras y deja sus fechas en el informe; nunca se rellenan ni se ocultan.

| Control | Error | Aviso |
|---|---|---|
| Huecos | Sesión sin más del 2 % de sus barras | Barras sueltas ausentes |
| Horarios | Barras fuera de sesión, desalineadas, repetidas o desordenadas | |
| Ajustes | Salto entre sesiones superior al 30 %, o cierre que difiere más del 1 % del diario | Sesión sin cierre diario, o diferencia del 1 al 5 % en una sesión suelta |
| Valores | Precios no válidos u OHLC incoherente | Volumen cero o movimientos extremos |

## Caja de Darvas

Reglas, variantes y resultados en [docs/darvas.md](docs/darvas.md). Veredicto: descartada en SPY y QQQ.

## Reglas inspiradas en Oliver Vélez

Velas elefante, velas con cola y ruptura de la apertura en [docs/velez.md](docs/velez.md). Veredicto:
descartadas en SPY y QQQ.

El script de TradingView que combina apertura y retroceso está en
[docs/velez-tradingview.md](docs/velez-tradingview.md). Veredicto: descartado; la parte de apertura en QQQ
gana, pero no supera la validación.
