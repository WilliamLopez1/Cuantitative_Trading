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
  1000 USD. Son 32 variantes; con las 114 anteriores del proyecto, **146 intentos**.
- La última regla sigue a [Zarattini y Aziz](https://papers.ssrn.com/abstract=4416622), sin su
  apalancamiento de 4 veces ni su objetivo de 10 veces el riesgo.

## Supuestos

Barras de 1 minuto de Alpaca, del 2016-01-04 al 2025-10-28. El periodo reservado no se lee. Sin comisión, con
fracciones de acción, medio centavo de spread y 0,5 puntos básicos de deslizamiento por orden a mercado; el
objetivo es una orden límite y no los paga. Si un minuto toca stop y objetivo, cuenta como pérdida.

"Cara o cruz" es el acierto de entrar en el mismo momento eligiendo la dirección al azar.
