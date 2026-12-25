# Estrategia al estilo Iván Scherman

## Qué se sabe de su método

Iván Scherman ganó en 2023 la categoría de futuros del World Cup Trading Championships con un
491,4 %. Sus sistemas completos **no son públicos**. Lo que consta:

- Opera solo con algoritmos, sin opiniones ([Bloomberg Línea][1]).
- Combina muchos sistemas poco correlacionados: eventos inusuales, reversión a la media y ventas en
  corto. En el campeonato asumió más riesgo que en su fondo ([El Cronista][2]).
- Puso como ejemplo una regla para el S&P 500 en una [charla de 2023][3] (min. 12 a 19): si la media de
  200 sesiones sube y el índice cae tres días seguidos, hay cerca de un 80 % de probabilidades de que
  acabe cerrando sobre su media de 5. En esa charla aclara que **él no la usa**. No da la salida de
  protección.

La prueba se diseñó a partir de un [resumen de terceros][4], antes de leer la charla. Por eso define la
tendencia como precio sobre la media de 200, no como media de 200 creciente. Esa variante no se ha
probado.

Aquí se prueba esa regla, no su cartera ni su resultado del campeonato.

[1]: https://www.bloomberglinea.com/latinoamerica/argentina/el-campeon-mundial-en-trading-de-futuros-es-argentino-y-estos-son-sus-secretos/
[2]: https://www.cronista.com/finanzas-mercados/la-receta-del-argentino-que-gano-casi-500-en-2023-y-se-transformo-en-campeon-mundial
[3]: https://www.youtube.com/watch?v=bA7X9Qe-HsA&t=749s
[4]: https://videohighlight.com/v/FtNZfP7eHAQ

## Plan, fijado antes de ver resultados

Cuatro variantes por símbolo (SPY y QQQ), 8 en total:

| Variante | Cambio |
|---|---|
| `retroceso_d3_t200` (principal) | La regla tal cual, sin salida de protección |
| `retroceso_d3_t200_stop2.5` | Vende también si el cierre cae 2,5 ATR bajo el precio de compra |
| `retroceso_d3_sin_filtro` | Sin la media de 200, para ver si el filtro aporta |
| `retroceso_d3_t200_intradia` | Misma señal, pero compra en la apertura y vende al cierre cada día |

- Todo se decide al cierre y se ejecuta en la apertura siguiente, con los costos de `CostModel`, sin
  apalancamiento y reinvirtiendo.
- **Prueba principal**: Alpaca, hasta el 2025-10-28. Las primeras 200 sesiones solo calculan medias.
  El periodo reservado (desde el 2025-10-29) no se lee.
- **Comprobación secundaria**: barras diarias de Yahoo anteriores a 2016, que ningún otro trabajo del
  proyecto ha usado. No sirve para aceptar, porque reglas muy parecidas ya se publicaban entonces.
- El validador juzga el **exceso** sobre tener siempre la misma exposición media al mercado. Una
  regla que solo compra gana algo en un mercado alcista aunque no sepa elegir el momento.
- No se aplica el límite de pérdida diaria del 1 % del motor intradía, incompatible con mantener
  varios días.

El plan de arriba se subió en el commit `5a9b81f`, antes de la primera ejecución. Nada cambió después.

## Resultados

Netos de costos, anuales y reinvirtiendo. "Exceso" es el Sharpe tras restar la misma exposición al
mercado, con su intervalo del 95 % sin corregir por intentos.

### Prueba principal: 2016-10-19 a 2025-10-28 (2269 sesiones)

| Variante | SPY anual | SPY caída | SPY exceso | QQQ anual | QQQ caída | QQQ exceso |
|---|---|---|---|---|---|---|
| Principal | 3,4 % | 13,6 % | 0,35 [−0,20; 0,93] | 4,0 % | 9,5 % | 0,29 [−0,25; 0,84] |
| Con salida a 2,5 ATR | 3,1 % | 12,9 % | 0,36 [−0,23; 0,93] | 2,1 % | 20,1 % | 0,05 [−0,56; 0,69] |
| Sin filtro de 200 | 3,5 % | 33,4 % | 0,18 [−0,30; 0,73] | 6,1 % | 19,3 % | 0,36 [−0,15; 0,94] |
| Intradía | 0,1 % | 15,2 % | −0,06 [−0,64; 0,51] | 1,3 % | 10,4 % | 0,11 [−0,44; 0,65] |
| Comprar y mantener | 13,8 % | 34,2 % | | 20,5 % | 35,6 % | |

### Comprobación secundaria: antes de 2016 (Yahoo)

SPY desde el 1993-11-12 y QQQ desde el 1999-12-22, ambos hasta el 2015-12-31.

| Variante | SPY anual | SPY caída | SPY exceso | QQQ anual | QQQ caída | QQQ exceso |
|---|---|---|---|---|---|---|
| Principal | 3,5 % | 14,7 % | 0,48 [0,14; 0,85] | 4,2 % | 15,0 % | 0,48 [0,07; 0,91] |
| Con salida a 2,5 ATR | 2,9 % | 11,8 % | 0,42 [0,02; 0,83] | 3,3 % | 15,0 % | 0,39 [−0,05; 0,83] |
| Sin filtro de 200 | 5,3 % | 17,7 % | 0,48 [0,11; 0,84] | 13,4 % | 25,9 % | 0,91 [0,49; 1,32] |
| Intradía | −0,4 % | 16,3 % | −0,06 [−0,40; 0,29] | −0,1 % | 27,8 % | 0,10 [−0,33; 0,49] |
| Comprar y mantener | 6,9 % | 56,5 % | | 1,4 % | 82,8 % | |

Los costos son los actuales, inferiores a los reales de los años noventa.

## Conclusiones

- **Veredicto del validador: DESCARTAR** en la prueba principal. SPA p = 0,25 (se pide < 0,05), Sharpe
  deflactado 0,64 con sus 8 intentos y 0,48 con unos 60 del proyecto (se pide > 0,95), y walk-forward sin
  ganancia. El periodo reservado sigue sin abrirse.
- **Acierta mucho y gana poco.** La principal acierta el 74 % de las veces, pero la pérdida media
  (−1,3 % en SPY, −1,7 % en QQQ) supera a la ganancia media (1,0 % y 1,3 %).
- **La versión intradía no conserva la ganancia**: la de esta regla aparece al dormir con la posición.
- **La salida de protección no ayudó**: no mejoró SPY y empeoró QQQ.
- **La principal se comporta parecido en las dos épocas**, y su exceso es positivo antes de 2016. Es
  un indicio de un efecto real pero pequeño, no una prueba.
- Está invertida cerca del 10 % del tiempo y su correlación diaria con momentum en QQQ es casi nula
  (−0,04 a −0,07). Combinarla con otros sistemas es una hipótesis sin probar.

## Límites

- Sin dividendos ni intereses del efectivo, que perjudican tanto a la regla como a la referencia.
- El cierre es el de la última barra, no el de la subasta.
- El resultado del campeonato, con futuros apalancados y más riesgo, no es comparable.

## Reproducir

```bash
python -m cuantitative_trading.backtest.daily \
    --bars /mnt/project-files/data/bars/alpaca/5m --out results/scherman
python -m cuantitative_trading.validation results/scherman/returns_excess.csv \
    --name scherman --n-trials 60 --holdout-start 2025-10-29
```

El segundo comando necesita el módulo de validación, que está en otro pull request.
