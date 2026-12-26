#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""El último corte: motivo y hora, contra el simulador. Mismo entorno y advertencia que prueba_servidor.py.

Uso: prueba_corte.py URL ARCHIVO_TOKEN [--broker CONTENEDOR] [--base TÓPICO]
"""
import argparse
import asyncio
import json
import pathlib
import subprocess
import sys
from datetime import datetime, timezone

import aiohttp

fallas = []


def ver(n, bien, d=""):
    print(("  ok   " if bien else "  MAL  ") + n + ("" if bien else f"  -> {str(d)[:300]}"))
    if not bien:
        fallas.append(n)


async def main(a):
    def manda(topico, dato, *mas):
        subprocess.run(["docker", "exec", a.broker, "mosquitto_pub", "-t", f"{a.base}/{topico}", "-m", dato, *mas], check=True)
    h = {"Authorization": "Bearer " + pathlib.Path(a.archivo).read_text().strip()}
    async with aiohttp.ClientSession(headers=h) as s:
        async def corte():
            async with s.get(a.url + "/api/states") as r:
                return next(e for e in await r.json() if e["entity_id"].startswith("sensor.") and "reason" in e["attributes"])
        async def entrada():
            async with s.get(a.url + "/api/config/config_entries/entry") as r:
                return next(e["entry_id"] for e in await r.json() if e["domain"] == "mqtt_ir_remote")
        reciente = lambda e: e["state"] != "unknown" and abs((datetime.now(timezone.utc) - datetime.fromisoformat(e["state"])).total_seconds()) < 6
        manda("simulador", "perder"); await asyncio.sleep(1.5); e = await corte()
        ver("un corte en vivo trae motivo y hora", e["attributes"]["reason"] == "sin_aviso" and reciente(e), e)
        hora = e["state"]; await s.post(f"{a.url}/api/config/config_entries/entry/{await entrada()}/reload"); await asyncio.sleep(2); e = await corte()
        ver("al recargar conserva la hora", e["state"] == hora, e)
        manda("simulador", "volver"); await asyncio.sleep(8); e = await corte(); ver("al reconectar no cambia", e["state"] == hora, e)
        async def estado(c, *mas):
            manda("estado", json.dumps({"sesion": "lista", "contrato": 2, "bateria_v": 3.9, "ultimo_corte": c}), *mas); await asyncio.sleep(.6); return await corte()
        e = await estado({"motivo": "apagado", "numero": 50}); ver("apagado", e["attributes"]["reason"] == "apagado" and reciente(e), e); hora = e["state"]
        await asyncio.sleep(1.2); e = await estado({"motivo": "apagado", "numero": 51}); ver("dos iguales seguidos cuentan como dos", e["state"] != hora, e); hora = e["state"]
        e = await estado(None); ver("el puente arranca de nuevo: se conserva el anterior", e["state"] == hora and e["attributes"]["reason"] == "apagado", e)
        await asyncio.sleep(1.2); e = await estado({"motivo": "apagado", "numero": 51}); ver("mismo número tras arrancar: es otro corte", e["state"] != hora, e)
        e = await estado({"motivo": "uno_nuevo", "numero": 1}, "-r"); ver("un motivo desconocido no rompe nada", e["attributes"]["reason"] == "uno_nuevo", e)
        # Retenido y visto después: pasó algo sin que HA mirara
        eid = await entrada()
        async with s.ws_connect(a.url + "/api/websocket") as w:
            await w.receive(); await w.send_json({"type": "auth", "access_token": h["Authorization"][7:]}); await w.receive()
            for i, v in ((1, "user"), (2, None)):
                await w.send_json({"id": i, "type": "config_entries/disable", "entry_id": eid, "disabled_by": v}); await w.receive()
                if v:
                    manda("estado", json.dumps({"sesion": "lista", "contrato": 2, "ultimo_corte": {"motivo": "bateria", "numero": 9}}), "-r")
        await asyncio.sleep(2.5); e = await corte(); ver("un corte que HA no vio queda sin hora", e["attributes"]["reason"] == "bateria" and e["state"] == "unknown", e)
    print(f"\n{len(fallas)} fallas" if fallas else "\ntodo bien")
    return bool(fallas)


p = argparse.ArgumentParser()
p.add_argument("url"); p.add_argument("archivo"); p.add_argument("--broker", default="g4mq2"); p.add_argument("--base", default="ir/simulador")
sys.exit(asyncio.run(main(p.parse_args())))
