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

## Resultados con barras de 5 minutos

SPY y QQQ, datos de Alpaca, 2469 sesiones del 2016-01-04 al 2025-10-28, netos de costos. Mismas
reglas que en la prueba anterior de 60 minutos, salvo que momentum usa la salida por VWAP porque
el volumen de Alpaca sí es fiable. Entre corchetes, el intervalo del 95 % del Sharpe, sin corregir
por el número de intentos.

| Estrategia | SPY total | SPY Sharpe | QQQ total | QQQ Sharpe |
|---|---|---|---|---|
| Selector (principal, 10 sesiones) | −0,2 % | 0,01 [−0,57; 0,60] | −7,0 % | −0,21 [−0,83; 0,38] |
| Selector (5 sesiones) | +0,8 % | 0,04 [−0,54; 0,64] | +2,3 % | 0,08 [−0,56; 0,71] |
| Reversión 1,5 con protección (principal) | −18,5 % * | −1,17 [−1,73; −0,58] | −18,0 % * | −0,73 [−1,32; −0,14] |
| Reversión 1,5 sin protección | −18,0 % * | −0,96 [−1,50; −0,37] | −18,4 % * | −0,76 [−1,31; −0,18] |
| Reversión 2 con protección | −19,3 % * | −1,15 [−1,71; −0,56] | −19,2 % * | −0,76 [−1,34; −0,19] |
| Reversión 2 sin protección | −18,6 % * | −0,89 [−1,43; −0,30] | −19,2 % * | −0,88 [−1,38; −0,29] |
| Cierre del hueco | −19,0 % * | −0,67 [−1,25; −0,09] | −18,4 % * | −0,49 [−1,11; 0,13] |
| Momentum solo | +22,8 % | 0,36 [−0,22; 0,91] | +85,8 % | 0,85 [0,33; 1,37] |
| Comprar y mantener | +242 % | 0,78 [0,20; 1,44] | +478 % | 0,91 [0,34; 1,53] |

\* Se detuvo para siempre entre 2017 y 2020 al alcanzar el límite de caída del 20 %. Repetidas
sin ese límite, solo como comprobación, las diez combinaciones de reversión pierden igualmente:
entre −11 % y −76 %. Sin ningún costo, nueve de las diez también pierden.

**Conclusiones**

- **Reversión a la media: descartada** en estas formas. No la hunden solo los costos.
- **Selector: descartado.** Rinde menos que usar momentum siempre.
- **El detector no distingue lo que debería.** Tras `tendencia` los movimientos no continúan más
  que en otros estados (`states.csv`). Momentum gana en casi todos los estados, y su mayor ganancia
  media por barra aparece en `turbulento`, donde el selector no opera. Esto se vio después de la
  prueba: es una hipótesis, no un resultado.
- **Momentum en QQQ es lo único prometedor**, pero no supera la validación: con 32 intentos
  declarados, su Sharpe deflactado es 0,107 y se exige 0,95. Además depende de los costos: +85,8 %
  con los estimados, +20,8 % con el doble y −17,7 % con el triple.

El módulo de validación descarta el conjunto y el periodo reservado sigue sin abrirse.

## Prueba anterior con barras de 60 minutos

435 sesiones de Yahoo, del 2024-01-30 al 2025-10-28, momentum sin VWAP. Ninguna combinación mostró
ventaja: selector principal −5,3 % en SPY y +2,7 % en QQQ; reversión principal −7,5 % y −2,8 %. Sus
16 combinaciones cuentan como intentos en la validación.

## Límites

- El periodo desde el 2025-10-29 está reservado y no se ha evaluado.
- Los umbrales (1, 0,5 y 1,75) y no operar en `turbulento` son elecciones a priori, sin probar
  alternativas.
- Al cambiar de estado se adopta la posición que ya tuviera la estrategia elegida.

## Reproducir

```bash
python -m cuantitative_trading.regime.run --vwap \
    --bars /mnt/project-files/data/bars/alpaca/5m --interval 5m --out results/regimen-5m
```

Con datos de Yahoo hay que quitar `--vwap`, porque su volumen no es fiable. `manifest.json` guarda la
huella de los archivos usados.
