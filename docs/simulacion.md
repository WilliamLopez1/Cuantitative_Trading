# Simulación, alertas y aviso de reentrenamiento

Código en `src/cuantitative_trading/paper/`. Solo usa dinero ficticio: no contiene ningún conector
con brókers. La página solo pide a internet su tipografía, de Google Fonts.

## Uso

| Orden | Qué hace |
|---|---|
| `ct-paper demo --out DIR` | Ejemplo completo con barras inventadas y un cambio de mercado |
| `ct-paper start --bars DIR --interval 60m --live-from FECHA --out DIR` | Empieza una simulación |
| `ct-paper update DIR` | Procesa las barras nuevas desde la última ejecución |
| `ct-paper page DIR... --out ARCHIVO` | Une varias simulaciones en una página |

Cada carpeta guarda `state.json` (para continuar), `baseline.json` (la referencia), `alerts.jsonl`
(una alerta por línea) e `index.html` (el resumen).

`--validation` acepta el JSON del módulo de validación. Sus retornos deben corresponder a los mismos
símbolos y al mismo reparto que se simulan. Sin ese archivo, la referencia se calcula con las barras
anteriores a `--live-from`, y la estrategia se marca como no demostrada.

**Periodo reservado.** Si `--live-from` es anterior al 29 de octubre de 2025, la simulación se detiene
antes de esa fecha, para no gastar el periodo reservado de la validación.

## Cómo opera

- Las mismas reglas, costos y límites que el [backtest](backtest.md). Una prueba comprueba que, con un
  símbolo, las órdenes y los retornos coinciden.
- Con varios símbolos, la exposición total se reparte a partes iguales y los límites de pérdida se
  aplican a la cuenta entera.
- Si la estrategia tiene `explain`, como el [selector](regimen.md), se guarda el estado del mercado
  cada 30 minutos y se anota una alerta cuando cambia.

## Cuándo avisa de reentrenar

Cada cierre de sesión compara la simulación con la referencia:

| Control | Medida |
|---|---|
| Resultados diarios | CUSUM: evidencia acumulada de que la media ha bajado |
| Caída | Mayor caída desde el máximo |
| Datos | Distancia de Kolmogórov-Smirnov de los últimos 40 días, mantenida 5 días, en volatilidad y tendencia de cada símbolo |

Los umbrales salen de remuestrear por bloques la referencia. Se reparten para que un año sin cambios
produzca un falso aviso con una probabilidad cercana al 10 %, y un falso «vigilar» cercana al 30 %.
El aviso se mantiene hasta que se cambie la referencia. La simulación continúa; no se reentrena sola.

### Qué fiabilidad tiene

Medido con 200 repeticiones por caso, 500 días de referencia y un año en vivo, ambos independientes y
**simulados**. Los rangos cubren Sharpe de 1 a 2 y volatilidad poco o muy persistente:

| Situación | Probabilidad de aviso en un año |
|---|---|
| Nada cambia (falso aviso) | 5 % a 16 % |
| La ventaja desaparece | 20 % a 51 % |
| La ventaja se invierte | 46 % a 93 % |
| La volatilidad sube un 50 % | 88 % a 100 % |

Las filas de la ventaja cuentan solo los controles de resultados y caída.

La conclusión práctica es que un cambio en los datos se ve pronto, pero perder la ventaja puede tardar
más de un año en notarse. Que no haya aviso no demuestra que la estrategia siga funcionando.

## Supuestos por confirmar

- SPY y QQQ, 100 000 USD ficticios, costos tipo IBKR Pro y límite diario del 1 %.
- 10 % de falsos avisos al año. Bajarlo retrasa también los avisos correctos.
- Las alertas van a un archivo y a la terminal. Falta elegir cómo llegan al teléfono.
- Las barras inventadas de `demo` favorecen la tendencia a propósito: no dicen nada del mercado real.
