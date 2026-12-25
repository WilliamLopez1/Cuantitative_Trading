# Estado del mercado y elección de estrategia

## Cómo decide

| Estado | Cuándo se declara | Qué se opera |
|---|---|---|
| `tendencia` | Los movimientos continúan: z ≥ 1 | Momentum (zona de ruido, 14 sesiones) |
| `lateral` | Los movimientos se deshacen: z ≤ −1 | Reversión a la media de la sesión |
| `turbulento` | Volatilidad ≥ 1,75 veces la habitual a esa hora | Nada |
| `indefinido` | Ninguna señal clara, o menos de 20 sesiones previas | Nada |

- **z** es la razón de varianzas de Lo y MacKinlay (1988) a 2 horas, con error robusto, sobre
  las 10 sesiones previas y la actual. Solo usa rendimientos dentro de la sesión. En un paseo
  aleatorio se declara tendencia o lateral cerca del 32 % de las veces por puro azar.
- La volatilidad es la de la última sesión móvil frente a las 10 sesiones previas.
- El estado se revisa cada 30 minutos (cada hora con barras de 60). Tendencia y lateral se
  mantienen mientras |z| no baje de 0,5, para que no parpadeen.

`RegimeSelector(bar_minutes).explain(history)` devuelve el estado, la estrategia elegida, el
objetivo y una frase explicativa, listos para la aplicación.

## Reversión a la media

5 variantes por símbolo, fijadas antes de ver resultados:

- **Media de la sesión** (4): opera contra desviaciones de 1,5 o 2 veces lo habitual a esa
  hora, con o sin salida de protección a 3. Sale al tocar la media. No pondera por volumen
  porque el de Yahoo no es fiable.
- **Cierre del hueco de apertura** (1): opera contra huecos mayores que el habitual.

## Resultados con datos reales

SPY y QQQ, barras de 60 minutos de Yahoo, 435 sesiones del 2024-01-30 al 2025-10-28, netos de
costos. Entre corchetes, el intervalo del 95 % del Sharpe, sin corregir por haber probado 16
combinaciones.

| Estrategia | SPY total | SPY Sharpe | QQQ total | QQQ Sharpe |
|---|---|---|---|---|
| Selector (principal, 10 sesiones) | −5,3 % | −1,06 [−2,57; 0,45] | +2,7 % | 0,48 [−0,97; 1,87] |
| Selector (5 sesiones) | −4,5 % | −1,10 [−2,56; 0,45] | +1,9 % | 0,37 [−1,09; 1,72] |
| Reversión 1,5 con protección (principal) | −7,5 % | −0,89 [−2,22; 0,75] | −2,8 % | −0,21 [−1,70; 1,32] |
| Reversión 1,5 sin protección | −11,8 % | −1,15 [−2,29; 0,20] | −10,9 % | −0,79 [−2,00; 0,59] |
| Reversión 2 con protección | −0,2 % | −0,01 [−1,48; 1,85] | +0,3 % | 0,06 [−1,28; 1,67] |
| Reversión 2 sin protección | −2,7 % | −0,25 [−1,23; 0,78] | −6,2 % | −0,50 [−1,78; 0,63] |
| Cierre del hueco | +3,4 % | 0,34 [−0,92; 1,44] | +2,6 % | 0,24 [−1,08; 1,42] |
| Momentum solo, sin VWAP | −2,0 % | −0,15 [−1,63; 1,24] | +11,7 % | 0,64 [−0,90; 1,70] |
| Comprar y mantener | +39,9 % | 1,27 [−0,11; 2,83] | +48,1 % | 1,17 [−0,18; 2,65] |

**Conclusión: ninguna estrategia intradía demuestra ventaja**; todos los intervalos incluyen el
cero y ninguna supera a comprar y mantener. **El detector tampoco demuestra que anticipe la
hora siguiente:** en `states.csv`, la continuación tras `tendencia` y tras `lateral` no se
distingue de cero en ningún símbolo. En series sintéticas con tendencia o reversión fuerte sí
las reconoce, así que el resultado apunta a que esa señal es débil o inexistente en barras de
60 minutos, no a un fallo del cálculo. No se han ajustado parámetros tras ver esto.

## Límites

- Barras de 60 minutos: se decide como mucho 6 veces por sesión. Las reglas están pensadas para
  5 minutos, y con esa resolución Yahoo solo ofrece unas 38 sesiones.
- El periodo desde el 2025-10-29 está reservado y no se ha evaluado.
- Los umbrales (1, 0,5 y 1,75) y no operar en `turbulento` son elecciones a priori, sin probar
  alternativas.
- Al cambiar de estado se adopta la posición que ya tuviera la estrategia elegida.

## Reproducir

```bash
python -m cuantitative_trading.regime.run \
    --bars /mnt/project-files/data/bars/yahoo/60m --interval 60m --out results/regimen
```

Las barras se bajaron con `range=730d` de Yahoo, que da 720 sesiones completas; `ct-data` pide
por fechas y obtiene unas 494. `manifest.json` guarda la huella de los archivos usados.
