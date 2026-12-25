# El núcleo de QQQ con 1000 USD

William empieza con 1000 USD y quiere comparar varios niveles de caída. Las pruebas anteriores suponían
100 000 USD, ventas en corto y una comisión mínima de 1 USD por orden.

## Plan, fijado antes de ver resultados

### Qué cambia con 1000 USD

- **Sin comisión y con fracciones.** Con 1 USD por orden, momentum pagaría cientos de dólares al año.
  Alpaca [admite fracciones desde 1 USD][1].
- **Sin ventas en corto ni dinero prestado.** Alpaca [pide 2000 USD][2] para ambas cosas, y las fracciones
  no se pueden vender en corto.
- **Una sola entrada al día** en momentum. En una cuenta de efectivo el dinero de una venta queda
  disponible al día siguiente. Así la regla sirve en cualquier bróker.
- **Tasas.** Se redondean al centavo, así que se cobra 1 USD por cada 10 000 vendidos, cinco veces la tarifa.
  El medio spread y el deslizamiento de 0,5 puntos básicos no cambian.
- La norma de los 25 000 USD para operar intradía [se eliminó el 4 de junio de 2026][3], aunque los brókeres
  tienen hasta el 20 de octubre de 2027 para aplicarlo. Solo afectaba a cuentas de margen.

[1]: https://docs.alpaca.markets/us/docs/fractional-trading
[2]: https://docs.alpaca.markets/us/docs/margin-and-short-selling.md
[3]: https://www.finra.org/rules-guidance/notices/26-10/

### Qué se prueba

`nucleo_1000` (**principal**): momentum `noise_L14_k1_vwap` solo con compras y una entrada al día, más
retroceso `retroceso_d3_t200`, en QQQ, con el reparto por riesgo de [cartera.md](cartera.md). Mismo periodo:
2016-10-19 a 2025-10-28. El reservado no se lee.

El proyecto lleva 103 intentos. Se suman dos, momentum solo con compras y el núcleo con él: **105**.

- **Aprobado:** el validador acepta el exceso sobre la misma exposición con 105 intentos.
- **Candidato** a seguirlo con dinero ficticio: el Sharpe del exceso tiene su intervalo del 95 % sobre cero
  y el Sharpe neto sigue siendo positivo con el triple de costos.
- **Descartado:** cualquier otro caso.

### Niveles de caída

Los límites de 10, 15, 20 y 30 % son **opciones de riesgo**, no estrategias que compiten. La mezcla de cada
uno sale de una fórmula fijada aquí, no de cuál ganó más:

1. Se ordenan las mezclas de menos a más riesgo, en pasos del 5 %: núcleo con efectivo, núcleo completo, y
   núcleo con una parte creciente de QQQ comprado y mantenido.
2. Cada mezcla se simula en 2000 historias de nueve años, remuestreadas en bloques de unos tres meses.
   **La ganancia media se recorta a la mitad**, porque las estrategias rinden menos al usarlas y porque QQQ
   vivió un periodo excepcional.
3. Se elige la más ambiciosa cuya caída del percentil 95, con un 30 % de margen, cabe en el límite.

De cada nivel se muestra lo que habría pasado y, con la ganancia recortada, la probabilidad de perder en un
año, la de tocar el límite en uno y en cinco años y el rango de dinero a cinco años.

El plan de arriba se subió en el commit `142f66d`, antes de la primera ejecución.

## Resultados: 2016-10-19 a 2025-10-28

| Serie | Anual | 1000 USD acaban en | Peor caída | Sharpe | Exceso |
|---|---|---|---|---|---|
| `nucleo_1000` (principal) | 3,7 % | 1383 USD | 5,1 % | 0,84 | 0,57 [−0,01; 1,13] |
| Con el doble de costos | 2,5 % | 1250 USD | 6,4 % | 0,59 | |
| Con el triple de costos | 1,3 % | 1126 USD | 8,3 % | 0,33 | |
| Con 1 USD por orden y acciones enteras | 0,0 % | 1001 USD | 6,1 % | 0,02 | |
| Momentum solo con compras | 3,3 % | 1345 USD | 6,6 % | 0,74 | 0,55 [−0,06; 1,14] |
| Retroceso con fracciones | 4,0 % | 1420 USD | 9,5 % | 0,55 | 0,31 [−0,22; 0,86] |
| Comprar y mantener QQQ | 20,5 % | 5370 USD | 35,6 % | 0,93 | |

**Veredicto: DESCARTADO por ahora.** El intervalo del exceso toca el cero por muy poco, y eso no basta. El
validador también lo rechaza (Sharpe deflactado 0,73 con 105 intentos). Sin ventas en corto y con una
entrada al día, el núcleo pasa de un 6,1 % a un 3,7 % anual. Una letra del Tesoro a 13 semanas dio de media
un 2,3 % en el mismo periodo; aquí el efectivo sin usar no gana intereses.

### Niveles de caída

"Prudente" supone la mitad de la ganancia media histórica.

| Límite | Mezcla | Pasado: anual | Pasado: peor caída | Prudente: anual | Prudente: 1000 USD a cinco años | Año con pérdida | Toca el límite en cinco años |
|---|---|---|---|---|---|---|---|
| 10 % | 60 % núcleo, 40 % efectivo | 2,2 % | 3,1 % | 1,1 % | 999 a 1114 USD | 28 % | 0,2 % |
| 15 % | 95 % núcleo, 5 % QQQ fijo | 4,6 % | 5,5 % | 2,2 % | 1022 a 1217 USD | 24 % | 0,4 % |
| 20 % | 85 % núcleo, 15 % QQQ fijo | 6,4 % | 6,8 % | 3,1 % | 1047 a 1292 USD | 22 % | 0,1 % |
| 30 % | 70 % núcleo, 30 % QQQ fijo | 9,0 % | 10,6 % | 4,4 % | 1042 a 1455 USD | 23 % | 0,2 % |

El rango va del percentil 10 al 90. La probabilidad de tocar el límite es baja porque la fórmula deja margen
a propósito. Con mezclas más agresivas sube deprisa (probabilidad en cinco años, supuesto prudente):

| Mezcla | 10 % | 15 % | 20 % | 30 % |
|---|---|---|---|---|
| Solo núcleo | 7 % | 1 % | 0 % | 0 % |
| 75 % núcleo, 25 % QQQ fijo | 46 % | 8 % | 2 % | 0 % |
| 50 % y 50 % | 97 % | 75 % | 32 % | 4 % |
| 25 % núcleo, 75 % QQQ fijo | 100 % | 96 % | 81 % | 29 % |
| Solo QQQ | 100 % | 99 % | 96 % | 60 % |

- **Lo que sube la ganancia es QQQ, no el núcleo.** Los niveles de 20 y 30 % ganan más porque llevan más
  bolsa comprada, no porque la estrategia sea mejor.
- El historial de 2016 a 2025 no incluye una caída larga como la de 2000 a 2002, en la que QQQ perdió
  alrededor del 80 %. Recortar la ganancia no lo compensa del todo: los riesgos de las mezclas con más QQQ
  pueden estar subestimados.

## Reproducir

```bash
python -m cuantitative_trading.backtest.small_account \
    --bars /mnt/project-files/data/bars/alpaca/5m --out results/capital-1000
```
