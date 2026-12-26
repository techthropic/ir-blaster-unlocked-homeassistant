# IR Blaster Unlocked para Home Assistant

Español · **[English](README.md)**

**Un control remoto universal en tu tablero, para aparatos infrarrojos que dabas por perdidos.** Una integración y una tarjeta: equipos, botones, acciones, gestos y canales favoritos, y todo se edita desde la pantalla.
Dentro de Home Assistant se llama **MQTT IR Remote**.

<img src="docs/demo-es.gif" width="360" alt="La tarjeta en uso: acciones, equipos, volumen, canales favoritos, gestos y el editor de botones">

*Quince segundos con el aspecto clásico, en el simulador y con equipos inventados.*

## ¿Por qué otra tarjeta de infrarrojo?

Home Assistant ya tiene muchas y buenas tarjetas de control remoto. **Esta existe para manejar el Gear4 UnityRemote, y está pensada para otros aparatos con un chip infrarrojo parecido**, de Universal Electronics (UEI), que se
quedaron sin app. Si lo tuyo es un Broadlink o un emisor de ESPHome, te conviene otra. El Gear4 UnityRemote (*Gear4 Unity Remote*, PG467) es un control remoto universal Bluetooth de 2010 para iPhone, y su app ya no está disponible. La tarjeta trae dos aspectos que **hacen lo mismo**:

- **Clásico** (las dos capturas de la izquierda, abajo): recrea la interfaz de la app original del Gear4.
- **Home Assistant** (las dos de la derecha): las mismas funciones, con los colores y el estilo de tu tema.

![La tarjeta en sus dos aspectos: clásico a la izquierda, Home Assistant a la derecha](docs/looks-es.png)

![Un Gear4 UnityRemote al lado de la placa ESP32 que lo maneja](docs/gear4-esp32.jpg)

*El Gear4 UnityRemote de 2010 y la placa ESP32 que lo conecta con Home Assistant.*

> **Este proyecto tiene dos partes. Lo más probable es que quieras las dos.**
> 1. **[ir-blaster-unlocked](https://github.com/techthropic/ir-blaster-unlocked)**: el puente que emite el infrarrojo (hoy, un ESP32 y un Gear4 UnityRemote) y la lista de aparatos probados y por probar. **Empieza por ahí.**
> 2. **Este repo**: la integración y la tarjeta.
>
> Se entienden por el [contrato MQTT 2](contrato-mqtt.md). La integración 0.1 funciona con el puente 0.1 y con cualquier otro que cumpla el contrato. ¿Usas un asistente de IA? Dale [AGENTS.md](AGENTS.md).

**Estado: beta.** Probada en Home Assistant 2026.11.3, que es la versión mínima. Sin relación con Home Assistant, Gear4 ni Universal Electronics, ni aval de ellos.

## Instalar

Necesitas la integración MQTT configurada y un puente en línea (o el [simulador](simulador/README.md), para conocerla sin aparatos).

1. **Ajustes → Marketplace → Agregar desde un enlace** («Add from link») y pega `https://github.com/techthropic/ir-blaster-unlocked-homeassistant`. Home Assistant te pide conectar una cuenta de GitHub.
   (HACS pasó a ser el [Marketplace](https://www.home-assistant.io/integrations/marketplace/) integrado en 2026.11.) A mano: copia `custom_components/mqtt_ir_remote/` a la carpeta `custom_components/` de tu configuración.
2. Reinicia Home Assistant.
3. **Ajustes → Dispositivos y servicios → Agregar integración → MQTT IR Remote.** Pide un nombre y el tópico base del puente: `ir/gear4` para el Gear4.
4. Agrega la tarjeta a un tablero: `type: custom:mqtt-ir-remote-card`. Se carga sola; si no aparece, recarga la página sin caché.

Opciones de la tarjeta: `start` (`actions` o `devices`), `entry_id` si tienes varios puentes, `battery_cells` (3 si no se pone) y `look` (`classic` o `ha`).

## Qué hace

![Tablero con accesos rápidos, equipos y el control](docs/dashboard-es.png)

*Las acciones y los equipos son entidades normales: también sirven como accesos rápidos en cualquier tablero. Cada persona elige en Configuración
cuál de los dos aspectos usar.*

- **Equipos**: páginas de 9 botones, teclado, flechas, gestos y canales favoritos. Un asistente halla el código probando, o empiezas vacío y le enseñas.
- **Editor**: nombre, ícono, color, lugar, repetir al mantener, y aprender una tecla de otro control. Solo para administradores.
- **Acciones**: qué equipos encender o apagar, una espera y pasos (teclas, esperas, canales, servicios de Home Assistant). Cada una es también un `button`.
- **Un `remote` por equipo**: `remote.turn_on`, `remote.turn_off` y `remote.send_command`.
- **Respaldo** en Home Assistant de los códigos aprendidos, que se recargan si el puente los pierde.
- **Último corte**: por qué y cuándo se perdió la conexión con el aparato (botón, pilas, descanso o sin aviso), en Configuración y como sensor. El motivo «botón» solo se ha probado con el simulador.
- En inglés y español.

![Canales favoritos, panel de gestos y editor de botones](docs/shortcuts-es.png)

*Canales favoritos, panel de gestos y editor de botones. Capturas hechas con el simulador y equipos inventados.*

## Qué conviene saber

- **El infrarrojo no confirma nada.** El estado es *supuesto*, salvo que asignes una entidad que de verdad lo sepa, como un `media_player`.
- Si un equipo solo tiene «alternar» y no se sabe cómo está, una acción no lo toca y lo avisa.
- **Cualquier usuario puede usar el control y ejecutar acciones**, incluidas las que llaman servicios de Home Assistant, igual que con un script. Crear y editar, solo un administrador.
- Si se cae la conexión mientras mantienes una tecla, el puente para solo en 1,5 s.

## ¿Lo usaste con otro aparato? Cuéntalo

Si la tarjeta te funcionó con algo que no sea el Gear4, **esté o no en la [lista de aparatos](https://github.com/techthropic/ir-blaster-unlocked/blob/main/README.es.md#aparatos), [repórtalo](https://github.com/techthropic/ir-blaster-unlocked/issues/new?template=device-report.md)**: así crece el número de aparatos
resucitados. Si no funcionó, también sirve. Los reportes de aparatos van en el otro repo; los problemas de la tarjeta, en este.

## Las marcas no van incluidas

El asistente busca por marca solo si armas tú esa lista, porque sus fuentes prohíben copiarlas. Las [razones y los pasos](https://github.com/techthropic/ir-blaster-unlocked/blob/main/docs/brands.es.md)
están en el otro repo. Con los dos repos clonados uno al lado del otro, `python3 actualizar_datos.py` escribe `custom_components/mqtt_ir_remote/data/brands.tsv`; cópialo al mismo lugar en tu Home Assistant y reinicia.
Una actualización puede borrarlo: vuelve a copiarlo. Sin él, el asistente prueba códigos por tipo de equipo.

## Pruebas

`python3 simulador/prueba.py` solo necesita `paho-mqtt`. Las de `tests/` necesitan un Home Assistant desechable y el simulador. ⚠ **Nunca las corras contra tu instalación real: borran y reemplazan los equipos.**

## Quién lo hace

El control seguía funcionando. Lo que desapareció fue la app.

¿Quién decide cuándo deja de servir algo que ya pagaste? Es una de las preguntas de **Techthropic**, un canal documental sobre cómo la tecnología transforma la cultura, el poder, la economía y la vida diaria. Los primeros documentales están en camino:
**[suscríbete en YouTube para ver el primero](https://www.youtube.com/@Techthropic)**.

También en [Instagram](https://www.instagram.com/techthropic) · [TikTok](https://www.tiktok.com/@techthropic) · [X](https://x.com/techthropic)

GPL-3.0-or-later. Hecho con Claude (Anthropic) como asistente de programación.
