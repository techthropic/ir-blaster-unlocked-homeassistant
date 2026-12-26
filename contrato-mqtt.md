# Contrato MQTT 2 entre un puente infrarrojo y quien lo use

El puente emite y aprende infrarrojo. Quien lo usa (Home Assistant, un guion) solo conoce este contrato: no sabe si detrás hay un Gear4 u otro aparato.
Implementaciones: [ir-blaster-unlocked](https://github.com/techthropic/ir-blaster-unlocked) (Gear4) y `simulador/` (sin aparato). **Estado (2026-12-26): los dos lo cumplen. La placa anuncia `mantener` y `soltar` desde el 2026-12-26.**

`BASE` es el tópico raíz, configurable en el cliente (en la placa del Gear4, `ir/gear4`). JSON en UTF-8, 1023 bytes como máximo por orden.

| Tópico | Retenido | Qué lleva |
|---|---|---|
| `BASE/orden` | no; una orden retenida se ignora | las órdenes |
| `BASE/resultado` | no | uno por orden |
| `BASE/disponible` | sí | `online` / `offline` |
| `BASE/estado` | sí | sesión, batería y lo que el puente sabe hacer |
| `BASE/capturas` | sí | lista de nombres guardados |
| `BASE/ajustes` | sí | ajustes del aparato, si los tiene (2) |

## Reglas comunes

- `id` (texto, distinto por orden) y `accion` van siempre. Un `id` repetido entre los últimos 16 aceptados se ignora sin contestar.
- `vence_ms`: plazo para que la orden **empiece**. Si vence en la cola, falla y no se emite.
- Resultado: `{"id", "ok", "error"}` y lo que agregue cada acción. **`ok` dice que el chip aceptó, no que el equipo obedeció**: el infrarrojo no contesta.
- `equipo`: `T0812` o hexadecimal (`032C`). `tecla`: nombre o número. `captura`: hasta 15 minúsculas, números o guiones.
- La sesión MQTT es limpia: lo enviado con el puente desconectado se pierde, no sale después. Caben 8 órdenes en cola.
- Un cliente **ignora los campos que no conoce** y no ofrece una acción que no esté en `capacidades`.

## Acciones de la versión 1

| Acción | Campos | Notas |
|---|---|---|
| `emitir` | `equipo`, `tecla`, `veces`, `vence_ms` | |
| `emitir_captura` | `captura`, `vence_ms` | |
| `aprender` | `captura`, `vence_ms` | devuelve `captura` y `datos`; un nombre repetido se sobrescribe solo si aprende bien |
| `cancelar` | | sin turno: detiene los `aprender` en curso y en cola, y la `secuencia` (2). Cada orden detenida contesta `"error": "cancelada"` |
| `guardar_captura` | `captura`, `datos` | |
| `leer_captura`, `borrar_captura` | `captura` | actúan sobre el puente, no sobre el chip |

## Acciones de la versión 2

### `mantener`

`{"id", "accion": "mantener", "equipo" + "tecla" | "captura", "tope_ms": 100-6000, "vence_ms"}`

Emite sin parar hasta `soltar` o hasta `tope_ms`, contado desde que empieza. Otra `mantener` de **la misma** tecla mientras emite corre el tope sin cortar la señal, sin pasar
de `max_mantener_ms` desde el comienzo. La anterior termina en ese momento con `"fin": "renovada"`. El resultado llega al terminar:

| `fin` | `ok` | Cuándo |
|---|---|---|
| `soltada` | true | llegó `soltar` |
| `tope` | true | se cumplió el plazo |
| `renovada` | true | la siguió otra igual |
| `reemplazada` | true | llegó otra orden y la detuvo |
| `cortada` | false | se perdió la sesión en medio |

`max_mantener_ms` se anuncia en `estado`. En el Gear4 es 6000: según su firmware, a los 6,2 s le corta la corriente al chip (sin medir). Si el puente no puede sostener una
captura, falla con `"error": "captura no se puede mantener"`.

### `soltar`

`{"id", "accion": "soltar"}`. Sin `vence_ms` ni turno. Detiene la `mantener` en curso y las que esperan; no toca las demás. Sin nada que soltar, contesta `ok: true`.

### `secuencia`

`{"id", "accion": "secuencia", "equipo", "teclas": [1 a 8], "pausa_ms": 100-2000, "vence_ms"}`

Emite las teclas en orden sin otra orden en medio. `pausa_ms` va del final de una al comienzo de la siguiente. Un solo resultado; si falla, `"paso"` es el índice, desde 0, de la
tecla que falló. No sigue tras una falla.

### `leer_ajustes`

`{"id", "accion": "leer_ajustes"}`. Los pide al aparato y los publica en `ajustes`:

    {"autoapagado_min": 1080, "nombre": "UnityRemote", "perfil": "de_fabrica", "horario": {"activo": false, "desde": 0, "hasta": 0}}

### `escribir_ajustes`

`{"id", "accion": "escribir_ajustes"}` y **solo los campos que cambian**. Valida todo antes de escribir el primero, relee del aparato y publica `ajustes`. `ok` solo si lo releído
coincide; si no, `"error"` nombra el campo.

| Campo | Se escribe | Valores |
|---|---|---|
| `autoapagado_min` | sí | 120 a 1080. En el Gear4 no es exacto: al cumplirse puede apagarse o quedarse encendido |
| `nombre` | sí | 1 a 20 caracteres ASCII imprimibles |
| `perfil` | no | `de_fabrica` o `personalizado` |
| `horario` | no | su efecto no se ha visto |

Un campo de solo lectura o desconocido hace fallar la orden completa, sin escribir nada.

## `estado`

    {"sesion": "conectando|lista|descanso|perdida", "bateria_v": 3.9,
     "contrato": 2, "firmware": "…", "aparato": "Gear4 UnityRemote", "ocupado": null,
     "ultimo_corte": {"motivo": "apagado", "numero": 3},
     "capacidades": ["emitir", "aprender", "mantener", "…"], "max_mantener_ms": 6000}

`ocupado`: `null`, `"aprendiendo"`, `"manteniendo"` o `"secuencia"`. Se publica al cambiar. Sin `contrato`, el cliente supone la versión 1 y solo ofrece sus acciones. Sin
`bateria_v`, el aparato no usa pilas.

`ultimo_corte`, opcional: por qué terminó la última sesión abierta con el aparato. `null` si no ha habido cortes. `numero` cuenta los cortes desde que arrancó el puente; sirve para notar dos
iguales seguidos. **No trae la hora**: la pone quien lo recibe, al ver cambiar el campo; un `estado` retenido puede ser de antes.

| `motivo` | Quiere decir |
|---|---|
| `apagado` | el aparato avisó que se apagaba: con el botón, o por una orden |
| `bateria` | avisó que se apagaba por batería baja |
| `descanso` | avisó que descansaba; suele ser porque se le pidió |
| `sin_aviso` | se cortó sin despedirse: se quedó sin corriente, se alejó o se perdió el enlace |
| `puente` | colgó el puente, por ejemplo porque no le contestaba |
| `otro` | se despidió con un motivo que no conocemos |

Un cliente debe aceptar motivos nuevos. En el Gear4 los motivos salen de su firmware (aviso `A2`).

## Para adaptar otro aparato

Basta con cumplir las reglas comunes, `emitir_captura` o `emitir`, y anunciar en `capacidades` lo que de verdad hace. `ajustes` es opcional.
