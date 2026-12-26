#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Usa la tarjeta como una persona, en un HA local con el puente simulado, y mira qué órdenes llegan al puente.

Uso: prueba_tarjeta.py URL ARCHIVO_TOKEN RUTA_DEL_TABLERO --mqtt HOST:PUERTO [--base ir/simulador]
Necesita playwright, Chrome y mosquitto_sub (o docker con eclipse-mosquitto). Nunca contra una instalación real: reemplaza los equipos.
"""
import argparse
import asyncio
import json
import pathlib
import sys
import time

from playwright.async_api import async_playwright

fallas = []


def ver(n, bien, d=""):
    print(("  ok   " if bien else "  MAL  ") + n + ("" if bien else f"  -> {d}"))
    if not bien:
        fallas.append(n)


async def aparece(pg):
    """Espera la tarjeta. Chrome aborta la carga (ERR_NETWORK_CHANGED) si otro contenedor de la máquina cambia la red: se recarga."""
    for intento in range(4):
        try:
            return await pg.wait_for_selector("mqtt-ir-remote-card nav", timeout=10000)
        except Exception:
            if intento == 3:
                raise
            print("  ...  la página no cargó, se recarga")
            await pg.reload()


async def main(a):
    ordenes = []
    sub = await asyncio.create_subprocess_exec("docker", "run", "--rm", "--init", "--network", "host", "eclipse-mosquitto:2", "mosquitto_sub", "-h", a.mqtt.split(":")[0], "-p", a.mqtt.split(":")[1],
                                               "-t", f"{a.base}/orden", "-t", f"{a.base}/disponible", stdout=asyncio.subprocess.PIPE)

    async def oye():
        async for l in sub.stdout:
            if l.startswith(b"{"):
                ordenes.append(json.loads(l))
            else:  # «disponible» es retenido: su llegada dice que ya se está escuchando
                listo.set()
    listo = asyncio.Event()
    asyncio.create_task(oye())
    await asyncio.wait_for(listo.wait(), 60)
    tok = pathlib.Path(a.token).read_text().strip()
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)
        pg = await (await b.new_context(viewport={"width": 430, "height": 900}, locale="es-CO")).new_page()
        err = []
        pg.on("pageerror", lambda e: err.append(str(e)))
        await pg.goto(a.url + "/auth/authorize")
        await pg.evaluate("([t,l])=>{localStorage.setItem('hassTokens',JSON.stringify(t));localStorage.setItem('selectedLanguage',l)}",
                          [{"access_token": tok, "token_type": "Bearer", "expires_in": 31536000, "hassUrl": a.url, "clientId": a.url + "/", "expires": int(time.time() * 1000) + 31536000000, "refresh_token": ""}, '"es"'])
        await pg.goto(a.url + a.ruta)
        await pg.wait_for_selector("mqtt-ir-remote-card header", timeout=30000)
        c = pg.locator("mqtt-ir-remote-card")

        async def toca(s):
            await c.locator(s).first.click()
            if "save" in s:  # la tarjeta ignora clics un instante después de guardar
                await pg.wait_for_timeout(500)
        ws = lambda t, d={}: pg.evaluate("([t,d])=>{const h=document.querySelector('home-assistant').hass;return h.connection.sendMessagePromise({type:'mqtt_ir_remote/'+t,...d})}", [t, d])
        snap = lambda: ws("export")
        texto = lambda: c.evaluate("e=>e.shadowRoot.querySelector('.box').innerText")

        async def centro(s):
            r = await c.locator(s).first.bounding_box()
            return r["x"] + r["width"] / 2, r["y"] + r["height"] / 2

        k = lambda key, **x: {"key": key, "name": "", "icon": "", "color": "", "continuous": False, **x}
        await ws("import", {"data": {"devices": [{"id": "tv", "name": "TV", "code": "T0812", "gestures": {"up": {"key": "vol+"}, "tap": {"key": "silencio"}, "double_tap": {"key": "power"}},
                 "favorites": [{"id": "f", "name": "Siete", "digits": "71", "enter": False}],
                 "pages": [{"slots": [k("vol+", continuous=True), k("ok"), {"panel": "gestures"}, {"panel": "favorites"}] + [None] * 5}, {"slots": [k("hdmi1")] + [None] * 8}]}], "actions": []}})
        await toca("nav [data-v=devices]"); await toca("[data-a=dev]")
        ordenes.clear(); await toca("[data-k=ok]"); await pg.wait_for_timeout(500)
        ver("un toque, una orden", [(o["accion"], o.get("tecla")) for o in ordenes] == [("emitir", "ok")], ordenes)

        x, y = await centro("[data-k='vol+']")
        ordenes.clear(); await pg.mouse.move(x, y); await pg.mouse.down(); await pg.wait_for_timeout(2300); await pg.mouse.up(); await pg.wait_for_timeout(600)
        acc = [o["accion"] for o in ordenes]
        if "mantener" in acc:
            ver("mantener: renueva y suelta", acc[0] == "mantener" and acc.count("mantener") in (2, 3, 4) and acc[-1] == "soltar" and "emitir" not in acc, acc)
        else:
            n = len(acc); await pg.wait_for_timeout(1500)
            ver("mantener con contrato 1: repite y para al soltar", n >= 2 and set(acc) == {"emitir"} and len(ordenes) == n, [n, len(ordenes)])
        ordenes.clear(); await pg.mouse.move(x, y); await pg.mouse.down(); await pg.wait_for_timeout(1000); await pg.evaluate("window.dispatchEvent(new Event('blur'))"); await pg.wait_for_timeout(2500)
        n = len(ordenes); await pg.wait_for_timeout(1200); await pg.mouse.up()
        ver("si la ventana pierde el foco, para", n > 0 and len(ordenes) == n, [o["accion"] for o in ordenes])

        ordenes.clear(); await pg.mouse.move(x + 250, y); await pg.mouse.down(); await pg.mouse.move(x, y, steps=5); await pg.mouse.up(); await pg.wait_for_timeout(500)
        ver("deslizar pasa de página sin emitir", await c.locator("[data-k=hdmi1]").count() == 1 and not ordenes, ordenes)
        await toca(".dots button:nth-child(1)")

        await toca("[data-p=gestures]"); gx, gy = await centro(".pad")
        ordenes.clear(); await pg.mouse.move(gx, gy); await pg.mouse.down(); await pg.mouse.move(gx, gy - 120, steps=4); await pg.mouse.up(); await pg.wait_for_timeout(400)
        ver("gesto arriba", [o.get("tecla") for o in ordenes] == ["vol+"], ordenes)
        ordenes.clear(); await pg.mouse.click(gx, gy); await pg.wait_for_timeout(700); ver("un toque", [o.get("tecla") for o in ordenes] == ["silencio"], ordenes)
        ordenes.clear(); await pg.mouse.dblclick(gx, gy); await pg.wait_for_timeout(700); ver("doble toque", [o.get("tecla") for o in ordenes] == ["power"], ordenes)
        await toca("[data-a=back]")
        await toca("[data-p=favorites]"); ordenes.clear(); await toca("[data-a=fav]"); await pg.wait_for_timeout(2500)
        t = [o.get("teclas") or o.get("tecla") for o in ordenes]; ver("canal favorito", t in ([["7", "1"]], ["7", "1"]), ordenes)
        await toca("[data-a=back]")

        # editor
        await toca("[data-a=editlayout]"); await toca('[data-i="1"]'); await c.locator("[data-f=name]").fill("Aceptar"); await toca('.sw [data-val="#43a047"]')
        ver("elegir color no borra el nombre escrito", await c.locator("[data-f=name]").input_value() == "Aceptar")
        await toca("[data-a=movebutton]"); await toca('[data-i="8"]')
        await toca('[data-i="4"]'); await c.locator("[data-f=newname]").fill("Inicio"); await toca("[data-a=learnnew]")
        await pg.wait_for_timeout(700); ver("se ve la escucha con Cancelar", await c.locator(".sheet [data-a=nolearn]").count() == 1)
        await c.locator("[data-a=savelayout]").wait_for(timeout=15000)
        ver("la tecla aprendida aparece", "Inicio" in await texto(), await texto())
        await toca("[data-a=savelayout]"); await pg.wait_for_timeout(500)
        s = (await snap())["devices"][0]["pages"][0]["slots"]
        ver("se guardó lo movido, lo nuevo y lo aprendido", s[8] and s[8]["name"] == "Aceptar" and s[1] is None and s[4]["key"].startswith("x-") and s[4]["key"] in (await snap())["devices"][0]["learned"], s)
        ordenes.clear(); await toca("[data-a=dev], [data-k^=x-]"); await pg.wait_for_timeout(500); ver("emite la captura", [o["accion"] for o in ordenes] == ["emitir_captura"], ordenes)
        await toca("[data-a=editlayout]"); await toca('[data-i="4"]'); await toca("[data-a=learnkey]"); await pg.wait_for_timeout(700); await toca("[data-a=nolearn]"); await pg.wait_for_timeout(700)
        ver("cancelar la escucha deja la tecla como estaba", (await snap())["devices"][0]["learned"].get(s[4]["key"]) and "Cancelado" in await texto(), await texto())

        # asistente con filas de tipo y código
        await toca("nav [data-v=devices]"); await toca("[data-a=wizard]"); await toca("[data-a=wbytype]"); await toca("[data-a=wtype][data-t=S]")
        ordenes.clear(); await toca("[data-a=wtest]"); await pg.wait_for_timeout(2200); cod = ordenes[0]["equipo"] if ordenes else ""
        ver("asistente prueba un código del tipo", cod.startswith("S"), ordenes)
        await toca("[data-a=wno]"); await toca("[data-a=wyes]"); await c.locator("[data-f=name]").fill("Deco"); await toca("[data-a=savedevice]"); await pg.wait_for_timeout(600)
        d = [x for x in (await snap())["devices"] if x["name"] == "Deco"]
        ver("crea el equipo con el código siguiente", len(d) == 1 and d[0]["code"][0] == "S" and d[0]["code"] != cod and d[0]["pages"], d)

        # acción nueva
        await toca("nav [data-v=actions]"); await toca("[data-a=newaction]"); await c.locator("[data-f=name]").fill("Ver tele"); await toca('[data-a=acdev][data-id=tv][data-val="true"]')
        ver("elegir equipos conserva el nombre", await c.locator("[data-f=name]").input_value() == "Ver tele")
        await c.locator("[data-f=wait]").fill("0.5"); await toca("[data-a=addstep][data-t=key]"); await toca("[data-a=pickdev]"); await toca("[data-a=picked][data-key=hdmi2]"); await toca("[data-a=addstep][data-t=wait]"); await toca("[data-a=savestep]")
        await toca("[data-a=saveaction]"); await pg.wait_for_timeout(600)
        ordenes.clear(); await toca("[data-a=run]"); await pg.wait_for_timeout(3000)
        ver("la acción enciende, espera y cambia la entrada", [o.get("tecla") for o in ordenes] == ["encender", "hdmi2"], ordenes)
        ver("abre su pantalla con las teclas del equipo", await c.locator("[data-k='vol+']").count() == 1)
        await toca("[data-a=editaction]"); await toca("[data-a=delaction]"); n1 = len((await snap())["actions"]); await toca("[data-a=delaction]"); await pg.wait_for_timeout(400)
        ver("borrar pide confirmación", n1 == 1 and len((await snap())["actions"]) == 0)
        ver("nombre con HTML no se ejecuta", (await ws("save_device", {"device": {"id": "h", "name": "<img src=x onerror=alert(1)>"}}))["rev"] == 1 and await (toca("nav [data-v=devices]")) is None and await c.locator("img").count() == 0)
        ver("sin errores de JavaScript", not err, err)
        await b.close()
    sub.terminate()
    await sub.wait()
    print(f"\n{len(fallas)} fallas: {fallas}" if fallas else "\ntodo bien")
    return bool(fallas)


p = argparse.ArgumentParser()
p.add_argument("url"); p.add_argument("token"); p.add_argument("ruta"); p.add_argument("--mqtt", default="127.0.0.1:18883"); p.add_argument("--base", default="ir/simulador")
sys.exit(asyncio.run(main(p.parse_args())))
