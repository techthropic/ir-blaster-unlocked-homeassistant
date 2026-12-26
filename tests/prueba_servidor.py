#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Prueba de punta a punta contra un HA y un puente simulado locales. Nunca contra una instalación real: crea y borra cosas.

Uso: prueba_servidor.py URL_DE_HA ARCHIVO_TOKEN [--broker HOST] [--base TÓPICO]
Hace el alta inicial si el HA está recién creado y deja el token en ARCHIVO_TOKEN.
"""
import argparse
import asyncio
import pathlib
import sys
import time

import aiohttp

D = "mqtt_ir_remote"
fallas = []


def ver(nombre, bien, detalle=""):
    print(("  ok   " if bien else "  MAL  ") + nombre + ("" if bien else f"  -> {detalle}"))
    if not bien:
        fallas.append(nombre)


class WS:
    def __init__(self, ws):
        self.ws, self.n, self.esperan, self.eventos = ws, 0, {}, {}

    async def lee(self):
        async for m in self.ws:
            d = m.json()
            if d["type"] == "event":
                self.eventos[d["id"]] = d["event"]
            elif d["id"] in self.esperan:
                self.esperan.pop(d["id"]).set_result(d)

    async def pide(self, tipo, **k):
        self.n += 1
        f = self.esperan[self.n] = asyncio.get_running_loop().create_future()
        await self.ws.send_json({"id": self.n, "type": tipo, **k})
        r = await asyncio.wait_for(f, 60)
        r["id_pedido"] = self.n
        return r

    async def ir(self, tipo, **k):
        r = await self.pide(f"{D}/{tipo}", **k)
        return ("ok", r["result"]) if r["success"] else (r["error"]["code"], r["error"]["message"])


async def token(s, url, archivo):
    cid = url + "/"
    async with s.get(f"{url}/api/onboarding") as r:
        pasos = {p["step"]: p["done"] for p in await r.json()} if r.status == 200 else {"user": True}
    if pasos["user"]:
        return pathlib.Path(archivo).read_text().strip()
    async with s.post(f"{url}/api/onboarding/users", json={"client_id": cid, "name": "p", "username": "p", "password": "prueba-local", "language": "es"}) as r:
        code = (await r.json())["auth_code"]
    async with s.post(f"{url}/auth/token", data={"grant_type": "authorization_code", "code": code, "client_id": cid}) as r:
        t = (await r.json())["access_token"]
    h = {"Authorization": f"Bearer {t}"}
    for paso, cuerpo in (("core_config", {}), ("analytics", {}), ("integration", {"client_id": cid, "redirect_uri": cid})):
        await s.post(f"{url}/api/onboarding/{paso}", json=cuerpo, headers=h)
    async with s.ws_connect(url.replace("http", "ws") + "/api/websocket") as ws:
        await ws.receive_json(); await ws.send_json({"type": "auth", "access_token": t}); await ws.receive_json()
        await ws.send_json({"id": 1, "type": "auth/long_lived_access_token", "client_name": "prueba", "lifespan": 30})
        t = (await ws.receive_json())["result"]
    pathlib.Path(archivo).write_text(t)
    return t


async def alta(s, url, h, dominio, *datos):
    async with s.post(f"{url}/api/config/config_entries/flow", json={"handler": dominio}, headers=h) as r:
        f = await r.json()
    for d in datos:
        async with s.post(f"{url}/api/config/config_entries/flow/{f['flow_id']}", json=d, headers=h) as r:
            f = await r.json()
    return f


def boton(k, **x):
    return {"key": k, "name": "", "icon": "", "color": "", "continuous": False, **x}


async def main(a):
    async with aiohttp.ClientSession() as s:
        t = await token(s, a.url, a.archivo)
        h = {"Authorization": f"Bearer {t}"}
        async with s.get(f"{a.url}/api/config/config_entries/entry", headers=h) as r:
            hay = {e["domain"] for e in await r.json()}
        if "mqtt" not in hay:
            f = await alta(s, a.url, h, "mqtt", {"broker": a.broker, "port": 1883, "other_settings": {"set_client_cert": False, "set_ca_cert": "off"}})
            ver("alta de MQTT", f.get("type") == "create_entry", f)
        if D not in hay:
            f = await alta(s, a.url, h, D, {"name": "Puente", "base_topic": "mal/#", "backup_captures": True})
            ver("tópico no válido se rechaza", f.get("errors") == {"base_topic": "invalid_topic"}, f)
            f = await alta(s, a.url, h, D, {"name": "Puente", "base_topic": a.base, "backup_captures": True})
            ver("alta del puente", f.get("type") == "create_entry", f)
        f = await alta(s, a.url, h, D, {"name": "Otro", "base_topic": a.base, "backup_captures": True})
        ver("no se agrega dos veces", f.get("reason") == "already_configured", f)

        async with s.ws_connect(a.url.replace("http", "ws") + "/api/websocket", max_msg_size=0) as crudo:
            await crudo.receive_json(); await crudo.send_json({"type": "auth", "access_token": t}); await crudo.receive_json()
            ws = WS(crudo)
            lector = asyncio.create_task(ws.lee())
            for _ in range(30):  # la entrada reintenta sola si MQTT llegó después
                if (r := await ws.pide(f"{D}/subscribe"))["success"]:
                    break
                await asyncio.sleep(1)
            sub = r["id_pedido"]
            await asyncio.sleep(0.2)
            est = lambda: ws.eventos[sub]
            for _ in range(40):
                await asyncio.sleep(0.25)
                if est()["bridge"]["online"]:
                    break
            ver("puente en línea", est()["bridge"]["online"])
            v2 = "mantener" in est()["bridge"]["capabilities"]
            print("       contrato", est()["bridge"]["status"].get("contrato", 1))
            await ws.ir("import", data={"devices": [], "actions": []})

            async def estado(e):
                async with s.get(f"{a.url}/api/states/{e}", headers=h) as r:
                    return await r.json() if r.status == 200 else None

            tv = {"id": "tv", "name": "TV sala", "code": "T0812", "learned": {}, "delimiter": "15", "pages": [{"slots": [boton("vol+", continuous=True), {"panel": "numpad"}] + [None] * 7}],
                  "favorites": [{"id": "f1", "name": "Uno", "digits": "7.1", "enter": True}], "gestures": {"up": {"key": "vol+"}}}
            ver("guardar equipo", (await ws.ir("save_device", device=tv))[0] == "ok")
            ver("equipo no válido", (await ws.ir("save_device", device={**tv, "code": "zz"}))[0] == "invalid")
            ver("botón con tecla y panel", (await ws.ir("save_device", device={**tv, "pages": [{"slots": [{"key": "ok", "panel": "numpad"}] + [None] * 8}]}))[0] == "invalid")
            await asyncio.sleep(0.5)
            rem = await estado("remote.tv_sala")
            ver("sale un remote", rem and rem["state"] == "unknown" and rem["attributes"].get("assumed_state"), rem)

            r = await ws.ir("press", device_id="tv", key="vol+"); ver("emitir", r[0] == "ok", r)
            r = await ws.ir("press", device_id="tv", key="silencio"); ver("silencio con estado desconocido no se inventa", r[0] == "ok" and est()["state"]["tv"]["mute"] is None, r)
            r = await ws.ir("press", device_id="tv", key="x-nada"); ver("tecla sin aprender", r[0] == "not_learned", r)
            r = await ws.ir("press", device_id="no", key="ok"); ver("equipo que no existe", r[0] == "unknown_device", r)
            await ws.ir("press", device_id="tv", key="encender"); await asyncio.sleep(.2)
            ver("encender deja estado supuesto", est()["state"]["tv"]["power"] is True and not est()["state"]["tv"]["power_real"], est()["state"])
            await ws.ir("press", device_id="tv", key="power"); await asyncio.sleep(.2)
            ver("alternar lo invierte", est()["state"]["tv"]["power"] is False)
            await ws.ir("assume", device_id="tv", values={"power": True, "mute": False}); await asyncio.sleep(.2)
            ver("corregir a mano", est()["state"]["tv"]["power"] is True)

            r = await ws.ir("favorite", device_id="tv", favorite_id="f1"); ver("favorito 7.1 con OK", r[0] == "ok", r)

            r = await ws.ir("learn", device_id="tv", key="x-hub", name="Inicio"); ver("aprender tecla nueva", r[0] == "ok", r)
            c1 = est()["devices"][0]["learned"].get("x-hub")
            await asyncio.sleep(1)
            ver("queda en el equipo, en el puente y en el respaldo", c1 == r[1] and c1 in est()["bridge"]["captures"] and c1 in est()["backup"], est()["devices"][0]["learned"])
            r = await ws.ir("press", device_id="tv", key="x-hub"); ver("emitir la aprendida", r[0] == "ok", r)
            r = await ws.ir("learn", device_id="tv", key="x-hub"); await asyncio.sleep(1)
            ver("aprender otra vez borra la vieja del puente", r[0] == "ok" and c1 not in est()["bridge"]["captures"], r)
            ver("pero la copia de HA se queda", c1 in est()["backup"])
            viejo = {**est()["devices"][0], "rev": est()["devices"][0]["rev"] - 1, "learned": {}}
            r = await ws.ir("save_device", device=viejo)
            ver("guardar un borrador viejo da conflicto y no borra lo aprendido", r[0] == "conflict" and "x-hub" in est()["devices"][0]["learned"], r)
            c2 = est()["devices"][0]["learned"]["x-hub"]
            r = await ws.ir("delete_capture", capture=c2); ver("no se borra una en uso", r[0] == "in_use", r)
            pend = asyncio.create_task(ws.ir("learn", device_id="tv", key="ok")); await asyncio.sleep(.7)
            ver("se ve que está escuchando", est()["learning"] == {"device_id": "tv", "key": "ok"}, est()["learning"])
            await ws.ir("cancel_learn"); r = await pend
            ver("cancelar la escucha", r[0] == "cancelled" and "ok" not in est()["devices"][0]["learned"] and est()["learning"] is None, r)

            dvd = {"id": "dvd", "name": "DVD", "type": "Y", "code": None, "learned": {}}
            await ws.ir("save_device", device=dvd)
            acc = {"id": "ver", "name": "Ver película", "devices": [{"device_id": "tv", "power": True}, {"device_id": "dvd", "power": True}], "wait": 0.5,
                   "steps": [{"type": "key", "device_id": "tv", "key": "hdmi1"}, {"type": "wait", "seconds": 0.5}, {"type": "favorite", "device_id": "tv", "favorite_id": "f1"},
                             {"type": "service", "service": "input_boolean.turn_on", "entity_id": "input_boolean.tv_real"}]}
            r = await ws.ir("save_action", action=acc); ver("guardar acción", r[0] == "ok", r)
            r = await ws.ir("save_action", action={**acc, "id": "b", "devices": [{"device_id": "zz", "power": True}]}); ver("acción con equipo inexistente", r[0] == "invalid", r)
            r = await ws.ir("delete_device", device_id="tv"); ver("no se borra un equipo que usa una acción", r[0] == "invalid", r)
            r = await ws.ir("run_action", action_id="ver"); ver("lanzar acción", r[0] == "ok", r)
            r = await ws.ir("run_action", action_id="ver"); ver("no corren dos a la vez", r[0] == "busy", r)
            for _ in range(80):
                await asyncio.sleep(.25)
                if est()["running"]["status"] != "running":
                    break
            run = est()["running"]
            ver("termina bien y avisa del equipo que no pudo", run["status"] == "done" and run["skipped"] == ["dvd"], run)
            ver("la acción movió HA y la entrada", (await estado("input_boolean.tv_real"))["state"] == "on" and est()["state"]["tv"]["input"] == "HDMI 1", est()["state"]["tv"])
            await ws.ir("run_action", action_id="ver"); await asyncio.sleep(.2); await ws.ir("cancel_action"); await asyncio.sleep(.3)
            ver("cancelar acción", est()["running"]["status"] == "cancelled", est()["running"])

            await ws.ir("save_device", device={**est()["devices"][0], "state_entity": "input_boolean.tv_real"}); await asyncio.sleep(.3)
            ver("estado real gana", est()["state"]["tv"]["power_real"] and est()["state"]["tv"]["power"], est()["state"]["tv"])
            await s.post(f"{a.url}/api/services/input_boolean/turn_off", json={"entity_id": "input_boolean.tv_real"}, headers=h); await asyncio.sleep(.4)
            ver("sigue a la entidad", est()["state"]["tv"]["power"] is False and (await estado("remote.tv_sala"))["state"] == "off")

            async with s.post(f"{a.url}/api/services/remote/send_command", json={"entity_id": "remote.tv_sala", "command": ["vol+", "vol-"]}, headers=h) as r:
                ver("remote.send_command", r.status == 200, r.status)
            async with s.post(f"{a.url}/api/services/remote/turn_on", json={"entity_id": "remote.tv_sala"}, headers=h) as r:
                ver("remote.turn_on", r.status == 200, r.status)
            async with s.get(f"{a.url}/api/states", headers=h) as r:
                bot = [e["entity_id"] for e in await r.json() if e["entity_id"].startswith("button.") and "ver_pel" in e["entity_id"]]
            ver("botón de la acción", len(bot) == 1, bot)

            if v2:
                t0 = time.time(); p = asyncio.create_task(ws.ir("hold", device_id="tv", key="vol+")); await asyncio.sleep(.8)
                p2 = asyncio.create_task(ws.ir("hold", device_id="tv", key="vol+")); r = await p; ver("mantener se renueva", r == ("ok", "renovada"), r)
                await asyncio.sleep(.4); await ws.ir("release"); r = await p2; ver("soltar la detiene", r == ("ok", "soltada"), r)
                r = await ws.ir("hold", device_id="tv", key="vol+"); ver("sin renovar, para sola", r == ("ok", "tope"), r)
                r = await ws.ir("hold", device_id="tv", key="x-hub"); ver("captura que no se sostiene", r[0] in ("cannot_hold", "ok"), r)
                r = await ws.ir("test_code", code="T0812", key="power"); ver("asistente: probar código", r[0] == "ok", r)
                r = await ws.ir("read_settings"); ver("leer ajustes", r[0] == "ok" and est()["bridge"]["settings"], r)
                r = await ws.ir("write_settings", values={"nombre": "Prueba", "autoapagado_min": 240}); await asyncio.sleep(.3)
                ver("escribir ajustes", r[0] == "ok" and est()["bridge"]["settings"]["nombre"] == "Prueba", r)
                r = await ws.ir("write_settings", values={"autoapagado_min": 5}); ver("autoapagado fuera de rango", r[0] != "ok", r)
                r = await ws.ir("write_settings", values={"perfil": "x"}); ver("ajuste de solo lectura", r[0] != "ok", r)
            else:
                r = await ws.ir("hold", device_id="tv", key="vol+"); ver("contrato 1: mantener no se ofrece", r[0] == "unsupported", r)
                r = await ws.ir("read_settings"); ver("contrato 1: ajustes no se ofrecen", r[0] == "unsupported", r)

            r = await ws.ir("export"); copia = r[1]; ver("exportar", c2 in copia["captures"] and len(copia["devices"]) == 2, r)
            await ws.ir("delete_action", action_id="ver"); await ws.ir("delete_device", device_id="tv"); await asyncio.sleep(1)
            ver("borrar equipo limpia sus capturas y su remote", c2 not in est()["bridge"]["captures"] and (await estado("remote.tv_sala")) is None, est()["bridge"]["captures"])
            r = await ws.ir("import", data=copia); ver("importar", r[0] == "ok" and len(est()["devices"]) == 2, r)
            r = await ws.ir("restore_captures"); await asyncio.sleep(.5)
            ver("recargar en el puente", r[0] == "ok" and r[1]["restored"] >= 1 and c2 in est()["bridge"]["captures"], r)
            r = await ws.ir("reorder", kind="devices", ids=["dvd", "tv"]); ver("ordenar", [d["id"] for d in est()["devices"]] == ["dvd", "tv"], r)
            async with s.get(f"{a.url}/api/config/config_entries/entry", headers=h) as r:
                eid = next(e["entry_id"] for e in await r.json() if e["domain"] == D)
            await s.post(f"{a.url}/api/config/config_entries/entry/{eid}/reload", headers=h); await asyncio.sleep(.5)
            ver("al recargar la entrada avisa a quien estaba suscrito", est().get("gone") is True)
            r = await ws.ir("catalog"); ver("catálogo", "T0812" in r[1]["codes"])
            lector.cancel()
    print(f"\n{len(fallas)} fallas" if fallas else "\ntodo bien")
    return bool(fallas)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("url"); p.add_argument("archivo"); p.add_argument("--broker", default="g4mq2"); p.add_argument("--base", default="ir/simulador")
    sys.exit(asyncio.run(main(p.parse_args())))
