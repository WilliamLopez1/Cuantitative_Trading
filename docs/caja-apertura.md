# Caja de apertura ("estilo KZ-13")

No hay información pública sobre un bot llamado KZ-13, así que esto **no reproduce ese bot**. Prueba la
estrategia de la caja de apertura en sus formas más conocidas, con operaciones cortas y objetivos cercanos,
que es lo que da un acierto alto.

## Reglas

La caja es el máximo y el mínimo de los primeros minutos desde las 9:30 de Nueva York. Ocho reglas, en SPY y
QQQ, fijadas y subidas al repositorio antes de ver ningún rendimiento:

| Regla | Caja | Entrada | Objetivo |
|---|---|---|---|
| `box15_break_t0.5` (principal) | 15 min | Un minuto cierra fuera de la caja | 0,5 veces el riesgo |
| `box5_break_t0.5`, `box30_break_t0.5` | 5 y 30 min | Igual | 0,5 veces |
| `box15_break_t1`, `box15_break_t2` | 15 min | Igual | 1 y 2 veces |
| `box15_retest_t1` | 15 min | Tras romper, vuelve al borde en 30 min | 1 vez |
| `box15_fade_mid` | 15 min | Rompe y vuelve a cerrar dentro en 30 min: se opera al revés | Centro de la caja |
| `box5_candle_close` | 5 min | Dirección de la primera vela de 5 min | Cierre del día |

- Stop al otro lado de la caja; en `fade`, en el extremo alcanzado fuera.
- Una operación al día, sin señales nuevas desde las 11:30, y salida a los 60 minutos (salvo la última regla).
- Cada regla se mide comprando y vendiendo en corto (`both`) y solo comprando (`long`), que es lo posible con
  1000 USD. Son 32 variantes. Después de ver los resultados se añadieron 8 más, con objetivos de 0,25 y 0,1 veces
  el riesgo, para ilustrar cómo sube el acierto. Con las 114 anteriores del proyecto, **154 intentos**.
- La última regla sigue a [Zarattini y Aziz](https://papers.ssrn.com/abstract=4416622), sin su
  apalancamiento de 4 veces ni su objetivo de 10 veces el riesgo.

## Supuestos

Barras de 1 minuto de Alpaca, del 2016-01-04 al 2025-10-28. El periodo reservado no se lee. Sin comisión, con
fracciones de acción, medio centavo de spread y 0,5 puntos básicos de deslizamiento por orden a mercado; el
objetivo es una orden límite y no los paga. Si un minuto toca stop y objetivo, cuenta como pérdida.

"Cara o cruz" es el acierto de entrar en el mismo momento eligiendo la dirección al azar.

## Resultados

Netos de costos, invirtiendo todo el capital. Comprando y manteniendo, SPY ganó un 13,4 % anual y QQQ un 19,6 %.

| Regla (compras y ventas) | SPY anual | SPY acierto | Cara o cruz | Necesario | QQQ anual | QQQ acierto | Cara o cruz | Necesario |
|---|---|---|---|---|---|---|---|---|
| `box15_break_t0.5` (principal) | −3,9 % | 59,7 % | 59,1 % | 63,5 % | −5,8 % | 57,9 % | 57,9 % | 61,9 % |
| `box5_break_t0.5` | −3,8 % | 63,2 % | 63,8 % | 67,8 % | −6,9 % | 62,9 % | 63,1 % | 68,2 % |
| `box30_break_t0.5` | −2,7 % | 55,7 % | 54,7 % | 58,3 % | −5,3 % | 53,3 % | 53,6 % | 57,1 % |
| `box15_break_t1` | −3,5 % | 49,0 % | 47,6 % | 52,0 % | −5,6 % | 49,2 % | 48,6 % | 52,6 % |
| `box15_break_t2` | −3,0 % | 46,6 % | 45,1 % | 49,0 % | −4,8 % | 47,8 % | 47,1 % | 50,5 % |
| `box15_retest_t1` | −2,7 % | 49,4 % | 48,8 % | 52,2 % | −4,6 % | 48,5 % | 49,0 % | 51,7 % |
| `box15_fade_mid` | −1,3 % | 44,9 % | 43,5 % | 47,9 % | −1,4 % | 43,4 % | 42,5 % | 45,4 % |
| `box5_candle_close` | −2,2 % | 19,2 % | 18,2 % | 20,1 % | +4,1 % | 23,5 % | 21,6 % | 21,9 % |

"Necesario" es el acierto con el que cada regla empataría, dado lo que gana y pierde de media.

### El acierto alto se fabrica acercando el objetivo

QQQ, caja de 15 minutos, solo compras, con 1000 USD por operación:

| Objetivo (veces el riesgo) | Acierto | Necesario | Ganancia media | Pérdida media |
|---|---|---|---|---|
| 0,1 | 88,1 % | 90,3 % | 0,43 USD | 4,07 USD |
| 0,25 | 73,9 % | 76,9 % | 1,18 USD | 3,94 USD |
| 0,5 | 60,3 % | 61,8 % | 2,21 USD | 3,58 USD |
| 1 | 52,6 % | 54,7 % | 2,78 USD | 3,35 USD |
| 2 | 52,1 % | 53,5 % | 2,91 USD | 3,34 USD |

## Conclusión: descartada en SPY y QQQ

| Prueba | Resultado | Criterio |
|---|---|---|
| SPA de Hansen | p = 0,366 | < 0,05 |
| Sharpe deflactado por 154 intentos | 0,081 | > 0,95 |
| Sharpe en walk-forward, IC 90 % | 0,38 [−0,13; 0,87] | > 0 |

La mejor, `box5_candle_close` en QQQ, gana un 4,1 % anual (3,0 % solo comprando) acertando una de cada cuatro
veces. En solo compras, toda la ganancia sale de las 20 mejores de 1.248 operaciones. No es de operaciones cortas ni
de acierto alto, y no se distingue de la suerte. El periodo reservado sigue sin abrirse.

No se ha probado en acciones sueltas, oro, divisas ni criptomonedas.

## Reproducir

```bash
python -m cuantitative_trading.backtest.opening_box \
    --bars /mnt/project-files/data/bars/alpaca/1m --out results/caja-apertura
```
