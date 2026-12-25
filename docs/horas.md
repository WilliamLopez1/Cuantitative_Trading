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
