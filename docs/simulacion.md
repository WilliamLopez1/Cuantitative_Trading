# Simulación, alertas y aviso de reentrenamiento

Código en `src/cuantitative_trading/paper/`. Solo usa dinero ficticio: no contiene ningún conector
con brókers. Solo sale a internet la página, para su tipografía de Google Fonts, y el envío por
WhatsApp si lo activas.

## Uso

| Orden | Qué hace |
|---|---|
| `ct-paper demo --out DIR` | Ejemplo completo con barras inventadas y un cambio de mercado |
| `ct-paper start --bars DIR --interval 5m --live-from FECHA --out DIR` | Empieza una simulación |
| `ct-paper update DIR` | Procesa las barras nuevas desde la última ejecución |
| `ct-paper update DIR --whatsapp` | Además, envía las alertas nuevas por WhatsApp |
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
- La estrategia por defecto es momentum. El estado del mercado se muestra cada 30 minutos como
  información y no cambia las órdenes. Con `--strategy selector`, el [selector](regimen.md) sí decide.
- `--unreliable-volume` evita usar el volumen; es necesario con datos de Yahoo.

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

## Resultado con datos reales

SPY y QQQ, barras de 5 minutos de Alpaca, 186 sesiones del 2025-02-03 al 2025-10-28, netas de costos.
La referencia son las sesiones de febrero de 2016 a enero de 2025.

| Estrategia | Resultado ficticio | Mayor caída | Vigilancia |
|---|---|---|---|
| Momentum | −5,9 % | 9,1 % | «Vigilar» desde el 2025-09-17, por la caída |
| Selector | −1,7 % | 2,5 % | Normal |
| Comprar y mantener | +19,6 % | | |

Ninguna de las dos supera la validación. Este tramo ya formaba parte del periodo de desarrollo, así que
no es una prueba nueva.

## Alertas por WhatsApp

Usa la [API oficial de Meta](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started).
Las alertas llegan a un chat con el número de la aplicación, no con el tuyo.

1. En el [panel de Meta](https://developers.facebook.com/apps), crea una aplicación con el caso de uso
   de WhatsApp. Meta asigna un número de prueba. Añade tu teléfono como destinatario.
2. Crea una plantilla llamada `alerta_simulacion`, categoría Utilidad, idioma Español (`es`), con este
   texto: `Aviso de tu simulación de trading: {{1}} Es dinero ficticio.` Meta debe aprobarla.
3. Crea un token permanente de usuario del sistema; el temporal caduca pronto.
4. Guarda estas variables donde se ejecute el programa, nunca en el repositorio:

| Variable | Contenido |
|---|---|
| `WHATSAPP_TOKEN` | El token |
| `WHATSAPP_PHONE_NUMBER_ID` | Identificador del número de la aplicación |
| `WHATSAPP_TO` | Tu número con código de país, solo cifras |
| `WHATSAPP_TEMPLATE`, `WHATSAPP_LANGUAGE` | Opcionales, si usas otra plantilla o idioma |

5. Comprueba con `ct-paper whatsapp-test`.

Solo se envían avisos y alertas importantes, juntos en un mensaje por ejecución. Las simulaciones
históricas nunca envían nada. Si un envío falla, se reintenta en la siguiente ejecución. Meta
[cobra por mensaje entregado](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing)
de este tipo, según el país.

## Supuestos por confirmar

- SPY y QQQ, 100 000 USD ficticios, costos tipo IBKR Pro y límite diario del 1 %.
- 10 % de falsos avisos al año. Bajarlo retrasa también los avisos correctos.
- Las barras inventadas de `demo` favorecen la tendencia a propósito: no dicen nada del mercado real.
