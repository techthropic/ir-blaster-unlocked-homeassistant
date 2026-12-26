#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dedos de verdad (protocolo de Chrome), reconexiones y dos pantallas a la vez. Mismo entorno y advertencia que prueba_tarjeta.py.

Uso: prueba_tactil.py URL ARCHIVO_TOKEN RUTA_DEL_TABLERO --mqtt HOST:PUERTO --base TÓPICO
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
    print(("  ok   " if bien else "  MAL  ") + n + ("" if bien else f"  -> {str(d)[:300]}"))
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

    host, puerto = a.mqtt.split(":")
    sub = await asyncio.create_subprocess_exec("docker", "run", "--rm", "--init", "--network", "host", "eclipse-mosquitto:2", "mosquitto_sub", "-h", host, "-p", puerto, "-t", f"{a.base}/orden", "-t", f"{a.base}/disponible", stdout=asyncio.subprocess.PIPE)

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

        async def abre():
            pg = await (await b.new_context(viewport={"width": 430, "height": 900}, locale="es-CO", has_touch=True, is_mobile=True)).new_page()
            await pg.goto(a.url + "/auth/authorize")
            await pg.evaluate("t=>localStorage.setItem('hassTokens',JSON.stringify(t))", {"access_token": tok, "token_type": "Bearer", "expires_in": 31536000, "hassUrl": a.url, "clientId": a.url + "/", "expires": int(time.time() * 1000) + 31536000000, "refresh_token": ""})
            await pg.goto(a.url + a.ruta)
            await aparece(pg)
            return pg, pg.locator("mqtt-ir-remote-card"), await pg.context.new_cdp_session(pg)

        pg, c, cdp = await abre()
        ws = lambda t, d={}: pg.evaluate("([t,d])=>document.querySelector('home-assistant').hass.connection.sendMessagePromise({type:'mqtt_ir_remote/'+t,...d})", [t, d])
        k = lambda key, **x: {"key": key, "name": "", "icon": "", "color": "", "continuous": False, **x}
        tv = {"id": "tv", "name": "TV", "code": "T0812", "pages": [{"slots": [k("vol+", continuous=True), k("vol-", continuous=True), k("ok")] + [None] * 6}, {"slots": [k("hdmi1")] + [None] * 8}]}
        await ws("import", {"data": {"devices": [tv], "actions": []}})

        async def a_tv(c):
            await c.locator("nav [data-v=devices]").tap(); await c.locator("[data-a=dev]").first.tap(); await c.locator("[data-k='vol+']").wait_for()

        async def dedos(tipo, *pts):
            await cdp.send("Input.dispatchTouchEvent", {"type": tipo, "touchPoints": [{"x": x, "y": y, "id": i} for i, x, y in pts]})

        async def centro(s):
            while not (r := await c.locator(s).first.bounding_box()):  # justo se estaba redibujando
                await pg.wait_for_timeout(50)
            return r["x"] + r["width"] / 2, r["y"] + r["height"] / 2

        async def quieto(n):
            await pg.wait_for_timeout(1800)
            hay = len(ordenes); await pg.wait_for_timeout(2500)
            ver(n, len(ordenes) == hay, f"siguió emitiendo: {hay} -> {len(ordenes)}")

        await a_tv(c); v1, v2, ok = await centro("[data-k='vol+']"), await centro("[data-k='vol-']"), await centro("[data-k=ok]")
        ordenes.clear(); await dedos("touchStart", (0, *ok)); await dedos("touchEnd"); await pg.wait_for_timeout(500)
        ver("un toque, una orden", [o["accion"] for o in ordenes] == ["emitir"], ordenes)
        ordenes.clear(); await dedos("touchStart", (0, *v1)); await pg.wait_for_timeout(1300); await dedos("touchEnd"); await pg.wait_for_timeout(300)
        ver("mantener con un dedo emite", len(ordenes) >= 2, ordenes); await quieto("y para al soltar")
        ordenes.clear(); await dedos("touchStart", (0, *ok)); await pg.wait_for_timeout(60); await dedos("touchStart", (0, *ok), (1, *v2)); await pg.wait_for_timeout(60); await dedos("touchEnd", (1, *v2)); await pg.wait_for_timeout(40); await dedos("touchEnd"); await pg.wait_for_timeout(700)
        ver("dos toques solapados son dos órdenes, en orden", [o.get("tecla") for o in ordenes] == ["ok", "vol-"], ordenes)
        await dedos("touchStart", (0, *v1), (1, *v2)); await pg.wait_for_timeout(1500); await dedos("touchEnd")
        await quieto("dos dedos a la vez: para al soltar")
        await dedos("touchStart", (0, *v1)); await pg.wait_for_timeout(900); await dedos("touchStart", (0, *v1), (1, *v2)); await pg.wait_for_timeout(900); await dedos("touchEnd", (1, *v2)); await pg.wait_for_timeout(300); await dedos("touchEnd")
        await quieto("un dedo y luego otro: para al soltar")
        await dedos("touchStart", (0, *v1)); await pg.wait_for_timeout(900); await pg.evaluate("document.querySelector('home-assistant').hass; history.pushState(null,'','/profile'); window.dispatchEvent(new Event('location-changed'))"); await quieto("si la tarjeta desaparece, para"); await dedos("touchEnd")
        await pg.goto(a.url + a.ruta); await pg.wait_for_selector("mqtt-ir-remote-card nav"); await a_tv(c)

        async def desliza(desde, dx, dy, pausa):
            x, y = desde
            await dedos("touchStart", (0, x, y))
            for i in range(1, 9):
                await dedos("touchMove", (0, x + dx * i / 8, y + dy * i / 8)); await pg.wait_for_timeout(pausa)
            await dedos("touchEnd"); await pg.wait_for_timeout(500)
        ordenes.clear(); await desliza(v2, -120, 4, 15)
        ver("deslizar con el dedo pasa de página", await c.locator("[data-k=hdmi1]").count() == 1); ver("sin emitir", not ordenes, ordenes)
        if await c.locator("[data-k=hdmi1]").count():
            await c.locator(".dots button").first.tap()
        ordenes.clear(); await desliza(v1, 130, 4, 110); ver("deslizar despacio desde vol+ no emite", not ordenes, ordenes)

        # dos pantallas
        pg2, c2, _ = await abre()
        await c.locator("[data-a=editlayout]").tap(); await c.locator("[data-a=editdevice]").tap(); await c.locator("[data-f=name]").wait_for(); await c.locator("[data-f=name]").fill("Otro nombre")
        await pg2.evaluate("document.querySelector('home-assistant').hass.connection.sendMessagePromise({type:'mqtt_ir_remote/learn',device_id:'tv',key:'x-nueva',name:'Nueva'})")
        await c.locator("[data-a=savedevice]").tap(); await pg.wait_for_timeout(800)
        e = await ws("export"); d = e["devices"][0]
        ver("guardar aquí no borra lo aprendido en otra pantalla", "x-nueva" in d["learned"] and d["learned"]["x-nueva"] in e["captures"], d["learned"])
        ver("avisa del conflicto y conserva lo escrito", "otra pantalla" in await c.evaluate("e=>e.shadowRoot.textContent") and await c.locator("[data-f=name]").count() == 1)
        acc = {"id": "ac", "name": "Original", "devices": [], "steps": [], "pages": [{"slots": [k("ok", device_id="tv")] + [None] * 8}]}
        await ws("save_action", {"action": acc}); await c.locator("nav [data-v=actions]").tap(); await c.locator("[data-a=run]").first.tap(); await c.locator("[data-a=editaction]").tap(); await c.locator("[data-f=name]").wait_for()
        await pg2.evaluate("a=>document.querySelector('home-assistant').hass.connection.sendMessagePromise({type:'mqtt_ir_remote/save_action',action:a})", {**(await ws("export"))["actions"][0], "name": "De la otra pantalla"}); await pg.wait_for_timeout(300)
        await c.locator("[data-a=actscreen]").tap(); await c.locator("[data-a=savelayout]").tap(); await pg.wait_for_timeout(700); await c.locator("[data-a=saveaction]").tap(); await pg.wait_for_timeout(600)
        ver("guardar los botones y luego la acción no pisa a la otra pantalla", (await ws("export"))["actions"][0]["name"] == "De la otra pantalla", (await ws("export"))["actions"][0]["name"])
        await pg2.context.close()

        # doble toque en Guardar
        await c.locator("nav [data-v=devices]").tap(); await c.locator("[data-a=dev]").first.tap(); await c.locator("[data-a=editlayout]").tap(); await c.locator('[data-i="2"]').tap(); await c.locator("[data-f=name]").fill("Aceptar")
        x, y = await centro("[data-a=savebutton]")
        for _ in range(2):
            await dedos("touchStart", (0, x, y)); await dedos("touchEnd"); await pg.wait_for_timeout(90)
        await pg.wait_for_timeout(500); ver("doble toque en Guardar cierra solo esa pantalla", await c.locator("[data-a=savelayout]").count() == 1)

        # cargar copia
        await c.locator("nav [data-v=config]").tap(); abrio = []
        pg.on("filechooser", lambda f: abrio.append(1)); await c.locator("[data-a=import]").tap(); await pg.wait_for_timeout(300)
        ver("cargar copia pide confirmar", not abrio)

        # pilas en la barra de arriba
        barra = lambda: c.locator(".stat").inner_text()
        await c.locator("[data-val=volts]").tap(); await pg.wait_for_timeout(300); ver("las pilas en voltios, arriba", " V" in await barra(), await barra())
        await c.locator("[data-val=percent]").tap(); await pg.wait_for_timeout(300); await c.locator("nav [data-v=devices]").tap()
        ver("como batería con porcentaje, en todas las pantallas", " %" in await barra() and await c.locator(".stat .bat i").count() == 1, await barra())
        pg3, c3, _ = await abre(); await pg3.wait_for_timeout(500); ver("la elección se guarda en el perfil", " %" in await c3.locator(".stat").inner_text()); await pg3.context.close()

        # aspecto: solo cambia el estilo
        await c.locator("nav [data-v=config]").tap(); lados = {}
        for x in ("classic", "ha"):
            await c.locator(f"[data-val={x}]").tap(); await pg.wait_for_timeout(300); await a_tv(c)
            lados[x] = await c.evaluate("e=>[e.shadowRoot.querySelector('.box').classList.contains('ha'),[...e.shadowRoot.querySelectorAll('main button')].map(b=>b.dataset.k||b.dataset.a||b.dataset.p),Math.min(...[...e.shadowRoot.querySelectorAll('main button')].map(b=>b.getBoundingClientRect().height))]")
            await c.locator("nav [data-v=config]").tap()
        ver("los dos aspectos tienen los mismos botones", lados["classic"][1] == lados["ha"][1] and [lados[x][0] for x in lados] == [False, True], lados)
        ver("ningún botón queda pequeño para el dedo", min(lados[x][2] for x in lados) >= 40, lados)

        # sin conexión no se acumulan toques
        await a_tv(c); await pg.context.set_offline(True)
        await pg.evaluate("document.querySelector('home-assistant').hass.connection.socket.close()"); await pg.wait_for_timeout(300); ordenes.clear()
        for _ in range(4):
            await dedos("touchStart", (0, *ok)); await dedos("touchEnd"); await pg.wait_for_timeout(120)
        ver("sin conexión lo dice", "sin conexión" in (await c.evaluate("e=>e.shadowRoot.querySelector('.box').textContent")).lower())
        await pg.context.set_offline(False); await pg.wait_for_timeout(7000); ver("al volver no salen los toques acumulados", not ordenes, ordenes)
        await a_tv(c); ordenes.clear(); await c.locator("[data-k=ok]").first.tap(); await pg.wait_for_timeout(500); ver("y sigue funcionando", len(ordenes) == 1, ordenes)

        # la entrada se recarga, y después falta un rato
        api = lambda ruta, m="POST", d=None: pg.evaluate("([m,r,d])=>document.querySelector('home-assistant').hass.callApi(m,r,d??undefined)", [m, ruta, d])
        eid = next(e["entry_id"] for e in await api("config/config_entries/entry", "GET") if e["domain"] == "mqtt_ir_remote")
        nombre = lambda: c.evaluate("e=>e.shadowRoot.querySelector('h2').textContent")

        async def renombra(n):
            d = (await ws("export"))["devices"][0]; await ws("save_device", {"device": {**d, "name": n}})
        await api(f"config/config_entries/entry/{eid}/reload"); await pg.wait_for_timeout(4000); await renombra("Tras recargar"); await pg.wait_for_timeout(500); await a_tv(c)
        ver("tras recargar la entrada la tarjeta sigue viva", await nombre() == "Tras recargar", await nombre())
        dis = lambda v: pg.evaluate("([i,v])=>document.querySelector('home-assistant').hass.connection.sendMessagePromise({type:'config_entries/disable',entry_id:i,disabled_by:v})", [eid, v])
        await dis("user"); await pg.evaluate("document.querySelector('home-assistant').hass.connection.reconnect(true)"); await pg.wait_for_timeout(3000)
        await dis(None); await pg.wait_for_timeout(8000); await renombra("Tras reconectar"); await pg.wait_for_timeout(500); await a_tv(c)
        ver("reconectar con la integración sin cargar: se recupera", await nombre() == "Tras reconectar", await nombre())
        await b.close()
    sub.terminate(); await sub.wait()
    print(f"\n{len(fallas)} fallas: {fallas}" if fallas else "\ntodo bien")
    return bool(fallas)


p = argparse.ArgumentParser()
p.add_argument("url"); p.add_argument("token"); p.add_argument("ruta"); p.add_argument("--mqtt", default="127.0.0.1:18883"); p.add_argument("--base", default="ir/simulador")
sys.exit(asyncio.run(main(p.parse_args())))
