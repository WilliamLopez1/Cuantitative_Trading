# Estrategia al estilo Iván Scherman

## Qué se sabe de su método

Iván Scherman ganó en 2023 la categoría de futuros del World Cup Trading Championships con un
491,4 %. Sus sistemas completos **no son públicos**. Lo que consta:

- Opera solo con algoritmos, sin opiniones ([Bloomberg Línea][1]).
- Combina muchos sistemas poco correlacionados: eventos inusuales, reversión a la media y ventas en
  corto. En el campeonato asumió más riesgo que en su fondo ([El Cronista][2]).
- Se le atribuye una regla sencilla para el S&P 500 en gráfico diario ([resumen de un vídeo de
  terceros][3]): si el precio está sobre su media de 200 sesiones y cae tres días seguidos, comprar en
  la apertura siguiente y vender cuando supere su media de 5. El vídeo no define la salida de
  protección. No hemos podido comprobarla en una entrevista suya.

Aquí se prueba esa regla, no su cartera ni su resultado del campeonato.

[1]: https://www.bloomberglinea.com/latinoamerica/argentina/el-campeon-mundial-en-trading-de-futuros-es-argentino-y-estos-son-sus-secretos/
[2]: https://www.cronista.com/finanzas-mercados/la-receta-del-argentino-que-gano-casi-500-en-2023-y-se-transformo-en-campeon-mundial
[3]: https://videohighlight.com/v/FtNZfP7eHAQ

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
