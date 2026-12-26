# Puente infrarrojo simulado

Cumple [`../contrato-mqtt.md`](../contrato-mqtt.md) sin aparato, para probar una integración sin emitir nada. En pantalla sale lo que emitiría.
Las órdenes, los errores y sus textos son los del firmware del Gear4 ([ir-blaster-unlocked](https://github.com/techthropic/ir-blaster-unlocked)).

```bash
pip install paho-mqtt                     # 2.x
SIM_CLAVE=... python3 puente_simulado.py --broker HOST --usuario USUARIO --base ir/simulador
python3 prueba.py                         # pruebas; levantan su propio broker en 127.0.0.1
```

- También por entorno: `SIM_BROKER`, `SIM_PUERTO`, `SIM_BASE`, `SIM_USUARIO`, `SIM_CLAVE`, `SIM_CONTRATO`. La clave, mejor así: un argumento se ve en la lista de procesos.
- `--contrato 1` arranca como la versión anterior: sin las acciones nuevas y con `estado` de dos campos.
- `--aprender-ms` (3000): lo que tarda en «llegar» una captura inventada, con formato válido y distinta para cada nombre.
- `mantener` con `captura` falla con `captura no se puede mantener`, como en el Gear4. Con `--mantener-capturas`, la acepta.
- Las capturas y los ajustes viven en memoria: al cerrarlo se pierden.

## Fallas a voluntad

Se escriben en su consola o se publican, sin retener, en `BASE/simulador` (ese tópico no es parte del contrato):

| Texto | Qué provoca |
|---|---|
| `perder [S]` | pierde la sesión; con segundos, vuelve sola. Lo que iba por la mitad falla, y `mantener` termina «cortada» |
| `volver` | recupera la sesión, también desde el descanso |
| `ocupado [S]` | chip ocupado (3 s). La orden espera; a los 9 s falla con `sin respuesta` |
| `agotar [N]` | los próximos N `aprender` se agotan a los 31 s (`--agotar-ms`) |
| `incompleta [N]` | los próximos N `aprender` llegan con el comienzo cortado |
| `no-guarda [CAMPO...]` | el aparato acepta ese ajuste y no lo cambia; sin campos, se quita |
| `pilas V` · `descansar` | cambia el voltaje · pone la sesión en `descanso` |
