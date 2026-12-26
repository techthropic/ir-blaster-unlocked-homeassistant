/* MQTT IR Remote: tarjeta de control remoto universal. Sin dependencias ni compilación.
 * SPDX-License-Identifier: GPL-3.0-or-later */
(() => {
  "use strict";
  const DOMAIN = "mqtt_ir_remote";
  const SLOTS = 9;
  const HOLD_AFTER = 400; // ms presionado antes de empezar a repetir
  const HOLD_RENEW = 800; // ms entre renovaciones; el puente para solo a los 1500
  const HOLD_MAX = 15000; // pase lo que pase, una presión no emite más que esto
  // Carga aproximada según el voltaje de cada pila en reposo. Es una estimación: depende de la marca, la edad y la temperatura
  const CELLS = {
    alkaline: [[1, 0], [1.1, 10], [1.2, 25], [1.3, 50], [1.4, 72], [1.5, 92], [1.55, 100]],
    nimh: [[1, 0], [1.1, 8], [1.15, 15], [1.2, 35], [1.25, 60], [1.3, 80], [1.35, 92], [1.4, 100]],
  };
  const LOW_CELL = 1.1; // V por pila: a partir de aquí se avisa
  const MOVED = 12; // px: a partir de aquí el dedo se desliza, no mantiene

  // tecla del contrato: [ícono, español, inglés]
  const KEYS = {
    power: ["mdi:power", "Encendido", "Power"], encender: ["mdi:power-on", "Encender", "On"], apagar: ["mdi:power-off", "Apagar", "Off"],
    "canal+": ["mdi:chevron-up", "Canal +", "Channel +"], "canal-": ["mdi:chevron-down", "Canal −", "Channel −"],
    "vol+": ["mdi:volume-plus", "Volumen +", "Volume +"], "vol-": ["mdi:volume-minus", "Volumen −", "Volume −"],
    silencio: ["mdi:volume-mute", "Silencio", "Mute"], entrada: ["mdi:import", "Entrada", "Input"], menu: ["mdi:menu", "Menú", "Menu"],
    guia: ["mdi:television-guide", "Guía", "Guide"], salir: ["mdi:exit-to-app", "Salir", "Exit"], atras: ["mdi:keyboard-return", "Atrás", "Back"],
    arriba: ["mdi:arrow-up-bold", "Arriba", "Up"], abajo: ["mdi:arrow-down-bold", "Abajo", "Down"],
    izquierda: ["mdi:arrow-left-bold", "Izquierda", "Left"], derecha: ["mdi:arrow-right-bold", "Derecha", "Right"],
    ok: ["mdi:checkbox-blank-circle-outline", "OK", "OK"], info: ["mdi:information-outline", "Info", "Info"],
    hdmi1: ["mdi:video-input-hdmi", "HDMI 1", "HDMI 1"], hdmi2: ["mdi:video-input-hdmi", "HDMI 2", "HDMI 2"],
    hdmi3: ["mdi:video-input-hdmi", "HDMI 3", "HDMI 3"], hdmi4: ["mdi:video-input-hdmi", "HDMI 4", "HDMI 4"],
  };
  for (let i = 0; i < 10; i++) KEYS[i] = [`mdi:numeric-${i}`, String(i), String(i)];
  const PANELS = {
    numpad: ["mdi:dialpad", "Números", "Number pad"], arrows: ["mdi:gamepad-round", "Flechas", "Arrows"],
    gestures: ["mdi:gesture-swipe", "Gestos", "Gestures"], favorites: ["mdi:star", "Favoritos", "Favorites"],
  };
  const TYPES = {
    T: ["mdi:television", "Televisor", "TV"], C: ["mdi:set-top-box", "Cable o IPTV", "Cable or IPTV"], S: ["mdi:satellite-uplink", "Satélite", "Satellite"],
    Y: ["mdi:disc-player", "DVD o Blu-ray", "DVD or Blu-ray"], R: ["mdi:audio-video", "Receptor de audio", "Audio receiver"],
    M: ["mdi:audio-video", "Audio", "Audio"], A: ["mdi:amplifier", "Amplificador", "Amplifier"], V: ["mdi:cassette", "VCR", "VCR"],
    N: ["mdi:projector", "Accesorio de video", "Video accessory"], D: ["mdi:disc", "CD", "CD player"], H: ["mdi:home-automation", "Control del hogar", "Home control"],
  };
  const COLORS = ["", "#e53935", "#fb8c00", "#fdd835", "#43a047", "#00acc1", "#3f7fe0", "#8e5bd6", "#d6588f"];
  const ICONS = ["mdi:television", "mdi:movie-open", "mdi:music", "mdi:radio", "mdi:gamepad-variant", "mdi:netflix", "mdi:youtube", "mdi:home", "mdi:play", "mdi:pause", "mdi:stop",
    "mdi:rewind", "mdi:fast-forward", "mdi:skip-next", "mdi:skip-previous", "mdi:record", "mdi:star", "mdi:power", "mdi:weather-night", "mdi:tools", "mdi:aspect-ratio", "mdi:format-list-numbered", "mdi:square", "mdi:fan", "mdi:air-conditioner", "mdi:lightbulb"];

  const T = {
    es: {
      cut: "Último corte", cut_apagado: "Se apagó", cut_bateria: "Pilas bajas", cut_descanso: "Entró en descanso", cut_sin_aviso: "Sin aviso", cut_puente: "Colgó el puente", cut_otro: "Otro motivo", cut_when: "hora desconocida",
      look: "Aspecto", look_classic: "Clásico", look_ha: "Home Assistant",
      bat_show: "Mostrar las pilas como", bat_kind: "Tipo de pilas", alkaline: "Alcalinas", nimh: "Recargables", bat_note: "El porcentaje se calcula con el voltaje y es aproximado.", bat_low: "Cambia las pilas",
      e_disconnected: "Sin conexión con Home Assistant", e_conflict: "Cambió desde otra pantalla mientras lo editabas. Cancela y vuelve a entrar para no perder ese cambio",
      actions: "Acciones", devices: "Equipos", config: "Configuración", edit: "Editar", done: "Listo", save: "Guardar", cancel: "Cancelar", del: "Borrar", back: "Atrás", add: "Agregar",
      on: "encender", off: "apagar", power: "encendido", help: "ayuda", offline: "El puente no está conectado", connecting: "Conectando con el puente…", no_entry: "Agrega «MQTT IR Remote» en Ajustes → Dispositivos y servicios.",
      no_actions: "Aún no hay acciones. Una acción enciende los equipos, elige la entrada y manda lo demás con un toque.", no_devices: "Aún no hay equipos.", add_device: "Agregar equipo", edit_device: "Nombre, código, gestos y canales", add_action: "Crear acción",
      assumed: "supuesto", real: "real", is_on: "Encendido", is_off: "Apagado", unknown: "No se sabe", muted: "En silencio", all: "Todos los equipos",
      running: "Ejecutando", failed: "No se completó", finished: "Listo", cancelled: "Cancelada", skipped: "sin tecla directa y con estado desconocido: no se tocó",
      name: "Nombre", icon: "Ícono", color: "Color", continuous: "Repetir al mantener presionado", test: "Probar", learn: "Aprender para esta tecla", relearn: "Aprender otra vez", unlearn: "Volver a la del código",
      learned: "Aprendida de un control", from_code: "Del código {0}", move: "Mover", move_hint: "Toca el lugar de destino", key: "Tecla", pick_key: "Elige una tecla", panels: "Paneles", other_keys: "Otras teclas del código",
      new_key: "Tecla nueva, aprendida de un control", new_key_name: "Nombre de la tecla nueva", mine: "Aprendidas", guess: "nombre supuesto", listening: "Escuchando…", listen_help: "Pon el control a unos 3 cm del receptor, apuntándole de frente, y presiona la tecla medio segundo.",
      learned_ok: "Tecla aprendida", add_page: "Agregar página", del_page: "Borrar esta página", empty_favs: "Aún no hay canales favoritos.", add_fav: "Agregar canal", channel: "Canal", enter: "Terminar con OK", delimiter: "Tecla del punto (7.1)", none: "Ninguna",
      gesture_hint: "Desliza o toca", up: "Deslizar arriba", down: "Deslizar abajo", left: "Deslizar a la izquierda", right: "Deslizar a la derecha", tap: "Un toque", double_tap: "Doble toque",
      device_type: "Tipo", code: "Código", state_entity: "Entidad con el estado real (opcional)", state_entity_help: "Por ejemplo, media_player.sala. Sin ella, el estado es supuesto.", gestures: "Gestos", favorites: "Canales favoritos", order: "Orden",
      brand: "Marca", brand_search: "Buscar marca", not_listed: "Mi marca no está", by_type: "Probar por tipo de equipo", learn_only: "Equipo vacío, con teclas aprendidas", pick_type: "¿Qué tipo de equipo es?", testing: "Probando códigos", test_with: "Probar con", test_prompt: "Apunta el puente al equipo y presiona Probar. ¿Respondió?", yes: "Sí, respondió", no: "No, el siguiente", prev: "Anterior", no_more: "No quedan códigos. Puedes crear el equipo vacío y aprender sus teclas.", code_n: "Código {0} de {1}", one_source: "una sola fuente",
      ac_devices: "Equipos: cómo deben quedar", wait: "Espera después de encender", seconds: "segundos", steps: "Pasos", add_step: "Agregar paso", step_key: "Tecla", step_wait: "Espera", step_fav: "Canal favorito", step_service: "Servicio de Home Assistant", service: "Servicio", entity: "Entidad (opcional)", ignore: "No tocar", own_screen: "Pantalla de la acción", edit_screen: "Editar sus botones",
      bridge: "Puente", device: "Aparato", session: "Sesión", battery: "Pilas", firmware: "Versión", captures: "Códigos aprendidos", in_use: "en uso", only_ha: "solo en Home Assistant", only_bridge: "sin respaldo", restore: "Recargar en el puente los que falten", restored: "{0} recargados, {1} fallaron", backup: "Copia de la configuración", export: "Descargar copia", import: "Cargar copia", import_ask: "Reemplaza los equipos y las acciones actuales.", import_sure: "Se perderá lo que hay ahora. Toca otra vez para elegir el archivo.",
      settings: "Ajustes del aparato", read: "Leer del aparato", auto_off: "Autoapagado (minutos, 120 a 1080)", auto_off_help: "No es exacto: al cumplirse puede apagarse o seguir encendido. Si se apaga, quizá haya que prenderlo con su botón.", bt_name: "Nombre del aparato", profile: "Perfil de conexión", schedule: "Horario", read_only: "solo lectura", de_fabrica: "de fábrica", personalizado: "personalizado", inactive: "inactivo", active: "activo", saved: "Guardado",
      help_title: "¿Qué no quedó bien?", help_text: "El infrarrojo no confirma nada, así que el estado se supone. Corrígelo aquí o manda la orden otra vez.", resend: "Mandar", mark: "Marcar como", sure: "¿Seguro? Toca otra vez para borrar", saving: "Guardando…",
      e_offline: "El puente no está conectado", e_timeout: "El puente no contestó a tiempo", e_unsupported: "Este puente no ofrece esa función", e_not_learned: "Esa tecla no existe en este equipo. Apréndela primero", e_busy: "Hay otra cosa en curso", e_cancelled: "Cancelado", e_no_delimiter: "Falta elegir la tecla del punto en el equipo", e_in_use: "Ese código está en uso", e_unauthorized: "Solo un administrador puede editar", e_no_file: "Ese archivo no es una copia válida",
    },
    en: {
      cut: "Last disconnection", cut_apagado: "Turned off", cut_bateria: "Low batteries", cut_descanso: "Went to rest", cut_sin_aviso: "No warning", cut_puente: "Bridge hung up", cut_otro: "Other reason", cut_when: "unknown time",
      look: "Look", look_classic: "Classic", look_ha: "Home Assistant",
      bat_show: "Show batteries as", bat_kind: "Battery type", alkaline: "Alkaline", nimh: "Rechargeable", bat_note: "The percentage is worked out from the voltage and is approximate.", bat_low: "Replace the batteries",
      e_disconnected: "Not connected to Home Assistant", e_conflict: "It changed on another screen while you were editing. Cancel and reopen it to keep that change",
      actions: "Actions", devices: "Devices", config: "Configuration", edit: "Edit", done: "Done", save: "Save", cancel: "Cancel", del: "Delete", back: "Back", add: "Add",
      on: "on", off: "off", power: "power", help: "help", offline: "The bridge is offline", connecting: "Connecting to the bridge…", no_entry: "Add “MQTT IR Remote” under Settings → Devices & services.",
      no_actions: "No actions yet. An action turns devices on, picks the input and sends the rest with one tap.", no_devices: "No devices yet.", add_device: "Add device", edit_device: "Name, code, gestures and channels", add_action: "Create action",
      assumed: "assumed", real: "real", is_on: "On", is_off: "Off", unknown: "Unknown", muted: "Muted", all: "All devices",
      running: "Running", failed: "Did not finish", finished: "Done", cancelled: "Cancelled", skipped: "no direct key and unknown state: left alone",
      name: "Name", icon: "Icon", color: "Color", continuous: "Repeat while held", test: "Test", learn: "Learn for this key", relearn: "Learn again", unlearn: "Back to the code's key",
      learned: "Learned from a remote", from_code: "From code {0}", move: "Move", move_hint: "Tap the destination", key: "Key", pick_key: "Pick a key", panels: "Panels", other_keys: "Other keys in the code",
      new_key: "New key, learned from a remote", new_key_name: "Name of the new key", mine: "Learned", guess: "unconfirmed name", listening: "Listening…", listen_help: "Hold the remote about 3 cm from the receiver, pointing straight at it, and press the key for half a second.",
      learned_ok: "Key learned", add_page: "Add page", del_page: "Delete this page", empty_favs: "No favorite channels yet.", add_fav: "Add channel", channel: "Channel", enter: "Finish with OK", delimiter: "Dot key (7.1)", none: "None",
      gesture_hint: "Swipe or tap", up: "Swipe up", down: "Swipe down", left: "Swipe left", right: "Swipe right", tap: "Tap", double_tap: "Double tap",
      device_type: "Type", code: "Code", state_entity: "Entity with the real state (optional)", state_entity_help: "For example, media_player.living_room. Without it, the state is assumed.", gestures: "Gestures", favorites: "Favorite channels", order: "Order",
      brand: "Brand", brand_search: "Search brand", not_listed: "My brand is not listed", by_type: "Try by device type", learn_only: "Empty device, with learned keys", pick_type: "What kind of device is it?", testing: "Testing codes", test_with: "Test with", test_prompt: "Point the bridge at the device and press Test. Did it respond?", yes: "Yes, it did", no: "No, next one", prev: "Previous", no_more: "No codes left. You can create an empty device and learn its keys.", code_n: "Code {0} of {1}", one_source: "single source",
      ac_devices: "Devices: how they should end up", wait: "Wait after powering on", seconds: "seconds", steps: "Steps", add_step: "Add step", step_key: "Key", step_wait: "Wait", step_fav: "Favorite channel", step_service: "Home Assistant service", service: "Service", entity: "Entity (optional)", ignore: "Leave alone", own_screen: "Action screen", edit_screen: "Edit its buttons",
      bridge: "Bridge", device: "Device", session: "Session", battery: "Batteries", firmware: "Version", captures: "Learned codes", in_use: "in use", only_ha: "only in Home Assistant", only_bridge: "not backed up", restore: "Reload missing codes to the bridge", restored: "{0} reloaded, {1} failed", backup: "Configuration copy", export: "Download copy", import: "Load copy", import_ask: "Replaces the current devices and actions.", import_sure: "What you have now will be lost. Tap again to choose the file.",
      settings: "Hardware settings", read: "Read from the hardware", auto_off: "Auto-off (minutes, 120 to 1080)", auto_off_help: "Not exact: when due it may turn off or stay on. If it turns off you may need its button to wake it.", bt_name: "Hardware name", profile: "Connection profile", schedule: "Schedule", read_only: "read only", de_fabrica: "factory", personalizado: "custom", inactive: "inactive", active: "active", saved: "Saved",
      help_title: "What went wrong?", help_text: "Infrared never confirms anything, so the state is assumed. Fix it here or send the command again.", resend: "Send", mark: "Mark as", sure: "Sure? Tap again to delete", saving: "Saving…",
      e_offline: "The bridge is offline", e_timeout: "The bridge did not answer in time", e_unsupported: "This bridge does not offer that", e_not_learned: "This device has no such key. Learn it first", e_busy: "Something else is in progress", e_cancelled: "Cancelled", e_no_delimiter: "Pick the dot key for this device first", e_in_use: "That code is in use", e_unauthorized: "Only an administrator can edit", e_no_file: "That file is not a valid copy",
    },
  };

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const clone = (o) => JSON.parse(JSON.stringify(o));
  const uid = () => Array.from(crypto.getRandomValues(new Uint8Array(5)), (b) => b.toString(16).padStart(2, "0")).join("");
  const icon = (i, cls = "") => `<ha-icon icon="${esc(i || "mdi:remote")}" class="${cls}"></ha-icon>`;
  const emptyPage = () => ({ name: "", slots: Array(SLOTS).fill(null) });

  const CSS = `
  :host{display:block;container-type:inline-size}
  *{box-sizing:border-box}
  .box{scroll-margin-top:72px;--fg:#f2f4f7;--dim:#a9b0ba;--line:#3a4049;--key:#1b1e23;--key2:#2a2e35;--accent:#5aa9ff;max-width:440px;margin:0 auto;border-radius:22px;overflow:hidden;
    background:linear-gradient(#3b4048,#23262b 30%,#1a1c20);color:var(--fg);font-family:var(--ha-font-family-body,Roboto,sans-serif);font-size:15px;box-shadow:0 2px 10px #0006;position:relative;display:flex;flex-direction:column;min-height:620px}
  button,input,select{font:inherit;color:inherit}
  button{cursor:pointer;border:0;background:none;-webkit-tap-highlight-color:transparent}
  button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
  button:disabled{opacity:.4;cursor:default}
  header{min-height:57px;display:grid;grid-template-columns:minmax(76px,auto) 1fr minmax(76px,auto);align-items:center;gap:6px;padding:10px;background:linear-gradient(#2c3037,#15171a);border-bottom:1px solid #000}
  header h2{margin:0;font-size:18px;font-weight:600;text-align:center;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  header button{min-height:36px;padding:0 12px;border-radius:8px;background:#444b55;font-size:14px;justify-self:start;white-space:nowrap;display:inline-flex;align-items:center;gap:4px}
  header button.r{justify-self:end}
  header button.p,.btn.p{background:#2f6fd0}
  main{flex:1;padding:14px;display:flex;flex-direction:column;gap:12px}
  nav{display:grid;grid-template-columns:repeat(3,1fr);background:#0d0e10;border-top:1px solid #000}
  nav button{padding:9px 4px 8px;color:var(--dim);font-size:12px;display:flex;flex-direction:column;align-items:center;gap:2px;min-height:54px}
  nav button.sel{color:var(--accent);background:#1d2126}
  .stat{display:flex;align-items:center;justify-content:space-between;gap:8px;height:30px;padding:0 8px 0 18px;background:#121417;color:var(--dim);font-size:12.5px;font-variant-numeric:tabular-nums}
  .stat .dot{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:7px;background:#43a047}.stat .dot.off{background:#e05050}
  .stat .who{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .bat{display:inline-flex;align-items:center;gap:6px;white-space:nowrap;color:var(--fg);font-size:12.5px;font-weight:600}
  .stat .bat{height:30px;padding:0 10px}.stat .bat.old{opacity:.5}
  .bat i{position:relative;box-sizing:border-box;width:25px;height:13px;border:1.5px solid currentColor;border-radius:4px;padding:1.5px;margin-right:3px;flex:none}
  .bat i::after{content:"";position:absolute;right:-4px;top:2.5px;width:2px;height:5px;border-radius:0 2px 2px 0;background:currentColor}
  .bat i b{display:block;height:100%;border-radius:1.5px;background:#4caf50}.bat.low{color:#ff8a80}.bat.low i b{background:#ff5a4f}
  .opt{display:flex;gap:8px;padding:0 14px 12px;background:var(--key)}
  .opt button{flex:1;min-height:44px;border-radius:9px;border:1px solid #59616c;display:flex;align-items:center;justify-content:center}
  .opt button[aria-pressed=true]{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent);background:#1c2f47}
  .opt+small{display:block;padding:0 14px 12px;background:var(--key);color:var(--dim);font-size:12.5px}
  .banner{padding:8px 12px;font-size:13.5px;display:flex;gap:8px;align-items:center;justify-content:space-between;background:#5d4300}
  .banner.bad{background:#7d1f1f}.banner.ok{background:#1f5a2c}.banner.info{background:#1c3f6b}
  .banner button{text-decoration:underline;min-height:28px;white-space:nowrap}
  .frame{border:1px solid #000;border-radius:14px;overflow:hidden;box-shadow:0 0 0 1px #4a505a}
  .trap{display:flex;margin:0 auto -1px;width:68%;clip-path:polygon(9% 0,91% 0,100% 100%,0 100%)}
  .trap button{flex:1;min-height:40px;font-weight:600;font-size:15px;background:linear-gradient(#b52a22,#7c1410)}
  .trap button.on{background:linear-gradient(#37993c,#1c6321)}
  .trap.bot{clip-path:polygon(0 0,100% 0,91% 100%,9% 100%);margin:-1px auto 0;width:52%}
  .trap.bot button{background:linear-gradient(#5b2a9b,#3c1473)}
  .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:#000}
  .k{position:relative;min-width:0;min-height:98px;padding:8px 4px;background:linear-gradient(var(--key2),var(--key) 48%,#0e1013 50%);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:7px;touch-action:manipulation;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
  .grid,.grid .k{touch-action:pan-y}
  .k ha-icon{--mdc-icon-size:34px;pointer-events:none}
  .k span{font-size:12.5px;line-height:1.15;max-width:100%;overflow:hidden;text-overflow:ellipsis;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;color:#dfe3e8;pointer-events:none}
  .k.num{font-size:32px;font-weight:600}
  .k.down{background:linear-gradient(#2f6fd0,#1b4a94)}
  .k.empty{background:var(--key)}
  .k i.x,.k i.t{position:absolute;top:5px;left:5px;--mdc-icon-size:16px;color:var(--dim)}
  .k.sel{box-shadow:inset 0 0 0 3px var(--accent)}
  .dots{display:flex;justify-content:center;flex-wrap:wrap;margin:-6px 0}
  .dots button{width:44px;height:44px;display:grid;place-items:center}
  .dots button::after{content:"";width:9px;height:9px;border-radius:50%;background:#6b727c}
  .dots button.sel::after{background:#fff}
  .list{display:flex;flex-direction:column;border-radius:14px;overflow:hidden;background:#000;gap:1px;border:1px solid #000;box-shadow:0 0 0 1px #4a505a}
  .row{display:flex;align-items:center;gap:12px;padding:11px 14px;min-height:56px;background:linear-gradient(var(--key2),var(--key));text-align:left;width:100%}
  .row .g{flex:1;min-width:0}.row .g b{display:block;font-weight:600;overflow-wrap:anywhere}.row .g small{color:var(--dim);font-size:12.5px;display:block;overflow-wrap:anywhere}
  .row ha-icon.big{--mdc-icon-size:32px}
  .row .ib{width:38px;height:38px;display:grid;place-items:center;border-radius:8px;background:#3a414b;flex:none}
  .seg{display:inline-flex;border-radius:8px;overflow:hidden;border:1px solid #555c66;flex:none}
  .seg button{padding:0 11px;min-height:36px;background:#2a2f36;font-size:13px}
  .seg button.sel{background:#2f6fd0}
  h3{margin:6px 2px -4px;font-size:14px;color:var(--dim);font-weight:600}
  p{margin:0;line-height:1.4}.dim{color:var(--dim);font-size:13px}.c{text-align:center}
  .btn{min-height:44px;padding:8px 16px;border-radius:10px;background:#434b56;display:flex;align-items:center;justify-content:center;gap:8px;width:100%}
  .btn.d{background:#8a2420}.btn.g{background:#24782c}
  .two{display:grid;grid-template-columns:1fr 1fr;gap:10px}
  label.f{display:flex;flex-direction:column;gap:5px;font-size:13px;color:var(--dim)}
  label.f input,label.f select,.inp{width:100%;min-width:0;min-height:42px;padding:8px 10px;border-radius:8px;border:1px solid #59616c;background:#14161a;color:var(--fg);font-size:16px}
  label.c1{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:44px}
  label.c1 input{width:22px;height:22px;accent-color:#2f6fd0}
  .sw{display:flex;flex-wrap:wrap;gap:8px}.sw button{width:36px;height:36px;border-radius:50%;border:2px solid #59616c;background:#e9ecf0}.sw button.sel{border-color:#fff;box-shadow:0 0 0 2px var(--accent)}
  .ics{display:flex;flex-wrap:wrap;gap:6px}.ics button{width:40px;height:40px;border-radius:8px;background:#2a2f36;display:grid;place-items:center}.ics button.sel{background:#2f6fd0}
  .pad{flex:1;min-height:340px;border-radius:14px;background:#15171a;box-shadow:inset 0 0 40px #000,0 0 0 1px #4a505a;display:grid;grid-template:44px 1fr 44px/1fr;place-items:center;touch-action:none;user-select:none;-webkit-user-select:none;color:var(--dim);font-size:13px;position:relative;cursor:pointer}
  .pad .l,.pad .rr{position:absolute;top:50%;transform:translateY(-50%);max-width:26%;text-align:center}.pad .l{left:10px}.pad .rr{right:10px}
  .pad.hit{background:#1b4a94;color:#fff}
  .steps .row{min-height:52px;padding:8px 10px}
  .toast{position:absolute;left:14px;right:14px;bottom:68px;background:#0b0c0e;border:1px solid #6b727c;border-radius:10px;padding:11px 14px;text-align:center;z-index:5}
  .toast.bad{border-color:#e05a50}
  .sheet{position:absolute;inset:0;background:#000b;z-index:4;display:flex;align-items:center;padding:18px}
  .sheet>div{background:#2a2e35;border-radius:16px;padding:18px;width:100%;display:flex;flex-direction:column;gap:14px}
  .pulse{animation:p 1.1s infinite alternate;color:#ff5a4d;--mdc-icon-size:56px;margin:0 auto}@keyframes p{to{opacity:.25}}
  @media (prefers-reduced-motion:reduce){.pulse{animation:none}}
  summary{min-height:44px;display:flex;align-items:center;cursor:pointer;color:var(--accent)}
  input[type=file]{display:none}
  .row .ib.armed{background:#8a2420}
  /* Aspecto «Home Assistant»: los colores, bordes y radios del tema que esté puesto. Solo estilo: los tamaños para tocar no cambian */
  .box.ha{--fg:var(--primary-text-color,#212121);--dim:var(--secondary-text-color,#727272);--line:var(--divider-color,#e0e0e0);--card:var(--ha-card-background,var(--card-background-color,#fff));--key:var(--card);--key2:var(--card);
    --accent:var(--primary-color,#03a9f4);--on:var(--text-primary-color,#fff);--soft:color-mix(in srgb,var(--fg) 8%,var(--card));--tint:color-mix(in srgb,var(--accent) 18%,var(--card));--bad:var(--error-color,#db4437);--good:var(--success-color,#43a047);--rad:var(--ha-card-border-radius,12px);
    background:none;box-shadow:none;border-radius:0;overflow:visible}
  .ha .stat,.ha header{background:none;border:0}.ha .stat{padding:0 0 0 6px}
  .ha header{padding:4px 0 6px}.ha header h2{font-weight:500}
  .ha header button,.ha .btn,.ha .row .ib,.ha .ics button{background:var(--soft)}
  .ha header button{border-radius:18px}.ha .btn{border-radius:var(--rad)}
  .ha header button.p,.ha .btn.p,.ha .ics button.sel,.ha .seg button.sel{background:var(--accent);color:var(--on)}
  .ha .btn.d,.ha .row .ib.armed{background:var(--bad);color:var(--on)}.ha .btn.g{background:var(--good);color:var(--on)}
  .ha main{padding:8px 0 14px}
  .ha nav,.ha .list,.ha .pad{background:var(--card);border:1px solid var(--line);border-radius:var(--rad);box-shadow:var(--ha-card-box-shadow,none);overflow:hidden}
  .ha nav button.sel{background:var(--tint)}
  .ha .bat.low{color:var(--bad)}.ha .bat.low i b{background:var(--bad)}.ha .bat i b{background:var(--good)}
  .ha .stat .dot{background:var(--good)}.ha .stat .dot.off{background:var(--bad)}
  .ha .frame{border:0;border-radius:0;box-shadow:none;overflow:visible}
  .ha .grid{gap:8px;background:none}
  .ha .k{min-height:92px;background:var(--card);border:1px solid var(--line);border-radius:var(--rad);box-shadow:var(--ha-card-box-shadow,none)}
  .ha .k span{color:var(--fg)}.ha .k ha-icon{--mdc-icon-size:28px}.ha .k i ha-icon{--mdc-icon-size:16px}
  .ha .k.down{background:var(--tint);border-color:var(--accent)}
  .ha .k.empty{background:none;border-style:dashed}.ha div.k.empty{visibility:hidden}
  .ha .k.sel{box-shadow:inset 0 0 0 2px var(--accent)}
  .ha .trap{width:100%;clip-path:none;gap:8px;margin:0 0 8px}.ha .trap.bot{width:100%;clip-path:none;margin:8px 0 0}
  .ha .trap button{min-height:44px;border-radius:var(--rad);font-weight:500;background:color-mix(in srgb,var(--bad) 20%,var(--card))}
  .ha .trap button.on{background:color-mix(in srgb,var(--good) 22%,var(--card))}.ha .trap.bot button{background:var(--soft)}
  .ha .dots button::after{background:var(--line)}.ha .dots button.sel::after{background:var(--accent)}
  .ha .list{background:var(--line)}.ha .row{background:var(--card)}.ha .row ha-icon.big{--mdc-icon-size:26px}
  .ha .seg,.ha .opt button{border-color:var(--line)}.ha .seg button{background:var(--soft)}.ha .seg button.sel{background:var(--accent)}
  .ha .opt button[aria-pressed=true]{border-color:var(--accent);background:var(--tint)}
  .ha label.f input,.ha label.f select,.ha .inp{background:var(--card);border-color:var(--line)}.ha label.c1 input{accent-color:var(--accent)}
  .ha .sw button{border-color:var(--line);background:var(--fg)}.ha .sw button.sel{border-color:var(--card)}
  .ha .banner{border-radius:var(--rad);background:color-mix(in srgb,var(--warning-color,#ffa600) 22%,var(--card))}.ha .banner.bad{background:color-mix(in srgb,var(--bad) 22%,var(--card))}
  .ha .banner.ok{background:color-mix(in srgb,var(--good) 22%,var(--card))}.ha .banner.info{background:var(--tint)}
  .ha .pad.hit{background:var(--tint);color:var(--fg)}
  .ha .toast{background:var(--card);border-color:var(--line);box-shadow:0 2px 8px #0005}.ha .toast.bad{border-color:var(--bad)}
  .ha .sheet{border-radius:var(--rad);background:#0008}.ha .sheet>div{background:var(--card);border-radius:var(--rad)}.ha .pulse{color:var(--bad)}`;

  class MqttIrRemoteCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._stack = [{ v: "actions" }];
      this._page = {};
      const r = this.shadowRoot;
      r.innerHTML = `<style>${CSS}</style><div class="box" part="box"></div><input type="file" accept="application/json,.json">`;
      this._box = r.querySelector(".box");
      r.addEventListener("click", (e) => this._click(e));
      r.addEventListener("input", (e) => this._input(e));
      r.addEventListener("change", (e) => this._change(e));
      r.addEventListener("pointerdown", (e) => { this._ptr = true; this._down(e); });
      r.addEventListener("pointermove", (e) => {
        const p = this._press;
        if (!p?.el || p.held || e.pointerId !== p.id || Math.hypot(e.clientX - p.x, e.clientY - p.y) <= MOVED) return;
        p.moved = true;
        clearTimeout(p.timer);
      });
      r.addEventListener("contextmenu", (e) => e.target.closest?.(".k,.pad") && e.preventDefault());
      // El redibujo espera a que termine el clic; si no, el botón presionado desaparece antes de recibirlo
      const free = () => setTimeout(() => { this._ptr = false; if (this._dirty && !this._press) this._render(); }, 60);
      this._upBound = (e) => { this._up(e); free(); };
      this._stopBound = () => { this._stopHold(); free(); };
      // La suscripción vieja murió con la conexión: cancelarla ahora podría cancelar otra que reutilizó su número
      this._ready = () => { this._unsub = null; this._resub(); };
      this._lost = () => { this._stopHold(); if (this._s) { this._s = { ...this._s, bridge: { ...this._s.bridge, online: false } }; this._banner(); } };
    }

    static getStubConfig() { return {}; }
    setConfig(config) {
      this._config = config || {};
      if (config.look && !["classic", "ha"].includes(config.look)) throw new Error("look: classic | ha");
      if (config.start && !["actions", "devices"].includes(config.start)) throw new Error("start: actions | devices");
      this._stack = [{ v: config.start || "actions" }];
      this._resub();
    }
    getCardSize() { return 13; }
    getGridOptions() { return { columns: 12, min_columns: 6 }; }

    set hass(hass) {
      const first = !this._hass;
      const conn = this._hass?.connection !== hass.connection;
      this._hass = hass;
      if (conn && this.isConnected) this._listen();
      this._lang = (hass.locale?.language || hass.language || "en").startsWith("es") ? "es" : "en";
      if (first || conn) {
        // La copia local evita que se vea un instante el otro aspecto mientras responde el servidor
        this._prefKey = `${DOMAIN}:${hass.user?.id || ""}`;
        try { this._pref = this._pref || JSON.parse(localStorage.getItem(this._prefKey)) || {}; } catch { this._pref = {}; }
        this._resub();
        // Se guarda en el perfil del usuario de Home Assistant: vale en todas sus pantallas y no toca a los demás
        hass.connection.sendMessagePromise({ type: "frontend/get_user_data", key: DOMAIN })
          .then((r) => { this._keepPref(r.value || {}); if (this._s && !this._cur.form && !this._press && !this._ptr) this._render(); }).catch(() => {});
      }
    }
    connectedCallback() {
      window.addEventListener("pointerup", this._upBound);
      window.addEventListener("pointercancel", this._stopBound);
      window.addEventListener("blur", this._stopBound);
      document.addEventListener("visibilitychange", this._stopBound);
      if (this._hass) this._listen();
      this._resub();
    }
    disconnectedCallback() {
      window.removeEventListener("pointerup", this._upBound);
      window.removeEventListener("pointercancel", this._stopBound);
      window.removeEventListener("blur", this._stopBound);
      document.removeEventListener("visibilitychange", this._stopBound);
      this._stopHold();
      this._listen(true);
      this._subId = null;
      this._unsub?.then((u) => u && u()).catch(() => {});
      this._unsub = null;
      clearTimeout(this._retry);
    }

    // ---------- conexión ----------
    _listen(off) {
      this._conn?.removeEventListener("ready", this._ready);
      this._conn?.removeEventListener("disconnected", this._lost);
      this._conn = off ? null : this._hass.connection;
      this._conn?.addEventListener("ready", this._ready);
      this._conn?.addEventListener("disconnected", this._lost);
    }
    /** Suscribe y reintenta. La reconexión automática de la librería no sirve: si la integración aún no cargó, falla en silencio. */
    _resub() {
      if (!this._hass || !this._config || !this.isConnected) return;
      clearTimeout(this._retry);
      this._unsub?.then((u) => u && u()).catch(() => {});
      const id = (this._subId = {});
      const again = (ms) => { clearTimeout(this._retry); this._retry = setTimeout(() => this._resub(), ms); };
      this._unsub = this._hass.connection
        .subscribeMessage((s) => {
          if (this._subId !== id) return;
          if (s.gone) { this._lost(); again(1000); } else this._snapshot(s);
        }, { type: `${DOMAIN}/subscribe`, entry_id: this._config.entry_id || null }, { resubscribe: false })
        .then((u) => ((this._fatal = null), u))
        .catch(() => {
          if (this._subId !== id) return null;
          this._fatal = "no_entry";
          again(4000); // al arrancar HA la integración puede cargar después
          if (!this._s) this._render();
          return null;
        });
      if (!this._s) this._render();
    }
    _snapshot(s) {
      const learning = this._s?.learning;
      this._s = s;
      this._fatal = null;
      // Con un formulario abierto o una tecla presionada, redibujar borraría lo que se está haciendo
      if (this._press || this._ptr) this._dirty = !this._cur.form || !!learning !== !!s.learning || this._dirty;
      else if (!this._cur.form || !!learning !== !!s.learning) this._render();
      else this._banner();
    }
    _ws(type, data = {}) {
      // Sin conexión, la librería guarda los mensajes y los suelta todos juntos al volver
      if (this._hass.connection.connected === false) return Promise.reject({ code: "disconnected" });
      return this._hass.connection.sendMessagePromise({ type: `${DOMAIN}/${type}`, entry_id: this._config.entry_id || null, ...data });
    }
    async _try(type, data, ok) {
      try {
        const r = await this._ws(type, data);
        if (ok) this._toast(ok);
        return r === undefined || r === null ? true : r;
      } catch (e) {
        this._toast(this._err(e), true);
        return false;
      }
    }
    _err(e) {
      const base = T[this._lang][`e_${e?.code}`];
      if (base) return base;
      return e?.message || e?.error?.message || String(e?.code || e);
    }
    async _loadCatalog() {
      if (this._catOk) return this._cat;
      this._cat = await this._ws("catalog").then((c) => ((this._catOk = true), c)).catch(() => ({ names: {}, codes: {}, keys: [], brands: {} }));
      return this._cat;
    }

    // ---------- utilidades ----------
    t(k, ...a) { return a.reduce((s, v, i) => s.replace(`{${i}}`, v), T[this._lang][k] ?? k); }
    get _cur() { return this._stack[this._stack.length - 1]; }
    get _admin() { return !!this._hass?.user?.is_admin; }
    _dev(id) { return this._s?.devices.find((d) => d.id === id); }
    _act(id) { return this._s?.actions.find((a) => a.id === id); }
    _can(c) { return this._s?.bridge.capabilities.includes(c); }
    _go(view) { this._stack.push(view); this._armed = null; this._render(); if (this._box.getBoundingClientRect().top < 56) this._box.scrollIntoView({ block: "start" }); }
    /** Cierra la vista solo si sigue siendo la de encima: mientras se guardaba, la persona pudo salir. */
    _popFrom(c) { if (this._cur === c) this._pop(); }
    _pop(n = 1) { this._stack.splice(Math.max(1, this._stack.length - n)); this._armed = null; this._render(); }
    _toast(text, bad) {
      clearTimeout(this._toastT);
      this._msg = { text, bad };
      this._drawToast();
      this._toastT = setTimeout(() => { this._msg = null; this._drawToast(); }, bad ? 6000 : 2500);
    }
    _drawToast() {
      this._box.querySelector(".toast")?.remove();
      if (this._msg) this._box.insertAdjacentHTML("beforeend", `<div class="toast ${this._msg.bad ? "bad" : ""}" role="status">${esc(this._msg.text)}</div>`);
    }
    /** Nombre e ícono de una tecla; las escritas por número usan el catálogo. */
    _keyInfo(key, dev) {
      const k = this._canon(key);
      const std = KEYS[k];
      if (std) return { icon: std[0], name: std[this._lang === "es" ? 1 : 2] };
      const named = dev?.key_names?.[key] || this._cat?.keys?.find((c) => c.key === k.toUpperCase())?.name;
      return { icon: dev?.learned?.[key] ? "mdi:remote" : "mdi:circle-medium", name: named || key };
    }
    _canon(key) {
      if (KEYS[key]) return key;
      const found = Object.entries(this._cat?.names || {}).find(([, hex]) => hex === String(key).toUpperCase());
      return found ? found[0] : String(key);
    }
    _hasKey(dev, key) {
      if (dev.learned[key]) return true;
      if (!dev.code || key.startsWith("x-")) return false;
      const codes = this._cat?.codes?.[dev.code];
      return !codes || codes.includes((this._cat.names[key] || key).toUpperCase());
    }
    _btnInfo(b, ctx) {
      if (b.panel) { const p = PANELS[b.panel]; return { icon: b.icon || p[0], name: b.name || p[this._lang === "es" ? 1 : 2] }; }
      const i = this._keyInfo(b.key, this._dev(b.device_id) || ctx);
      return { icon: b.icon || i.icon, name: b.name || i.name };
    }

    // ---------- dibujo ----------
    _keepPref(p) {
      this._pref = p;
      this._skin();
      try { localStorage.setItem(this._prefKey, JSON.stringify(p)); } catch { /* sin almacenamiento local: solo se pierde el arranque sin parpadeo */ }
    }
    _skin() {
      const look = this._pref?.look || this._config?.look || "classic";
      this._box.classList.toggle("ha", look === "ha");
      return look;
    }
    _render() {
      this._dirty = false;
      this._skin();
      const ctx = this._cur;
      if (!this._s) {
        this._box.innerHTML = `<main><p class="c">${esc(this.t(this._fatal || "connecting"))}</p></main>`;
        return;
      }
      const d = this[`_v_${ctx.v}`]?.(ctx);
      if (!d) { this._pop(); return; } // el equipo o la acción se borró desde otra pantalla
      const tab = { actions: 0, devices: 1, config: 2 }[this._stack[0].v];
      this._box.innerHTML = `<div class="stat"></div>
        <header>${this._stack.length > 1 ? `<button data-a="back">${icon("mdi:chevron-left")}${esc(this.t(ctx.form ? "cancel" : "back"))}</button>` : "<span></span>"}
          <h2>${esc(d.title)}</h2>${d.right || "<span></span>"}</header>
        <div class="ban"></div><main>${d.body}</main>
        <nav>${[["actions", "mdi:play-circle-outline"], ["devices", "mdi:television"], ["config", "mdi:cog"]].map(([v, i], n) =>
          `<button data-a="tab" data-v="${v}" class="${tab === n ? "sel" : ""}" ${tab === n ? 'aria-current="page"' : ""}>${icon(i)}${esc(this.t(v))}</button>`).join("")}</nav>
        ${this._sheet()}`;
      this._banner();
      this._drawToast();
    }
    /** Batería como texto o como dibujo con porcentaje. */
    _battery(v, as) {
      const cells = Number(this._config.battery_cells) || 3, x = v / cells, low = x <= LOW_CELL + 1e-9;
      const curve = CELLS[this._pref?.cells] || CELLS.alkaline;
      const k = curve.findIndex(([y]) => y >= x);
      const pct = k === 0 ? 0 : k < 0 ? 100 : curve[k - 1][1] + ((x - curve[k - 1][0]) / (curve[k][0] - curve[k - 1][0])) * (curve[k][1] - curve[k - 1][1]);
      const n = Math.round(pct);
      const volts = `${v.toLocaleString(this._lang, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} V`;
      return { low, html: as === "percent" ? `${n} %<i><b style="width:${Math.max(n, 6)}%"></b></i>` : volts };
    }
    _status() {
      const el = this._box.querySelector(".stat");
      if (!el) return;
      const b = this._s.bridge, v = b.status.bateria_v;
      let bat = "";
      if (typeof v === "number") {
        const { low, html } = this._battery(v, this._pref?.battery);
        bat = `<button class="bat ${low ? "low" : ""} ${b.online ? "" : "old"}" data-a="battery" aria-label="${esc(this.t("battery"))}">${low ? `${esc(this.t("bat_low"))} · ` : ""}${html}</button>`;
      }
      el.innerHTML = `<span class="who"><span class="dot ${b.online && b.status.sesion !== "perdida" ? "" : "off"}"></span>${esc(b.status.aparato || this._s.title)}</span>${bat}`;
    }
    _banner() {
      this._status();
      const el = this._box.querySelector(".ban");
      if (!el) return;
      const { bridge, running: r } = this._s;
      let h = "";
      if (!bridge.online) h = `<div class="banner bad">${esc(this.t("offline"))}</div>`;
      else if (r && r.status === "running") {
        const a = this._act(r.action_id);
        h = `<div class="banner info" role="status"><span>${esc(this.t("running"))}: ${esc(a?.name)} ${a?.steps.length ? `(${r.step}/${a.steps.length})` : ""}</span><button data-a="stop">${esc(this.t("cancel"))}</button></div>`;
      } else if (r && (r.status === "failed" || r.skipped.length) && r !== this._seen) {
        const text = r.status === "failed" ? `${this.t("failed")}: ${this._err({ code: r.error.code, message: r.error.detail })}`
          : r.skipped.map((i) => `${this._dev(i)?.name}: ${this.t("skipped")}`).join(". ");
        h = `<div class="banner ${r.status === "failed" ? "bad" : ""}" role="alert"><span>${esc(text)}</span><button data-a="seen">OK</button></div>`;
      }
      el.innerHTML = h;
    }
    _sheet() {
      const l = this._s.learning;
      if (!l) return "";
      return `<div class="sheet" role="dialog" aria-modal="true"><div>${icon("mdi:remote", "pulse")}<p class="c"><b>${esc(this.t("listening"))}</b></p><p class="c">${esc(this.t("listen_help"))}</p>
        ${this._admin && this._can("cancelar") ? `<button class="btn d" data-a="nolearn">${esc(this.t("cancel"))}</button>` : ""}</div></div>`;
    }
    _stateText(id) {
      const s = this._s.state[id];
      if (!s) return "";
      const p = [`${this.t(s.power === null || s.power === undefined ? "unknown" : s.power ? "is_on" : "is_off")}${s.power === null || s.power === undefined ? "" : ` (${this.t(s.power_real ? "real" : "assumed")})`}`];
      if (s.power !== false && s.input) p.push(s.input);
      if (s.power !== false && s.mute) p.push(this.t("muted"));
      return p.join(" · ");
    }
    _editBtn(a = "edit", label = "edit") { return this._admin ? `<button class="r" data-a="${a}">${esc(this.t(label))}</button>` : ""; }
    _saveBtn(a) { return `<button class="r p" data-a="${a}">${esc(this.t("save"))}</button>`; }
    _row(o) {
      return `<button class="row" data-a="${o.a}" ${Object.entries(o.d || {}).map(([k, v]) => `data-${k}="${esc(v)}"`).join(" ")}>${o.icon ? `<ha-icon class="big" icon="${esc(o.icon)}" style="color:${esc(o.color || "inherit")}"></ha-icon>` : ""}<span class="g"><b>${esc(o.name)}</b>${o.sub ? `<small>${esc(o.sub)}</small>` : ""}</span>${icon(o.end || "mdi:chevron-right")}</button>`;
    }
    _onoff() { return `<div class="trap"><button data-a="powermenu">${esc(this.t("power"))}</button></div>`; }

    _v_actions() {
      const l = this._s.actions;
      return {
        title: this.t("actions"), right: l.length ? this._editBtn("order", "order") : "",
        body: (l.length ? `<div>${this._onoff()}<div class="list">${l.map((a) => this._row({ a: "run", d: { id: a.id }, icon: a.icon, color: a.color, name: a.name, sub: a.devices.filter((x) => x.power).map((x) => this._dev(x.device_id)?.name).join(", ") })).join("")}</div></div>` : `<p class="c dim">${esc(this.t("no_actions"))}</p>`)
          + (this._admin && this._s.devices.length ? `<button class="btn" data-a="newaction">${icon("mdi:plus")}${esc(this.t("add_action"))}</button>` : ""),
      };
    }
    _v_devices() {
      const l = this._s.devices;
      return {
        title: this.t("devices"), right: l.length > 1 ? this._editBtn("order", "order") : "",
        body: (l.length ? `<div>${this._onoff()}<div class="list">${l.map((d) => this._row({ a: "dev", d: { id: d.id }, icon: d.icon, color: d.color, name: d.name, sub: this._stateText(d.id) })).join("")}</div></div>` : `<p class="c dim">${esc(this.t("no_devices"))}</p>`)
          + (this._admin ? `<button class="btn" data-a="wizard">${icon("mdi:plus")}${esc(this.t("add_device"))}</button>` : ""),
      };
    }
    _v_order(c) {
      const l = this._s[c.kind];
      return {
        title: this.t("order"),
        body: `<div class="list">${l.map((d, i) => `<div class="row"><ha-icon class="big" icon="${esc(d.icon)}"></ha-icon><span class="g"><b>${esc(d.name)}</b></span>
          <button class="ib" data-a="ord" data-i="${i}" data-n="-1" aria-label="${esc(this.t("up"))}" ${i ? "" : "disabled"}>${icon("mdi:arrow-up")}</button>
          <button class="ib" data-a="ord" data-i="${i}" data-n="1" aria-label="${esc(this.t("down"))}" ${i < l.length - 1 ? "" : "disabled"}>${icon("mdi:arrow-down")}</button></div>`).join("")}</div>`,
      };
    }
    _v_powermenu(c) {
      const seg = (id) => `<span class="seg"><button data-a="pow" data-id="${esc(id)}" data-on="1">${esc(this.t("on"))}</button><button data-a="pow" data-id="${esc(id)}" data-on="0">${esc(this.t("off"))}</button></span>`;
      const rows = this._s.devices.map((d) => `<div class="row"><span class="g"><b>${esc(d.name)}</b><small>${esc(this._stateText(d.id))}</small></span>${seg(d.id)}</div>`);
      return { title: this.t("power"), body: `<div class="list">${this._s.devices.length > 1 ? `<div class="row"><span class="g"><b>${esc(this.t("all"))}</b></span>${seg("*")}</div>` : ""}${rows.join("")}</div>` };
    }
    _v_help(c) {
      const ids = c.ids.filter((i) => this._dev(i));
      return {
        title: this.t("help"),
        body: `<p><b>${esc(this.t("help_title"))}</b></p><p class="dim">${esc(this.t("help_text"))}</p>${ids.map((id) => {
          const s = this._s.state[id];
          const mark = (f, v, label, sel) => `<button data-a="assume" data-id="${esc(id)}" data-f="${f}" data-val="${v}" class="${sel ? "sel" : ""}">${esc(label)}</button>`;
          return `<h3>${esc(this._dev(id).name)}</h3><div class="list">
            <div class="row"><span class="g">${esc(this.t("resend"))}</span><span class="seg"><button data-a="pow" data-id="${esc(id)}" data-on="1">${esc(this.t("on"))}</button><button data-a="pow" data-id="${esc(id)}" data-on="0">${esc(this.t("off"))}</button></span></div>
            ${s.power_real ? "" : `<div class="row"><span class="g">${esc(this.t("mark"))}</span><span class="seg">${mark("power", 1, this.t("is_on"), s.power === true)}${mark("power", 0, this.t("is_off"), s.power === false)}</span></div>`}
            <div class="row"><span class="g">${esc(this.t("muted"))}</span><span class="seg">${mark("mute", 1, this.t("yes").split(",")[0], s.mute === true)}${mark("mute", 0, "No", s.mute === false)}</span></div></div>`;
        }).join("")}`,
      };
    }

    /** Cuadrícula con páginas; en modo edición muestra los huecos. */
    _grid(owner, key, edit) {
      const pages = owner.pages.length ? owner.pages : [emptyPage()];
      const n = Math.min(this._page[key] || 0, pages.length - 1);
      this._page[key] = n;
      const cells = pages[n].slots.map((b, i) => {
        if (!b) return edit ? `<button class="k empty ${edit.move === i ? "sel" : ""}" data-a="slot" data-i="${i}" aria-label="${esc(this.t("add"))}">${icon("mdi:plus")}</button>` : `<div class="k empty"></div>`;
        const f = this._btnInfo(b, owner.learned ? owner : null);
        const color = b.color || (owner.learned ? "" : this._dev(b.device_id)?.color) || "";
        const attrs = edit ? `data-a="slot" data-i="${i}"` : b.panel ? `data-a="panel" data-p="${b.panel}" data-id="${esc(b.device_id || owner.id)}"` : `data-k="${esc(b.key)}" data-id="${esc(b.device_id || owner.id)}" data-c="${b.continuous ? 1 : ""}"`;
        return `<button class="k ${edit?.move === i ? "sel" : ""}" ${attrs}>${edit ? `<i class="x">${icon("mdi:pencil")}</i>` : ""}${icon(f.icon).replace("<ha-icon", `<ha-icon style="color:${esc(color)}"`)}<span>${esc(f.name)}</span></button>`;
      });
      const dots = pages.length > 1 || edit ? `<div class="dots">${pages.map((_, i) => `<button data-a="page" data-key="${esc(key)}" data-i="${i}" class="${i === n ? "sel" : ""}" aria-label="${i + 1}"></button>`).join("")}</div>` : "";
      return { grid: `<div class="grid" data-swipe="${esc(key)}">${cells.join("")}</div>`, dots, n };
    }
    _v_device(c) {
      const d = this._dev(c.id);
      if (!d) return null;
      const g = this._grid(d, d.id);
      const direct = this._hasKey(d, "encender") && this._hasKey(d, "apagar");
      const top = direct ? `<button class="on" data-k="encender" data-id="${esc(d.id)}">${esc(this.t("on"))}</button><button data-k="apagar" data-id="${esc(d.id)}">${esc(this.t("off"))}</button>`
        : `<button data-k="power" data-id="${esc(d.id)}">${esc(this.t("power"))}</button>`;
      return {
        title: d.name, right: this._editBtn("editlayout"),
        body: `<p class="c dim">${esc(this._stateText(d.id))}</p><div><div class="trap">${top}</div><div class="frame">${g.grid}</div><div class="trap bot"><button data-a="help" data-ids="${esc(d.id)}">${esc(this.t("help"))}</button></div></div>${g.dots}`,
      };
    }
    _v_action(c) {
      const a = this._act(c.id);
      if (!a) return null;
      const g = this._grid(a, a.id);
      const ids = a.devices.map((x) => x.device_id);
      return {
        title: a.name, right: this._editBtn("editaction"),
        body: `<div><div class="trap"><button class="on" data-a="rerun" data-id="${esc(a.id)}">${esc(this.t("on"))}</button><button data-a="alloff" data-ids="${esc(ids.join(","))}">${esc(this.t("off"))}</button></div><div class="frame">${g.grid}</div>
          <div class="trap bot"><button data-a="help" data-ids="${esc(ids.join(","))}">${esc(this.t("help"))}</button></div></div>${g.dots}`,
      };
    }
    _v_numpad(c) {
      const d = this._dev(c.id);
      if (!d) return null;
      const k = (key, cont) => `<button class="k num" data-k="${esc(key)}" data-id="${esc(d.id)}">${cont}</button>`;
      const last = d.delimiter ? k(d.delimiter, "•") : k("ok", "OK");
      return { title: d.name, body: `<div class="frame"><div class="grid">${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => k(String(n), n)).join("")}<div class="k empty"></div>${k("0", "0")}${last}</div></div>` };
    }
    _v_arrows(c) {
      const d = this._dev(c.id);
      if (!d) return null;
      const cells = ["menu", "arriba", "info", "izquierda", "ok", "derecha", "atras", "abajo", "salir"].map((key) => {
        const f = this._keyInfo(key, d);
        return this._hasKey(d, key) ? `<button class="k" data-k="${key}" data-id="${esc(d.id)}" data-c="${["arriba", "abajo", "izquierda", "derecha"].includes(key) ? 1 : ""}">${icon(f.icon)}<span>${esc(f.name)}</span></button>` : `<div class="k empty"></div>`;
      });
      return { title: d.name, body: `<div class="frame"><div class="grid">${cells.join("")}</div></div>` };
    }
    _gestures(c) { return (c.owner === "action" ? this._act(c.oid) : this._dev(c.id))?.gestures || {}; }
    _v_gestures(c) {
      const d = this._dev(c.id);
      if (!d) return null;
      const g = this._gestures(c);
      const lab = (n) => (g[n] ? esc(this._keyInfo(g[n].key, this._dev(g[n].device_id) || d).name) : "");
      return {
        title: d.name,
        body: `<div class="pad" tabindex="0" role="application" aria-label="${esc(this.t("gesture_hint"))}"><span>${lab("up")}</span><span class="c">${lab("tap") || esc(this.t("gesture_hint"))}${g.double_tap ? `<br>2× ${lab("double_tap")}` : ""}</span><span>${lab("down")}</span><span class="l">${lab("left")}</span><span class="rr">${lab("right")}</span></div>`,
      };
    }
    _v_favorites(c) {
      const d = this._dev(c.id);
      if (!d) return null;
      return {
        title: this.t("favorites"), right: this._editBtn("editdevice"),
        body: d.favorites.length ? `<div class="frame"><div class="grid">${d.favorites.map((f) => `<button class="k" data-a="fav" data-id="${esc(d.id)}" data-f="${esc(f.id)}">${f.icon ? icon(f.icon).replace("<ha-icon", `<ha-icon style="color:${esc(f.color)}"`) : `<b style="font-size:24px;color:${esc(f.color || "inherit")}">${esc(f.digits)}</b>`}<span>${esc(f.name)}</span></button>`).join("")}</div></div>` : `<p class="c dim">${esc(this.t("empty_favs"))}</p>`,
      };
    }

    // ---------- editor de botones ----------
    _owner(c) { return c.draft; }
    _v_layout(c) {
      const o = c.draft;
      const g = this._grid(o, `e-${o.id}`, { move: c.move });
      return {
        title: o.name, right: this._saveBtn("savelayout"),
        body: `<p class="c dim">${c.move !== undefined ? esc(this.t("move_hint")) : ""}&nbsp;</p><div class="frame">${g.grid}</div>${g.dots}
          <div class="two"><button class="btn" data-a="addpage">${icon("mdi:plus")}${esc(this.t("add_page"))}</button><button class="btn d" data-a="delpage" ${o.pages.length > 1 ? "" : "disabled"}>${esc(this.t("del_page"))}</button></div>
          ${c.kind === "device" ? `<button class="btn" data-a="editdevice">${icon("mdi:pencil")}${esc(this.t("edit_device"))}</button>` : ""}`,
      };
    }
    _look(b, isKey) {
      return `<label class="f">${esc(this.t("name"))}<input data-f="name" maxlength="40" value="${esc(b.name)}" placeholder="${esc(isKey ? this._btnInfo({ ...b, name: "" }, this._ownerDev()).name : "")}"></label>
        <h3>${esc(this.t("color"))}</h3><div class="sw">${COLORS.map((x) => `<button data-a="set" data-f="color" data-val="${x}" class="${(b.color || "") === x ? "sel" : ""}" style="${x ? `background:${x}` : ""}" aria-label="${x || esc(this.t("none"))}"></button>`).join("")}</div>
        <h3>${esc(this.t("icon"))}</h3><div class="ics">${ICONS.map((x) => `<button data-a="set" data-f="icon" data-val="${x}" class="${b.icon === x ? "sel" : ""}" aria-label="${x.slice(4)}">${icon(x)}</button>`).join("")}</div>
        <input class="inp" data-f="icon" value="${esc(b.icon)}" placeholder="mdi:…" aria-label="${esc(this.t("icon"))}">`;
    }
    _ownerDev() { const c = this._stack.findLast?.((x) => x.kind === "device"); return c?.draft; }
    _v_button(c) {
      const b = c.draft;
      const dev = this._dev(b.device_id || c.device);
      const cap = b.key && dev?.learned[b.key];
      return {
        title: this._btnInfo(b, dev).name, right: this._saveBtn("savebutton"),
        body: `${b.key ? `<p class="dim">${esc(dev?.name)} · ${esc(cap ? this.t("learned") : this.t("from_code", dev?.code || "—"))}</p>` : ""}
          ${b.key ? `<div class="two"><button class="btn g" data-a="testkey">${icon("mdi:remote")}${esc(this.t("test"))}</button><button class="btn" data-a="learnkey" ${this._can("aprender") ? "" : "disabled"}>${icon("mdi:access-point")}${esc(this.t(cap ? "relearn" : "learn"))}</button></div>
          ${cap && dev.code && !b.key.startsWith("x-") ? `<button class="btn" data-a="unlearn">${esc(this.t("unlearn"))}</button>` : ""}` : ""}
          ${this._look(b, true)}
          ${b.key ? `<label class="c1">${esc(this.t("continuous"))}<input type="checkbox" data-f="continuous" ${b.continuous ? "checked" : ""}></label>` : ""}
          <div class="two"><button class="btn" data-a="movebutton">${icon("mdi:cursor-move")}${esc(this.t("move"))}</button><button class="btn d" data-a="delbutton">${icon("mdi:delete")}${esc(this.t("del"))}</button></div>`,
      };
    }
    /** Elegir tecla: sirve al editor de botones, a los pasos y a los gestos. */
    _v_pick(c) {
      if (c.devices && !c.device) return { title: this.t("devices"), body: `<div class="list">${this._s.devices.map((d) => this._row({ a: "pickdev", d: { id: d.id }, icon: d.icon, color: d.color, name: d.name })).join("")}</div>` };
      const d = this._dev(c.device);
      if (!d) return null;
      const std = Object.keys(KEYS).filter((k) => !/^\d$/.test(k)).concat([..."1234567890"]).filter((k) => this._hasKey(d, k));
      const learned = Object.keys(d.learned).filter((k) => !KEYS[k]);
      const hexes = new Set(Object.values(this._cat.names));
      const other = (this._cat.codes[d.code] || []).filter((h) => !hexes.has(h) && !d.learned[h]);
      const cell = (k) => { const f = this._keyInfo(k, d); return `<button class="k" data-a="picked" data-key="${esc(k)}">${icon(f.icon)}<span>${esc(f.name)}</span></button>`; };
      const block = (title, keys) => (keys.length ? `<h3>${esc(title)}</h3><div class="frame"><div class="grid">${keys.map(cell).join("")}${'<div class="k empty"></div>'.repeat((3 - (keys.length % 3)) % 3)}</div></div>` : "");
      return {
        title: this.t("pick_key"),
        body: `${c.panels ? `<h3>${esc(this.t("panels"))}</h3><div class="list">${Object.entries(PANELS).map(([p, x]) => this._row({ a: "pickedpanel", d: { p }, icon: x[0], name: x[this._lang === "es" ? 1 : 2] })).join("")}</div>` : ""}
          ${c.learn && this._can("aprender") ? `<h3>${esc(this.t("new_key"))}</h3><input class="inp" data-f="newname" maxlength="40" placeholder="${esc(this.t("new_key_name"))}" value="${esc(c.draft.newname)}"><button class="btn" data-a="learnnew">${icon("mdi:access-point")}${esc(this.t("learn").split(" ")[0])}</button>` : ""}
          ${block(this.t("mine"), learned)}${block(d.name, std)}
          ${other.length ? `<details><summary>${esc(this.t("other_keys"))} (${other.length})</summary><div class="list">${other.map((h) => { const n = this._cat.keys.find((x) => x.key === h); return this._row({ a: "picked", d: { key: h }, name: n?.name || h, sub: n && !n.confirmed ? `${h} · ${this.t("guess")}` : h, end: "mdi:plus" }); }).join("")}</div></details>` : ""}`,
      };
    }

    // ---------- editor de equipo ----------
    _v_devedit(c) {
      const d = c.draft;
      const keyName = (k) => (k ? this._keyInfo(k.key || k, d).name : this.t("none"));
      const saved = this._dev(d.id);
      return {
        title: d.name || this.t("device"), right: this._saveBtn("savedevice"),
        body: `${this._look(d)}
          <label class="f">${esc(this.t("device_type"))}<select data-f="type">${Object.entries(TYPES).map(([k, x]) => `<option value="${k}" ${k === d.type ? "selected" : ""}>${esc(x[this._lang === "es" ? 1 : 2])}</option>`).join("")}</select></label>
          <label class="f">${esc(this.t("code"))}<input data-f="code" value="${esc(d.code)}" placeholder="T0000" maxlength="5"></label>
          <label class="f">${esc(this.t("state_entity"))}<input data-f="state_entity" value="${esc(d.state_entity)}" list="ents"><datalist id="ents">${Object.keys(this._hass.states).filter((e) => /^(media_player|switch|binary_sensor)\./.test(e)).map((e) => `<option value="${esc(e)}">`).join("")}</datalist><small>${esc(this.t("state_entity_help"))}</small></label>
          ${saved ? `<h3>${esc(this.t("gestures"))}</h3><div class="list">${["up", "down", "left", "right", "tap", "double_tap"].map((g) => this._row({ a: "gest", d: { g }, name: this.t(g), sub: keyName(d.gestures[g]) })).join("")}</div>
          <h3>${esc(this.t("favorites"))}</h3><div class="list">${d.favorites.map((f, i) => this._row({ a: "favedit", d: { i }, icon: f.icon || "mdi:numeric", color: f.color, name: f.name, sub: f.digits })).join("")}${this._row({ a: "favedit", d: { i: -1 }, name: this.t("add_fav"), end: "mdi:plus" })}${this._row({ a: "delim", name: this.t("delimiter"), sub: keyName(d.delimiter) })}</div>
          <button class="btn d" data-a="deldevice">${icon("mdi:delete")}${esc(this.t(this._armed === "deldevice" ? "sure" : "del"))}</button>` : ""}`,
      };
    }
    _v_favorite(c) {
      const f = c.draft;
      return {
        title: this.t("channel"), right: this._saveBtn("savefav"),
        body: `<label class="f">${esc(this.t("channel"))}<input data-f="digits" inputmode="decimal" value="${esc(f.digits)}" placeholder="7.1" maxlength="9"></label>${this._look(f)}
          <label class="c1">${esc(this.t("enter"))}<input type="checkbox" data-f="enter" ${f.enter ? "checked" : ""}></label>
          ${c.i >= 0 ? `<button class="btn d" data-a="delfav">${icon("mdi:delete")}${esc(this.t("del"))}</button>` : ""}`,
      };
    }

    // ---------- editor de acción ----------
    _v_actedit(c) {
      const a = c.draft;
      const sel = (id) => a.devices.find((x) => x.device_id === id);
      const mv = (kind, i, n) => `<button class="ib" data-a="mv" data-kind="${kind}" data-i="${i}" data-n="-1" aria-label="↑" ${i ? "" : "disabled"}>${icon("mdi:arrow-up")}</button><button class="ib" data-a="rmstep" data-i="${i}" aria-label="${esc(this.t("del"))}">${icon("mdi:close")}</button>`;
      const devs = [...a.devices.map((x) => this._dev(x.device_id)).filter(Boolean), ...this._s.devices.filter((d) => !sel(d.id))];
      return {
        title: a.name || this.t("add_action"), right: this._saveBtn("saveaction"),
        body: `${this._look(a)}
          <h3>${esc(this.t("ac_devices"))}</h3><div class="list steps">${devs.map((d) => { const x = sel(d.id); const b = (v, l) => `<button data-a="acdev" data-id="${esc(d.id)}" data-val="${v}" class="${(x ? String(x.power) : "") === v ? "sel" : ""}">${esc(l)}</button>`;
            return `<div class="row" style="flex-wrap:wrap"><span class="g"><b>${esc(d.name)}</b></span><span class="seg">${b("true", this.t("on"))}${b("false", this.t("off"))}${b("", this.t("ignore"))}</span></div>`; }).join("")}</div>
          <label class="f">${esc(this.t("wait"))} (${esc(this.t("seconds"))})<input type="number" min="0" max="60" step="0.5" data-f="wait" data-n="1" value="${esc(a.wait)}"></label>
          <h3>${esc(this.t("steps"))}</h3><div class="list steps">${a.steps.map((s, i) => `<div class="row"><span class="g"><b>${esc(this._stepText(s))}</b><small>${esc(this._dev(s.device_id)?.name || "")}</small></span>${mv("steps", i)}</div>`).join("")}
            ${[["key", "mdi:remote"], ["wait", "mdi:timer-sand"], ["favorite", "mdi:star"], ["service", "mdi:home-assistant"]].map(([t, i]) => this._row({ a: "addstep", d: { t }, icon: i, name: `${this.t("add")}: ${this.t({ key: "step_key", wait: "step_wait", favorite: "step_fav", service: "step_service" }[t])}`, end: "mdi:plus" })).join("")}</div>
          ${this._act(a.id) ? `<button class="btn" data-a="actscreen">${icon("mdi:view-grid")}${esc(this.t("edit_screen"))}</button><button class="btn d" data-a="delaction">${icon("mdi:delete")}${esc(this.t(this._armed === "delaction" ? "sure" : "del"))}</button>` : ""}`,
      };
    }
    _stepText(s) {
      if (s.type === "wait") return `${this.t("step_wait")}: ${s.seconds} s`;
      if (s.type === "service") return `${s.service} ${s.entity_id || ""}`;
      const d = this._dev(s.device_id);
      if (s.type === "favorite") return d?.favorites.find((f) => f.id === s.favorite_id)?.name || "?";
      return d ? this._keyInfo(s.key, d).name : s.key;
    }
    _v_step(c) {
      const s = c.draft;
      const list = (this._s.devices.flatMap((d) => d.favorites.map((f) => this._row({ a: "stepfav", d: { id: d.id, f: f.id }, icon: f.icon || "mdi:numeric", name: f.name, sub: `${d.name} · ${f.digits}` }))));
      const body = s.type === "wait" ? `<label class="f">${esc(this.t("seconds"))}<input type="number" min="0.5" max="60" step="0.5" data-f="seconds" data-n="1" value="${esc(s.seconds)}"></label>`
        : s.type === "service" ? `<label class="f">${esc(this.t("service"))}<input data-f="service" value="${esc(s.service)}" placeholder="light.turn_off" list="svcs"><datalist id="svcs">${Object.entries(this._hass.services || {}).flatMap(([d, x]) => Object.keys(x).map((n) => `<option value="${esc(d)}.${esc(n)}">`)).join("")}</datalist></label>
          <label class="f">${esc(this.t("entity"))}<input data-f="entity_id" value="${esc(s.entity_id)}" list="ents2"><datalist id="ents2">${Object.keys(this._hass.states).map((e) => `<option value="${esc(e)}">`).join("")}</datalist></label>`
        : list.length ? `<div class="list">${list.join("")}</div>` : `<p class="c dim">${esc(this.t("empty_favs"))}</p>`;
      return { title: this.t({ wait: "step_wait", service: "step_service", favorite: "step_fav" }[s.type]), right: s.type === "favorite" ? "" : this._saveBtn("savestep"), body };
    }

    // ---------- asistente ----------
    _v_wizard(c) {
      const types = [...new Set(Object.keys(this._cat.codes).map((x) => x[0].toUpperCase()))].filter((x) => TYPES[x]);
      const typeRows = (l, a) => l.map((k) => this._row({ a, d: { t: k }, icon: TYPES[k][0], name: TYPES[k][this._lang === "es" ? 1 : 2] })).join("");
      const brands = Object.keys(this._cat.brands);
      if (c.step === "type") {
        const l = c.brand ? Object.keys(this._cat.brands[c.brand]).filter((x) => TYPES[x]) : types;
        return { title: c.brand || this.t("device_type"), body: `<p>${esc(this.t("pick_type"))}</p><div class="list">${typeRows(l.length ? l : types, "wtype")}</div>` };
      }
      if (c.step === "test") {
        const code = c.codes[c.i];
        if (!code) return { title: this.t("testing"), body: `<p class="c">${esc(this.t("no_more"))}</p><button class="btn" data-a="wempty">${esc(this.t("learn_only"))}</button><button class="btn" data-a="wprev">${esc(this.t("prev"))}</button>` };
        const opts = ["power", "encender", "vol+", "silencio", "canal+"].filter((k) => this._cat.codes[code].includes(this._cat.names[k]));
        if (!opts.includes(c.draft.key)) c.draft.key = opts[0] || "power";
        return {
          title: this.t("testing"),
          body: `<p class="c dim">${esc(this.t("code_n", c.i + 1, c.codes.length))}</p><p class="c" style="font-size:30px;font-weight:600">${esc(code)}</p><p class="c">${esc(this.t("test_prompt"))}</p>
            <label class="f">${esc(this.t("test_with"))}<select data-f="key">${opts.map((k) => `<option value="${k}" ${k === c.draft.key ? "selected" : ""}>${esc(this._keyInfo(k).name)}</option>`).join("")}</select></label>
            <button class="btn p" data-a="wtest">${icon("mdi:remote")}${esc(this.t("test"))}</button><div class="two"><button class="btn g" data-a="wyes">${esc(this.t("yes"))}</button><button class="btn d" data-a="wno">${esc(this.t("no"))}</button></div>
            <button class="btn" data-a="wprev" ${c.i ? "" : "disabled"}>${esc(this.t("prev"))}</button>`,
        };
      }
      const q = (c.draft.q || "").toLowerCase();
      return {
        title: this.t("add_device"),
        body: `${brands.length ? `<input class="inp" data-f="q" data-live="1" value="${esc(c.draft.q)}" placeholder="${esc(this.t("brand_search"))}" type="search">` : ""}
          <div class="list">${this._row({ a: "wbytype", icon: "mdi:magnify", name: this.t(brands.length ? "not_listed" : "by_type"), sub: brands.length ? this.t("by_type") : "" })}${this._row({ a: "wempty", icon: "mdi:remote", name: this.t("learn_only") })}</div>
          <div class="list brands">${this._brandRows(q)}</div>`,
      };
    }
    _brandRows(q) {
      const cable = new Set(this._cat.operators || []);
      const all = Object.keys(this._cat.brands).filter((b) => b.toLowerCase().includes(q) && (q || !cable.has(b)));
      all.sort((x, y) => cable.has(x) - cable.has(y) || !x.toLowerCase().startsWith(q) - !y.toLowerCase().startsWith(q) || x.localeCompare(y));
      return all.slice(0, 60).map((b) => this._row({ a: "wbrand", d: { b }, name: b })).join("");
    }
    /** Páginas de arranque de un equipo nuevo: solo con teclas que su código trae. */
    _template(type, code) {
      const has = (k) => code && (this._cat.codes[code] || []).includes(this._cat.names[k] || k);
      const key = (k, continuous = false) => (has(k) ? { key: k, name: "", icon: "", color: "", continuous } : null);
      const panel = (p) => ({ panel: p, name: "", icon: "", color: "", continuous: false });
      const pages = [
        { name: "", slots: [panel("arrows"), key("vol+", true), key("canal+", true), panel("favorites"), key("vol-", true), key("canal-", true), panel("numpad"), key("silencio"), panel("gestures")] },
        { name: "", slots: [key("hdmi1"), key("hdmi2"), key("hdmi3"), key("entrada"), key("menu"), key("info"), key("guia"), key("atras"), key("salir")] },
      ];
      const gestures = {};
      for (const [g, k] of [["up", "vol+"], ["down", "vol-"], ["left", "canal-"], ["right", "canal+"], ["tap", "silencio"]]) if (has(k)) gestures[g] = { key: k };
      return { pages: pages.filter((p, i) => !i || p.slots.some(Boolean)), gestures };
    }
    _newDevice(type, code, brand) {
      const x = TYPES[type] || TYPES.T;
      return { id: uid(), name: [x[this._lang === "es" ? 1 : 2], brand].filter(Boolean).join(" "), type, icon: x[0], color: "", code: code || null, learned: {}, key_names: {}, delimiter: null, state_entity: null, favorites: [], ...this._template(type, code) };
    }

    // ---------- configuración ----------
    _v_config() {
      const b = this._s.bridge;
      const row = (n, v) => (v === undefined || v === null || v === "" ? "" : `<div class="row"><span class="g">${esc(n)}</span><span>${esc(v)}</span></div>`);
      const rows = [];
      if (this._admin) {
        rows.push(this._row({ a: "captures", icon: "mdi:access-point", name: this.t("captures"), sub: String(new Set([...b.captures, ...this._s.backup]).size) }));
        if (this._can("leer_ajustes")) rows.push(this._row({ a: "settings", icon: "mdi:tune", name: this.t("settings") }));
        rows.push(this._row({ a: "export", icon: "mdi:download", name: this.t("export"), end: "mdi:chevron-right" }));
        rows.push(this._row({ a: "import", icon: "mdi:upload", name: this.t("import"), sub: this.t(this._armed === "import" ? "import_sure" : "import_ask") }));
      }
      return {
        title: this.t("config"),
        body: `<h3>${esc(this.t("bridge"))}</h3><div class="list">${row(this.t("device"), b.status.aparato || this._s.title)}${row(this.t("session"), this._sess(b))}${row(this.t("firmware"), b.status.firmware)}${this._cut()}</div>
          <div class="list"><div><div class="row"><span class="g">${esc(this.t("look"))}</span></div>${this._choice("look", this._skin(), [["classic", esc(this.t("look_classic"))], ["ha", this.t("look_ha")]])}</div></div>
          ${typeof b.status.bateria_v === "number" ? this._batteryPrefs(b.status.bateria_v) : ""}
          ${rows.length ? `<div class="list">${rows.join("")}</div>` : ""}`,
      };
    }
    _choice(key, now, opts) {
      return `<div class="opt" role="group">${opts.map(([val, html]) => `<button data-a="pref" data-key="${key}" data-val="${val}" aria-pressed="${now === val}">${html}</button>`).join("")}</div>`;
    }
    _batteryPrefs(v) {
      const p = this._pref || {}, pct = p.battery === "percent", seg = this._choice;
      const bat = (as) => `<span class="bat">${this._battery(v, as).html}</span>`;
      return `<h3>${esc(this.t("battery"))}</h3><div class="list"><div><div class="row"><span class="g">${esc(this.t("bat_show"))}</span></div>${seg("battery", pct ? "percent" : "volts", [["volts", bat("volts")], ["percent", bat("percent")]])}</div>
        ${pct ? `<div><div class="row"><span class="g">${esc(this.t("bat_kind"))}</span></div>${seg("cells", p.cells || "alkaline", [["alkaline", esc(this.t("alkaline"))], ["nimh", esc(this.t("nimh"))]])}<small>${esc(this.t("bat_note"))}</small></div>` : ""}</div>`;
    }
    async _a_pref(d) {
      const old = this._pref;
      this._keepPref({ ...old, [d.key]: d.val });
      this._render();
      try {
        await this._hass.connection.sendMessagePromise({ type: "frontend/set_user_data", key: DOMAIN, value: this._pref });
      } catch (e) { this._keepPref(old || {}); this._render(); this._toast(this._err(e), true); }
    }
    /** Abre el historial del voltaje. */
    _a_battery() {
      const own = Object.values(this._hass.entities || {}).filter((e) => e.platform === DOMAIN && e.translation_key === "battery");
      if (own.length === 1) this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: own[0].entity_id }, bubbles: true, composed: true }));
    }
    _cut() {
      const c = this._s.last_cut;
      if (!c) return "";
      const known = ["apagado", "bateria", "descanso", "sin_aviso", "puente", "otro"].includes(c.reason);
      const when = c.at ? new Date(c.at).toLocaleString(this._hass.locale?.language || this._lang, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : this.t("cut_when");
      return `<div class="row"><span class="g">${esc(this.t("cut"))}</span><span style="text-align:right">${esc(known ? this.t(`cut_${c.reason}`) : c.reason)}<small class="dim" style="display:block">${esc(when)}</small></span></div>`;
    }
    _sess(b) {
      const m = { es: { conectando: "Conectando", lista: "Lista", descanso: "En descanso", perdida: "Perdida" }, en: { conectando: "Connecting", lista: "Ready", descanso: "Resting", perdida: "Lost" } };
      return b.online ? m[this._lang][b.status.sesion] || b.status.sesion : this.t("offline");
    }
    _v_captures() {
      const on = this._s.bridge.captures, bk = this._s.backup;
      const used = Object.fromEntries(this._s.devices.flatMap((d) => Object.entries(d.learned).map(([k, n]) => [n, `${d.name}: ${this._keyInfo(k, d).name}`])));
      const all = [...new Set([...on, ...bk])].sort();
      return {
        title: this.t("captures"),
        body: `<div class="list">${all.map((n) => `<div class="row"><span class="g"><b>${esc(used[n] || n)}</b><small>${esc([used[n] ? n : "", !on.includes(n) ? this.t("only_ha") : "", !bk.includes(n) ? this.t("only_bridge") : ""].filter(Boolean).join(" · "))}</small></span>
          ${used[n] ? `<small class="dim">${esc(this.t("in_use"))}</small>` : `<button class="ib ${this._armed === n ? "armed" : ""}" data-a="delcap" data-n="${esc(n)}" aria-label="${esc(this.t("del"))}" data-armed="${this._armed === n}">${icon(this._armed === n ? "mdi:delete-alert" : "mdi:delete")}</button>`}</div>`).join("") || `<div class="row">${esc(this.t("none"))}</div>`}</div>
          <button class="btn" data-a="restore" ${this._can("guardar_captura") && bk.some((n) => !on.includes(n) && (used[n] || !n.startsWith("k-"))) ? "" : "disabled"}>${icon("mdi:restore")}${esc(this.t("restore"))}</button>`,
      };
    }
    _v_settings(c) {
      const s = this._s.bridge.settings;
      const d = c.draft;
      const ro = (n, v) => `<div class="row"><span class="g"><b>${esc(n)}</b><small>${esc(this.t("read_only"))}</small></span><span>${esc(v)}</span></div>`;
      return {
        title: this.t("settings"), right: s && this._can("escribir_ajustes") ? this._saveBtn("savesettings") : "",
        body: `${s ? `<label class="f">${esc(this.t("bt_name"))}<input data-f="nombre" maxlength="20" value="${esc(d.nombre ?? s.nombre)}"></label>
          <label class="f">${esc(this.t("auto_off"))}<input type="number" min="120" max="1080" step="10" data-f="autoapagado_min" data-n="1" value="${esc(d.autoapagado_min ?? s.autoapagado_min)}"><small>${esc(this.t("auto_off_help"))}</small></label>
          <div class="list">${s.perfil ? ro(this.t("profile"), this.t(s.perfil)) : ""}${s.horario ? ro(this.t("schedule"), s.horario.activo ? `${this.t("active")}: ${s.horario.desde}–${s.horario.hasta}` : this.t("inactive")) : ""}</div>` : ""}
          <button class="btn" data-a="readsettings">${icon("mdi:refresh")}${esc(this.t("read"))}</button>`,
      };
    }

    // ---------- presionar, mantener y gestos ----------
    _down(e) {
      if (e.button) return;
      const first = this._press;
      if (first) {
        // Dos toques solapados (7 y 1 al marcar un canal) son dos teclas; si el primero ya mantenía o deslizaba, el segundo solo lo suelta
        const tap = first.el && !first.held && !first.moved;
        this._stopHold();
        if (!tap) return;
        this._send(first.el.dataset.id, first.el.dataset.k);
      }
      const pad = e.target.closest?.(".pad");
      if (pad) { this._press = { pad, x: e.clientX, y: e.clientY, id: e.pointerId }; return; }
      const grid = e.target.closest?.("[data-swipe]");
      const el = e.target.closest?.("[data-k]");
      if (!el && !grid) return;
      const p = (this._press = { el, grid, x: e.clientX, y: e.clientY, id: e.pointerId });
      if (!el) return;
      el.classList.add("down");
      if (el.dataset.c && !first) p.timer = setTimeout(() => this._hold(p), HOLD_AFTER);
    }
    async _hold(p) {
      p.held = true;
      const data = { device_id: p.el.dataset.id, key: p.el.dataset.k };
      navigator.vibrate?.(15);
      const end = Date.now() + HOLD_MAX;
      const alive = () => !p.stop && this._press === p && this.isConnected && Date.now() < end;
      const fail = (e) => { if (!p.stop) { p.stop = true; if (e.code !== "cancelled") this._toast(this._err(e), true); } };
      p.native = this._can("mantener");
      while (p.native && alive()) {
        // Algunos puentes no sostienen una captura aprendida: esa se repite
        this._ws("hold", data).catch((e) => (e.code === "cannot_hold" ? (p.native = false) : fail(e)));
        await new Promise((r) => setTimeout(r, HOLD_RENEW));
        if (p.native && !p.stop && !alive()) this._ws("release").catch(() => {});
      }
      // Sin emisión continua: una orden tras otra, sin acumular, para que pare al soltar
      while (!p.native && alive()) await this._ws("press", data).catch(fail);
    }
    _stopHold() {
      const p = this._press;
      if (!p) return;
      clearTimeout(p.timer);
      p.el?.classList.remove("down");
      if (p.held && !p.released) { p.released = true; p.stop = true; if (p.native) this._ws("release").catch(() => {}); }
      this._press = null;
    }
    _up(e) {
      const p = this._press;
      if (!p || e.pointerId !== p.id) return;
      const dx = e.clientX - p.x, dy = e.clientY - p.y, far = Math.hypot(dx, dy) > 40;
      const dir = Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "right" : "left") : dy > 0 ? "down" : "up";
      const held = p.held;
      this._stopHold();
      if (held) return;
      if (p.pad) return this._gesture(far ? dir : "tap");
      if (p.grid && far && Math.abs(dx) > Math.abs(dy)) return this._turn(p.grid.dataset.swipe, dx < 0 ? 1 : -1);
      if (p.el && !far) this._send(p.el.dataset.id, p.el.dataset.k);
    }
    _turn(key, by) {
      const o = this._cur.draft || this._dev(key) || this._act(key);
      const n = (this._page[key] || 0) + by;
      if (o && n >= 0 && n < o.pages.length) { this._page[key] = n; this._swiped = Date.now(); this._render(); }
    }
    _gesture(name) {
      const c = this._cur, g = this._gestures(c);
      const fire = (n) => { const k = g[n]; if (!k) return; const pad = this._box.querySelector(".pad"); pad?.classList.add("hit"); setTimeout(() => pad?.classList.remove("hit"), 150); this._send(k.device_id || c.id, k.key); };
      if (name !== "tap") return fire(name);
      if (!g.double_tap) return fire("tap");
      if (this._tapT) { clearTimeout(this._tapT); this._tapT = null; return fire("double_tap"); }
      this._tapT = setTimeout(() => { this._tapT = null; fire("tap"); }, 280);
    }
    _send(device_id, key) { navigator.vibrate?.(10); return this._try("press", { device_id, key }); }

    // ---------- formularios ----------
    _input(e) {
      const f = e.target.dataset?.f, d = this._cur.draft;
      if (!f || !d || e.target.type === "checkbox") return;
      d[f] = e.target.dataset.n ? (e.target.value === "" ? null : Number(e.target.value)) : e.target.value;
      if (e.target.dataset.live) this._box.querySelector(".brands").innerHTML = this._brandRows(e.target.value.toLowerCase());
    }
    async _change(e) {
      const el = e.target, f = el.dataset?.f, d = this._cur.draft;
      if (el.type === "file") return this._import(el);
      if (f && d && el.type === "checkbox") d[f] = el.checked;
    }
    async _import(el) {
      const file = el.files[0];
      el.value = "";
      if (!file) return;
      let data;
      try { data = JSON.parse(await file.text()); } catch { return this._toast(this.t("e_no_file"), true); }
      await this._try("import", { data }, this.t("saved"));
    }
    async _confirm(what) {
      if (this._armed === what) { this._armed = null; return true; }
      this._armed = what; this._render(); return false;
    }

    async _click(e) {
      const el = e.target.closest?.("[data-a],[data-k]");
      if (!el || el.disabled) return;
      if (el.dataset.k !== undefined) { if (e.detail === 0) this._send(el.dataset.id, el.dataset.k); return; } // teclado o lector de pantalla
      if (Date.now() - (this._swiped || 0) < 350) return; // el clic que cierra un deslizamiento
      const { a, id, i, f } = el.dataset, c = this._cur;
      if (/edit|wizard|newaction|captures|actscreen/.test(a) && !this._busy) await this._loadCatalog();
      const run = this[`_a_${a}`];
      if (!run) return;
      const free = ["nolearn", "stop", "seen", "back", "tab"].includes(a);
      // Mientras algo se guarda, y un instante después, un segundo toque caería en la pantalla que aparece debajo
      if (!free && (this._busy || Date.now() < (this._quiet || 0))) return;
      const saves = /^(save|del|learn|unlearn|editdevice|restore|readsettings|ord$)/.test(a);
      if (saves) this._busy = true;
      try {
        await run.call(this, el.dataset, c, id, i === undefined ? undefined : Number(i), f);
      } finally {
        if (saves) { this._busy = false; if (a.startsWith("save")) this._quiet = Date.now() + 250; }
      }
    }
    _a_back() { this._pop(); }
    _a_tab(d) { this._stack = [{ v: d.v }]; this._armed = null; this._render(); }
    _a_seen() { this._seen = this._s.running; this._banner(); }
    _a_stop() { this._try("cancel_action"); }
    _a_nolearn() { this._try("cancel_learn"); }
    async _a_dev(d, c, id) { this._loadCatalog().then(() => this._cur.v === "device" && this._render()); this._go({ v: "device", id }); }
    _a_order(d, c) { this._go({ v: "order", kind: c.v }); }
    async _a_ord(d, c, id, i) { const l = this._s[c.kind].map((x) => x.id); const j = i + Number(d.n); [l[i], l[j]] = [l[j], l[i]]; await this._try("reorder", { kind: c.kind, ids: l }); }
    _a_powermenu() { this._go({ v: "powermenu" }); }
    async _pow(ids, on) {
      for (const id of ids) {
        const r = await this._try("power", { device_id: id, on });
        if (r === false && !this._s.bridge.online) return;
        if (r === false && !this._msg) this._toast(`${this._dev(id)?.name}: ${this.t("skipped")}`, true);
      }
    }
    async _a_pow(d, c, id) { await this._pow(id === "*" ? this._s.devices.map((x) => x.id) : [id], d.on === "1"); }
    async _a_alloff(d) { await this._pow(d.ids.split(",").filter(Boolean), false); }
    _a_help(d) { this._go({ v: "help", ids: d.ids.split(",").filter(Boolean) }); }
    _a_assume(d, c, id) { this._try("assume", { device_id: id, values: { [d.f]: d.val === "1" } }); }
    async _a_run(d, c, id) { const a = this._act(id); if (await this._try("run_action", { action_id: id })) if (a.pages.some((p) => p.slots.some(Boolean))) this._go({ v: "action", id }); }
    _a_rerun(d, c, id) { this._try("run_action", { action_id: id }); }
    _a_page(d, c, id, i) { this._page[d.key] = i; this._render(); }
    _a_panel(d, c, id) { this._go({ v: d.p, id, owner: c.v, oid: c.id }); }
    _a_fav(d, c, id, i, f) { this._try("favorite", { device_id: id, favorite_id: f }); }
    _a_set(d, c) { c.draft[d.f] = d.val; this._render(); }

    // botones
    _a_editlayout(d, c) { const x = clone(this._dev(c.id)); if (!x.pages.length) x.pages = [emptyPage()]; this._go({ v: "layout", form: true, kind: "device", draft: x }); }
    _a_actscreen(d, c) { const x = clone(this._act(c.draft.id)); if (!x.pages.length) x.pages = [emptyPage()]; this._go({ v: "layout", form: true, kind: "action", draft: x }); }
    _slots(c) { return c.draft.pages[this._page[`e-${c.draft.id}`] || 0].slots; }
    _a_slot(d, c, id, i) {
      const s = this._slots(c);
      if (c.move !== undefined) { [s[c.move], s[i]] = [s[i], s[c.move]]; delete c.move; return this._render(); }
      const device = c.kind === "device" ? c.draft.id : undefined;
      if (s[i]) return this._go({ v: "button", form: true, slot: i, device: s[i].device_id || device, draft: clone(s[i]) });
      this._go({ v: "pick", form: true, panels: true, learn: true, devices: !device, device, draft: { newname: "" }, done: (b, dev) => {
        s[i] = { name: "", icon: "", color: "", continuous: /^(vol|canal)[+-]$/.test(b.key || ""), ...b, ...(device ? {} : { device_id: dev }) };
      } });
    }
    _a_pickdev(d, c, id) { c.device = id; this._render(); }
    _a_picked(d, c) { c.done({ key: d.key }, c.device); this._pop(); }
    _a_pickedpanel(d, c) { c.done({ panel: d.p }, c.device); this._pop(); }
    async _a_learnnew(d, c) {
      const name = c.draft.newname.trim();
      if (!name) return this._toast(this.t("new_key_name"), true);
      const key = `x-${uid()}`;
      if (!(await this._try("learn", { device_id: c.device, key, name }, this.t("learned_ok")))) return;
      this._syncLearned(c.device);
      if (this._cur !== c) return;
      c.done({ key }, c.device);
      this._pop();
    }
    /** Aprender guarda en el servidor; el borrador abierto del mismo equipo se pone al día para no pisarlo al guardar. */
    _syncLearned(id) {
      const now = this._dev(id);
      for (const x of this._stack) if (x.draft?.id === id && x.draft.learned && now) Object.assign(x.draft, { rev: now.rev === x.draft.rev + 1 ? now.rev : x.draft.rev, learned: clone(now.learned), key_names: clone(now.key_names) });
    }
    _a_testkey(d, c) { this._send(c.draft.device_id || c.device, c.draft.key); }
    async _a_learnkey(d, c) {
      const id = c.draft.device_id || c.device;
      if (await this._try("learn", { device_id: id, key: c.draft.key }, this.t("learned_ok"))) { this._syncLearned(id); this._render(); }
    }
    async _a_unlearn(d, c) {
      const dev = clone(this._dev(c.draft.device_id || c.device));
      delete dev.learned[c.draft.key];
      if (await this._try("save_device", { device: dev }, this.t("saved"))) { this._syncLearned(dev.id); this._render(); }
    }
    _parent() { return this._stack[this._stack.length - 2]; }
    _a_savebutton(d, c) { const p = this._parent(); this._slots(p)[c.slot] = c.draft; this._pop(); }
    _a_movebutton(d, c) { const p = this._parent(); this._slots(p)[c.slot] = c.draft; p.move = c.slot; this._pop(); }
    _a_delbutton(d, c) { this._slots(this._parent())[c.slot] = null; this._pop(); }
    _a_addpage(d, c) { if (c.draft.pages.length < 12) { c.draft.pages.push(emptyPage()); this._page[`e-${c.draft.id}`] = c.draft.pages.length - 1; this._render(); } }
    _a_delpage(d, c) { c.draft.pages.splice(this._page[`e-${c.draft.id}`] || 0, 1); this._page[`e-${c.draft.id}`] = 0; this._render(); }
    async _a_savelayout(d, c) {
      const k = c.kind, below = this._parent().draft, same = below?.rev === c.draft.rev;
      const r = await this._try(`save_${k}`, { [k]: c.draft }, this.t("saved"));
      if (!r) return;
      // El formulario de abajo solo hereda la revisión si partía de la misma; si no, al guardarlo debe dar conflicto
      if (k === "action" && below) Object.assign(below, { pages: clone(c.draft.pages) }, same ? { rev: r.rev } : {});
      this._popFrom(c);
    }

    // equipo
    async _a_editdevice(d, c) {
      if (c.v === "layout") { // no se pierde lo movido
        const r = await this._try("save_device", { device: c.draft });
        if (!r) return;
        c.draft.rev = r.rev;
        if (this._cur !== c) return;
      }
      const id = c.draft?.id || c.id;
      this._go({ v: "devedit", form: true, kind: "device", draft: clone(this._dev(id)) });
    }
    async _a_savedevice(d, c) {
      const x = { ...c.draft, name: c.draft.name.trim(), code: (c.draft.code || "").trim().toUpperCase() || null, state_entity: (c.draft.state_entity || "").trim() || null };
      const isNew = !this._dev(x.id);
      if (!(await this._try("save_device", { device: x }, this.t("saved"))) || this._cur !== c) return;
      if (isNew) { this._stack = [{ v: "devices" }, { v: "device", id: x.id }]; return this._render(); }
      this._stack = this._stack.filter((s) => s.v !== "layout" || s.kind !== "device");
      this._pop();
    }
    async _a_deldevice(d, c) { if (await this._confirm("deldevice")) if (await this._try("delete_device", { device_id: c.draft.id }) && this._cur === c) this._a_tab({ v: "devices" }); }
    _a_gest(d, c) { const o = c.draft; if (o.gestures[d.g]) { delete o.gestures[d.g]; return this._render(); } this._go({ v: "pick", form: true, device: o.id, draft: {}, done: (b) => (o.gestures[d.g] = b) }); }
    _a_delim(d, c) { const o = c.draft; if (o.delimiter) { o.delimiter = null; return this._render(); } this._go({ v: "pick", form: true, device: o.id, draft: {}, done: (b) => (o.delimiter = b.key) }); }
    _a_favedit(d, c, id, i) { this._go({ v: "favorite", form: true, i, draft: i >= 0 ? clone(c.draft.favorites[i]) : { id: uid(), name: "", icon: "", color: "", digits: "", enter: false } }); }
    _a_savefav(d, c) {
      c.draft.name = c.draft.name.trim() || c.draft.digits;
      if (!/^\d{1,5}(\.\d{1,3})?$/.test(c.draft.digits)) return this._toast(this.t("channel"), true);
      const l = this._parent().draft.favorites;
      if (c.i >= 0) l[c.i] = c.draft; else l.push(c.draft);
      this._pop();
    }
    _a_delfav(d, c) { this._parent().draft.favorites.splice(c.i, 1); this._pop(); }

    // acción
    _a_newaction() { this._go({ v: "actedit", form: true, draft: { id: uid(), name: "", icon: "mdi:television", color: "", devices: [], wait: 0, steps: [], pages: [], gestures: {} } }); }
    _a_editaction(d, c) { this._go({ v: "actedit", form: true, draft: clone(this._act(c.id)) }); }
    _a_acdev(d, c, id) {
      const l = c.draft.devices, n = l.findIndex((x) => x.device_id === id);
      if (d.val === "") { if (n >= 0) l.splice(n, 1); } else if (n >= 0) l[n].power = d.val === "true"; else l.push({ device_id: id, power: d.val === "true" });
      this._render();
    }
    _a_mv(d, c, id, i) { const l = c.draft[d.kind]; [l[i - 1], l[i]] = [l[i], l[i - 1]]; this._render(); }
    _a_rmstep(d, c, id, i) { c.draft.steps.splice(i, 1); this._render(); }
    _a_addstep(d, c) {
      const steps = c.draft.steps;
      if (d.t === "key") return this._go({ v: "pick", form: true, devices: this._s.devices.length > 1, device: this._s.devices.length > 1 ? undefined : this._s.devices[0].id, draft: {}, done: (b, dev) => steps.push({ type: "key", device_id: dev, key: b.key }) });
      this._go({ v: "step", form: true, draft: d.t === "wait" ? { type: "wait", seconds: 1 } : d.t === "service" ? { type: "service", service: "", entity_id: "" } : { type: "favorite" } });
    }
    _a_stepfav(d, c, id, i, f) { this._parent().draft.steps.push({ type: "favorite", device_id: id, favorite_id: f }); this._pop(); }
    _a_savestep(d, c) { const s = c.draft; if (s.type === "service") { s.service = s.service.trim(); s.entity_id = s.entity_id.trim() || null; if (!/^\w+\.\w+$/.test(s.service)) return this._toast(this.t("service"), true); } this._parent().draft.steps.push(s); this._pop(); }
    async _a_saveaction(d, c) {
      const a = { ...c.draft, name: c.draft.name.trim(), wait: c.draft.wait || 0 };
      const isNew = !this._act(a.id);
      if (!a.name) return this._toast(this.t("name"), true);
      if (isNew && a.devices.some((x) => x.power)) {
        // Arranca con la primera página del primer equipo que enciende; luego se edita
        const dev = this._dev(a.devices.find((x) => x.power).device_id);
        a.pages = clone(dev.pages.slice(0, 1)).map((p) => ({ ...p, slots: p.slots.map((b) => b && { ...b, device_id: dev.id }) }));
        a.gestures = Object.fromEntries(Object.entries(dev.gestures).map(([g, k]) => [g, { ...k, device_id: dev.id }]));
      }
      if (await this._try("save_action", { action: a }, this.t("saved"))) this._popFrom(c);
    }
    async _a_delaction(d, c) { if (await this._confirm("delaction")) if (await this._try("delete_action", { action_id: c.draft.id }) && this._cur === c) this._a_tab({ v: "actions" }); }

    // asistente
    _a_wizard() { this._go({ v: "wizard", form: true, step: "brand", draft: { q: "" } }); }
    _a_wbrand(d) { this._go({ v: "wizard", form: true, step: "type", brand: d.b, draft: {} }); }
    _a_wbytype() { this._go({ v: "wizard", form: true, step: "type", draft: {} }); }
    _a_wtype(d, c) {
      const known = c.brand && this._cat.brands[c.brand][d.t];
      const codes = known || Object.keys(this._cat.codes).filter((x) => x[0] === d.t);
      this._go({ v: "wizard", form: true, step: "test", brand: c.brand, type: d.t, codes, i: 0, draft: { key: "power" } });
    }
    _a_wtest(d, c) { this._try("test_code", { code: c.codes[c.i], key: c.draft.key }); }
    _a_wno(d, c) { c.i++; this._render(); }
    _a_wprev(d, c) { c.i--; this._render(); }
    _a_wyes(d, c) { this._go({ v: "devedit", form: true, kind: "device", draft: this._newDevice(c.type, c.codes[c.i], c.brand) }); }
    _a_wempty(d, c) { this._go({ v: "devedit", form: true, kind: "device", draft: this._newDevice(c.type || "T", null, c.brand) }); }

    // configuración
    _a_captures() { this._go({ v: "captures" }); }
    async _a_delcap(d) { if (await this._confirm(d.n)) await this._try("delete_capture", { capture: d.n }); }
    async _a_restore() { const r = await this._try("restore_captures"); if (r) this._toast(this.t("restored", r.restored, r.failed), r.failed > 0); }
    _a_settings() { this._go({ v: "settings", form: true, draft: {} }); if (!this._s.bridge.settings) this._a_readsettings({}, this._cur); }
    async _a_readsettings(d, c) { if (await this._try("read_settings")) { c.draft = {}; this._render(); } }
    async _a_savesettings(d, c) {
      const values = Object.fromEntries(Object.entries(c.draft).filter(([k, v]) => v !== null && v !== this._s.bridge.settings[k]));
      if (!Object.keys(values).length) return this._pop();
      if (await this._try("write_settings", { values }, this.t("saved"))) { c.draft = {}; this._render(); }
    }
    async _a_export() {
      const data = await this._try("export");
      if (!data) return;
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 1)], { type: "application/json" }));
      a.download = "mqtt-ir-remote.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    }
    async _a_import() { if (await this._confirm("import")) this.shadowRoot.querySelector("input[type=file]").click(); }
  }

  if (!customElements.get("mqtt-ir-remote-card")) {
    customElements.define("mqtt-ir-remote-card", MqttIrRemoteCard);
    (window.customCards = window.customCards || []).push({ type: "mqtt-ir-remote-card", name: "MQTT IR Remote", description: "Universal infrared remote / Control remoto infrarrojo universal" });
  }
})();
