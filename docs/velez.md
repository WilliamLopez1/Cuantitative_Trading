# Reglas inspiradas en Oliver Vélez

## Qué enseña

Las fuentes propias consultadas son dos: una [página de su marca](https://olivervelezsession.com/clearing-guia-ov)
(iFundTraders) y el [manual de su curso de 7 días](https://docplayer.net/15754321-Page-1-7-day-master-trader-program-an-introduction-to-trading-for-a-living-chapter-1.html),
alojado por un tercero. Sus vídeos solo se han consultado a través de resúmenes ajenos.

| Idea | Qué dice | Fuente |
|---|---|---|
| Vela elefante | Vela grande frente a las recientes; claramente mayor que las cinco anteriores de su color, sólida y casi sin mecha | Propia |
| Vela con cola | Elefante que se revierte total o parcialmente | Propia (manual) |
| Cola de al menos 2/3 del rango | | [Resumen de un alumno](https://www.academia.edu/29812259/Resumo_M%C3%A9todo_Oliver_Velez) |
| Estado estrecho | Medias de 20 y 200 planas y juntas | Propia |
| Elefante de eliminación | Nace en estado estrecho y supera de golpe cinco velas o más | Propia |
| Entrada | Hacia el final de la vela; en velas de 2 minutos, hacia 1:30 | Propia |
| Stop | Bajo la vela; en la de eliminación, al otro lado del estado estrecho | Propia |
| Salida | Tras dos velas a favor, stop 0,01 USD bajo la vela anterior; o seguir la media de 8 o 20 | Propia (manual) |
| Primeros 20 minutos y ruptura de la primera vela de 2 minutos | | [Resumen de un vídeo](https://yourfinances.in/finance-talks/oliver-velez-market-open-trading-secrets) |
| Riesgo por operación | Ninguna cifra encontrada | |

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
- Quedan fuera la elección de la acción del día, añadir a la posición, las velas en serie ("3 a 5
  velas"), los niveles diarios y cualquier lectura del contexto.
- Vélez opera sobre todo acciones sueltas. SPY y QQQ son un supuesto de este proyecto.
