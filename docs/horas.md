# Vectores de horas en ETF

La [cartera completa](equipo.md) usa barras diarias de futuros. Le faltan dos cosas: el plazo de horas, que
Scherman combina con el diario, y poder operarse con [1000 USD](capital-1000.md). Aquí se prueba el mismo equipo
y el mismo proceso en barras de 65 minutos de 31 ETF.

## Plan, fijado antes de ver resultados

### Datos

Barras de 5 minutos de Alpaca, de 2016 al 2025-10-28, agrupadas en seis barras de 65 minutos por sesión.
Ajustadas por dividendos. A cada noche se le resta el interés de las letras: todo es ganancia sobre el efectivo.
El periodo reservado no se descarga.

- **Índices:** SPY, QQQ, IWM, DIA, EFA, EEM, EWJ, FXI, EWZ. **Sectores:** XLF, XLE, XLK, SMH, XBI.
- **Metales:** GLD, SLV, GDX. **Energía:** USO, UNG, XOP. **Bonos:** TLT, IEF, HYG, LQD.
- **Divisas:** UUP, FXE. **Agrícolas:** DBA, CORN, WEAT, SOYB. **Volatilidad:** VIXY.
- **Pares:** GLD contra SLV y TLT contra IEF, con el riesgo igualado.

### Vectores: 8 lógicas × 2 direcciones × 33 series = 528

Son las ocho lógicas de `equipo.md` **con los mismos números**, contados en barras en vez de en días: por ejemplo,
la ruptura lenta mira 50 barras, unas ocho sesiones. Así no se ajusta ningún parámetro nuevo. Él también cuenta
que aplica las mismas ideas en varios plazos y que el S&P 500 se comporta distinto en 60 o 125 minutos que en
diario. La volatilidad usa 20 sesiones. Se decide al cerrar una barra y se opera al abrir la siguiente; se puede
mantener de noche.

### Proceso

El de `equipo.md`, con los mismos umbrales. Cambian tres cosas porque la historia es más corta y hay más
operaciones: elige con tres años como mínimo, opera desde 2019 y pide 30 operaciones en vez de 20.

### Costos

De 1 a 12 puntos básicos por lado según la liquidez del ETF, más 1 punto por las tasas de venta. Las posiciones
cortas pagan un préstamo del 1 % anual, o del 5 % en energía, agrícolas y volatilidad. Sin comisión.

### Dos carteras y su criterio

- **`horas`** (principal): compras, ventas en corto y pares. Responde si el diseño funciona.
- **`horas_1000`**: solo compras, sin pares y sin invertir nunca más del 100 %. Es lo que admite una cuenta de
  1000 USD.

Cada una es **candidata** si cumple todo:

1. Intervalo del 95 % del Sharpe sobre cero.
2. p < 0,05 contra 500 mercados barajados. Cada barra se cambia por la misma barra de otro día, igual para todos
   los ETF, y se repite el proceso entero.
3. Positiva en las dos mitades (2019 a mayo de 2022 y desde junio de 2022).
4. Positiva con el doble de costos y operando una barra más tarde.
5. **Nuevo, por lo aprendido con el cerdo y el ganado:** al quitar el grupo que más aporta y repetir todo, el
   Sharpe conserva al menos la mitad.

**Aprobada** si además pasa el validador. En otro caso, **descartada**.

Intentos: 112 más estas dos, **114**. Como información, se mide también si a medias con el equipo diario mejora
el conjunto.

**Contaminación conocida:** SPY, QQQ, GLD, USO y TLT ya se usaron con otras reglas intradía en este proyecto.

El plan de arriba se subió en el commit `c4a6e2b`, antes de la primera ejecución. Después, y también antes de
ejecutar, la revisión de calidad encontró un salto falso en XLF (2016-09-19, reparto de su parte inmobiliaria)
y se eliminó.

## Resultados: 2019 a 2025-10-28, siempre en años que la elección no vio

| Cartera | Anual sobre el efectivo | Sharpe [95 %] | Peor caída | Sharpe medio en mercados barajados | p |
|---|---|---|---|---|---|
| `horas` (**principal**) | 0,7 % | 0,14 [−0,55; 0,82] | 15,7 % | −0,02 | 0,33 |
| `horas_1000` | 3,1 % | 0,52 [−0,21; 1,24] | 16,0 % | 0,30 | 0,30 |

| Criterio | `horas` | `horas_1000` |
|---|---|---|
| 1. Intervalo sobre cero | No | No |
| 2. p < 0,05 contra 500 mercados barajados | No, 0,33 | No, 0,30 |
| 3. Dos mitades | No, −0,25 y 0,62 | Sí, 0,17 y 0,87 |
| 4. Doble de costos; una barra tarde | No, −0,16; 0,06 | Sí, 0,24; 0,43 |
| 5. Sin índices, el grupo que más aporta | Conserva 0,08 de 0,14 | Conserva 0,51 de 0,52 |
| Validador con 114 intentos | No | No (Sharpe deflactado 0,33) |

**Veredicto: las dos DESCARTADAS.**

- **Los costos se comen la mayor parte.** Sin costos, los Sharpe serían 0,58 y 0,82.
- **Los filtros ayudan, pero no bastan:** el año siguiente, los elegidos ganan 1,11 USD por dólar perdido y los
  rechazados 0,82. En el equipo diario son 1,22 y 0,92.
- **`horas_1000` es sobre todo bolsa comprada:** su correlación con SPY es 0,58, y SPY tuvo un Sharpe de 0,78 en
  esas fechas.
- **Las ventas en corto restan**, igual que en el equipo diario.
- **No refuerza la cartera:** a medias con el equipo diario, el Sharpe baja de 1,31 a 0,95 en las mismas fechas.

`horas_1000` limita la inversión al 100 % en cada barra, pero no descuenta que una cuenta sin margen tarda un día
en liquidar cada venta. El resultado real sería igual o peor.

## Reproducir

```bash
python -m cuantitative_trading.backtest.hours download --bars data/bars/alpaca/5m_ajustado
python -m cuantitative_trading.backtest.hours run --bars data/bars/alpaca/5m_ajustado \
    --cash data/daily/yahoo/IRX.parquet --out results/horas --daily results/equipo/returns_variants.csv
python -m cuantitative_trading.backtest.hours permute --bars data/bars/alpaca/5m_ajustado \
    --cash data/daily/yahoo/IRX.parquet --out results/horas --runs 500
```
