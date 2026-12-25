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
