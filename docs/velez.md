# Reglas inspiradas en Oliver Vélez

Informe explicado paso a paso: [El método de Oliver Vélez](https://claude.ai/artifact/2yYVmuc2ER64Gy5KMGqhgU).

## Qué enseña

| Idea | Qué dice | Fuente |
|---|---|---|
| Vela elefante | Mucho más alta que casi todas las de su izquierda, sólida y con poca mecha; prefiere la primera | [Vídeo suyo](https://www.youtube.com/watch?v=a373O-g99iQ) |
| Vela con cola | La mayor parte del rango es cola | [Vídeo suyo](https://www.youtube.com/watch?v=M9ocb47rwlQ) |
| Cola de al menos 2/3 | | [Resumen de un alumno](https://www.academia.edu/29812259/Resumo_M%C3%A9todo_Oliver_Velez) |
| Estado estrecho y elefante de eliminación | Medias de 20 y 200 planas y juntas; la vela supera de golpe cinco o más | [Página de su marca](https://olivervelezsession.com/clearing-guia-ov) |
| Entrada | Últimos 10 segundos de la vela de 2 minutos, o 0,01 USD sobre su máximo | [Vídeo suyo](https://www.youtube.com/watch?v=a373O-g99iQ&t=306s) |
| Tamaño | Primera compra con la mitad de la cuenta | [Vídeo suyo](https://www.youtube.com/watch?v=a373O-g99iQ&t=383s) |
| Stop | 0,01 USD bajo la vela; en la de eliminación, al otro lado del estado estrecho | Las mismas |
| Salida | Por partes, en la zona siguiente y en máximos nuevos | [Vídeo suyo](https://www.youtube.com/watch?v=VnYRaIcnVtw&t=138s) |
| Otra salida | Tras dos velas a favor, stop 0,01 USD bajo cada vela cerrada | [Manual de su curso](https://docplayer.net/15754321-Page-1-7-day-master-trader-program-an-introduction-to-trading-for-a-living-chapter-1.html) |
| Primeros 20 minutos | Ruptura de la primera vela de 2 minutos | [Resumen de un vídeo](https://yourfinances.in/finance-talks/oliver-velez-market-open-trading-secrets) |

## Reglas probadas

Siete variantes por símbolo, fijadas y subidas al repositorio antes de ver ningún rendimiento. Los
umbrales se eligieron mirando solo cuántas señales producen.

| Variante | Entrada | Stop inicial |
|---|---|---|
| `velez_2m_clearing` (principal), `velez_5m_clearing` | Elefante desde estado estrecho que supera cinco velas | Al otro lado de las dos medias |
| `velez_2m_elephant`, `velez_5m_elephant` | Elefante a favor de la tendencia, junto a la media de 20 | Al otro lado de la vela |
| `velez_2m_tail`, `velez_5m_tail` | Vela con cola que rebota en la media de 20, a favor de la tendencia | Al otro lado de la vela |
| `velez_2m_open` | Tras estado estrecho, ruptura de la primera vela en los primeros 20 minutos; una al día | Al otro lado de la vela |

Todas compran y venden en corto. Desde que dos velas cierran con ganancia, el stop sigue al mínimo de
cada vela cerrada. No se abre desde las 15:30 y todo se cierra al final del día.

### Umbrales

El autor habla de "grande", "junto" o "plano". Estos números son una traducción propia:

| Término | Umbral |
|---|---|
| Sólida | Cuerpo de al menos el 70 % del rango |
| Claramente mayor | Cuerpo de 1,3 veces el mayor de las cinco anteriores de su color |
| Medias juntas | Separadas como mucho 2 rangos medios (20 velas) |
| Medias planas | Cambian como mucho 1 rango medio en 10 velas |
| Junto a la media de 20 | A 1 rango medio como mucho |

### Diferencias con su forma de operar

- Se entra en la apertura del minuto siguiente al cierre de la vela, no antes de que cierre.
- El stop se vigila cada minuto y se ejecuta en la apertura del siguiente, así que puede perder algo más.
- Quedan fuera la elección de la acción del día, la venta por partes en zonas del gráfico,
  añadir a la posición, distinguir la primera elefante y cualquier lectura del contexto.
- Se invierte todo el capital, no la mitad.
- Vélez opera sobre todo acciones sueltas. SPY y QQQ son un supuesto de este proyecto.

## Resultados

SPY y QQQ, barras de 1 minuto de Alpaca, 2.468 sesiones del 4 de enero de 2016 al 28 de octubre de
2025, netos de costos y reinvirtiendo. Con el límite de pérdida diaria del 1 %, pero sin la parada
definitiva al caer un 20 %, que detiene ocho de las 14 pruebas. El periodo reservado no se ha leído.

| Regla | SPY anual | Sin costos | Caída máx. | Aciertos | QQQ anual | Sin costos | Caída máx. | Aciertos |
|---|---|---|---|---|---|---|---|---|
| `velez_2m_clearing` | −3,7 % | −0,4 % | 31,1 % | 42 % de 1.798 | −3,3 % | 0,3 % | 27,8 % | 45 % de 1.682 |
| `velez_5m_clearing` | −1,1 % | 0,1 % | 10,2 % | 44 % de 639 | −1,6 % | −0,3 % | 15,5 % | 47 % de 549 |
| `velez_2m_elephant` | −9,4 % | 0,4 % | 62,2 % | 37 % de 5.283 | −10,3 % | 0,8 % | 65,5 % | 39 % de 5.116 |
| `velez_5m_elephant` | −4,8 % | −1,3 % | 39,7 % | 38 % de 1.918 | −5,1 % | −1,2 % | 41,7 % | 42 % de 1.859 |
| `velez_2m_tail` | −3,6 % | −0,4 % | 30,2 % | 33 % de 1.740 | −4,4 % | −0,8 % | 35,9 % | 34 % de 1.725 |
| `velez_5m_tail` | −1,7 % | −0,5 % | 17,0 % | 34 % de 653 | −1,5 % | −0,2 % | 13,7 % | 38 % de 613 |
| `velez_2m_open` | −1,2 % | −0,2 % | 11,5 % | 45 % de 539 | −0,9 % | 0,1 % | 11,2 % | 50 % de 477 |
| Momentum (zona de ruido, VWAP) | 2,2 % | 6,6 % | 13,8 % | 36 % de 2.156 | 6,6 % | 11,6 % | 12,8 % | 38 % de 2.070 |
| Comprar y mantener | 13,4 % | | 34,2 % | | 19,6 % | | 35,6 % | |

### Sus porcentajes de acierto

Vélez define el 65 % de la vela elefante como que [la siguiente sea del mismo color](https://www.youtube.com/watch?v=Z7fEljkIfHg&t=929s).
Medido igual, en velas de 2 minutos:

| Formación | Él dice | SPY | QQQ |
|---|---|---|---|
| Elefante | 65 % | 47 % | 48 % |
| Elefante "plus" | 73 % | 47 % | 47 % |
| "Plus", estado estrecho y eliminación | 87 % | 47 % | 49 % |
| Vela con cola | 70 % | 50 % | 50 % |
| Dos velas con cola seguidas (unos 260 casos) | 90 % | 53 % | 57 % |
| Cualquier vela | | 48 % | 48 % |

Las filas "plus" y de colas se añadieron después de ver los primeros resultados, solo para esta tabla.

## Conclusión: descartada en SPY y QQQ

| Prueba | Resultado | Criterio |
|---|---|---|
| SPA de Hansen | p = 1,000 | < 0,05 |
| Sharpe deflactado por 99 intentos | 0,000 | > 0,95 |
| Sharpe en walk-forward, IC 90 % | −1,05 [−1,76; −0,44] | > 0 |

Se declaran 99 intentos: 85 anteriores en el proyecto y estos 14. La señal aporta casi cero antes de costos y cada
operación completa cuesta cerca del 0,02 %. No se ha probado en acciones sueltas, su terreno habitual.

## Reproducir

```bash
python -m cuantitative_trading.backtest.velez \
    --bars /mnt/project-files/data/bars/alpaca/1m --out results/velez
```

`summary.csv` trae los resultados con y sin la parada definitiva; `claims.csv`, los porcentajes.
