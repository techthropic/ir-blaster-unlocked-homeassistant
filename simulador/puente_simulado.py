#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Un puente infrarrojo sin aparato: cumple `../contrato-mqtt.md` (versión 2, o 1 con --contrato 1) y muestra en pantalla lo que emitiría.
Uso: puente_simulado.py --broker HOST [--base ir/simulador]. Ver README.md. La lógica (`Puente`) no sabe de MQTT ni mira el reloj: eso lo pone quien la usa."""
import argparse, json, os, re, signal, sys, threading, time

COLA, VISTOS, LARGO, VENCE_MAX = 8, 16, 1023, 120000
T_ORDEN = 9000                                              # lo que se insiste con el chip ocupado
CANCELADA = "cancelada"
TECLAS = {"power": 0x01, "encender": 0x02, "apagar": 0x03, "canal+": 0x04, "canal-": 0x05, "vol+": 0x06, "vol-": 0x07, "silencio": 0x08, "1": 0x09, "2": 0x0A,
          "3": 0x0B, "4": 0x0C, "5": 0x0D, "6": 0x0E, "7": 0x0F, "8": 0x10, "9": 0x11, "0": 0x12, "entrada": 0x16, "menu": 0x21, "guia": 0x23, "salir": 0x24,
          "atras": 0x25, "arriba": 0x26, "abajo": 0x27, "izquierda": 0x28, "derecha": 0x29, "ok": 0x2A, "info": 0x2E, "hdmi1": 0x49, "hdmi2": 0x4A,
          "hdmi3": 0x4B, "hdmi4": 0x4C}                     # las mismas de esp32/main/contrato.c
V1 = ["emitir", "emitir_captura", "aprender", "cancelar", "guardar_captura", "leer_captura", "borrar_captura"]
V2 = ["mantener", "soltar", "secuencia", "leer_ajustes", "escribir_ajustes"]


class Mala(Exception):
    """La orden no se acepta; el texto va en «error»."""


def equipo(x):
    """«T0812», como en las listas públicas, o «032C», como lo pide el chip."""
    if isinstance(x, str):
        if re.fullmatch(r"[TCNSVYRMADH][0-9]{4}", x):
            v, i = int(x[1:]), "TCNSVYRMADH".index(x[0]); t = "0123467789A"[i] if v < 4096 else "BCDE-5FFF--"[i]
            if t != "-": return int(t, 16) << 12 | v & 0xFFF
        elif re.fullmatch(r"[0-9A-Fa-f]{4}", x): return int(x, 16)
    raise Mala("equipo: como T0812 o 032C")


def tecla(x):
    if isinstance(x, str):
        if x in TECLAS: return TECLAS[x]
        if re.fullmatch(r"[0-9A-Fa-f]{2}", x): return int(x, 16)
    raise Mala("tecla desconocida")


def nombre(x):
    if isinstance(x, str) and re.fullmatch(r"[a-z0-9-]{1,15}", x): return x
    raise Mala("captura: 1 a 15 letras minusculas, numeros o guiones")


def numero(j, campo, a, b):
    v = j.get(campo)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not a <= v <= b: raise Mala("%s obligatorio, de %d a %d" % (campo, a, b))
    return int(v)


def veces(j):
    v = j.get("veces", 1)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 1 <= v <= 20: raise Mala("veces: de 1 a 20")
    return int(v)


def captura_sintetica(n):
    """Una captura con el formato de `chip-uei.md`, distinta para cada nombre: cabecera, 32 bits inventados y cola. Ningún equipo la usa."""
    bits = 0
    for c in n.encode(): bits = (bits * 131 + c + 1) & 0xFFFFFFFF
    pares = [(4500, 4500), (560, 1690), (560, 560), (560, 40000)]                       # µs
    orden = [0] + [1 if bits >> i & 1 else 2 for i in range(31, -1, -1)] + [3]
    if len(orden) % 2: orden.append(3)
    d = (210).to_bytes(2, "big") + bytes([len(pares)]) + b"".join((x // 2).to_bytes(2, "big") for p in pares for x in p)
    d += bytes([len(orden)]) + bytes(orden[i] << 4 | orden[i + 1] for i in range(0, len(orden), 2))
    return (b"\0\0\1" + bytes([len(d)]) + d).hex()


class Orden:
    def __init__(s, i, accion, vence, **x):
        s.id, s.accion, s.vence, s.x, s.paso, s.inicio, s.espera, s.hasta, s.cancelada = i, accion, vence, x, 0, None, None, None, False


class Puente:
    def __init__(s, publicar, decir=print, contrato=2, emitir_ms=280, aprender_ms=3000, agotar_ms=31000, conectar_ms=1000, perdida_ms=60000, ajuste_ms=300,
                 mantener_ms=6000, mantiene_capturas=False, no_guarda=()):
        s.publicar, s.decir, s.contrato, s.emitir_ms, s.aprender_ms, s.agotar_ms = publicar, decir, contrato, emitir_ms, aprender_ms, agotar_ms
        s.conectar_ms, s.perdida_ms, s.ajuste_ms, s.mantener_ms, s.mantiene_capturas = conectar_ms, perdida_ms, ajuste_ms, mantener_ms, mantiene_capturas
        s.no_guarda = set(no_guarda)                        # ajustes que el aparato aceptará y no cambiará
        s.cola, s.vistos, s.capturas, s.sigue = [], [], {}, 0
        s.ajustes = {"autoapagado_min": 120, "nombre": "UnityRemote", "perfil": "de_fabrica", "horario": {"activo": False, "desde": 0, "hasta": 0}}
        s.lista_en, s.fuera, s.vuelve, s.descanso = conectar_ms, 0, None, False
        s.bateria, s.ocupado_hasta, s.agotar, s.incompletas, s.ultimo = 3.9, 0, 0, 0, None
        s.corte = None

    # --- lo que sale
    def json(s, tema, d, retener=False): s.publicar(tema, json.dumps(d, separators=(",", ":")), retener)

    def resultado(s, i, error=None, ok=None, **x):
        d = {"id": i, "ok": error is None if ok is None else ok}
        if error: d["error"] = error
        s.json("resultado", dict(d, **x))

    def cerrar(s, o, error=None, **x):
        """Saca la orden y contesta. Una secuencia que no terminó dice en qué tecla iba."""
        if o is s.cola[0]: s.sigue = 0
        s.cola.remove(o)
        if o.accion == "secuencia" and error: x["paso"] = o.paso
        if o.accion == "mantener" and o.inicio is not None: s.decir("  deja de emitir: %s" % x.get("fin", error))
        s.resultado(o.id, error, **x)

    def conectado(s):
        """Hay broker: se publica otra vez todo lo retenido, menos los ajustes, que solo salen cuando alguien los pide."""
        s.publicar("disponible", "online", True); s.json("capturas", sorted(s.capturas), True); s.ultimo = None

    def sesion(s, t):
        if s.lista_en is not None and t >= s.lista_en: return "lista"
        if s.descanso: return "descanso"
        return "perdida" if s.lista_en is None and t - s.fuera >= s.perdida_ms else "conectando"

    def estado(s, t):
        e = {"sesion": s.sesion(t), "bateria_v": s.bateria}
        if s.contrato > 1:
            o = s.cola[0] if s.cola and s.cola[0].inicio is not None else None
            e.update(contrato=2, firmware="simulado", aparato="Simulador", ultimo_corte=s.corte, ocupado={"aprender": "aprendiendo", "mantener": "manteniendo", "secuencia": "secuencia"}.get(o and o.accion),
                     capacidades=V1 + V2, max_mantener_ms=s.mantener_ms)
        if e != s.ultimo: s.ultimo = e; s.json("estado", e, True)

    # --- fallas a voluntad: por la consola o por el tópico BASE/simulador
    def falla(s, linea, t):
        p = linea.split(); o = p[0] if p else ""
        try: n = float(p[1]) if len(p) > 1 else None
        except ValueError: n = None
        if o == "perder": s.perder(t); s.vuelve = t + n * 1000 if n else None
        elif o == "volver": s.vuelve, s.descanso, s.lista_en = None, False, t + s.conectar_ms
        elif o == "ocupado": s.ocupado_hasta = t + (3 if n is None else n) * 1000
        elif o == "agotar": s.agotar = int(n or 1)
        elif o == "incompleta": s.incompletas = int(n or 1)
        elif o == "pilas" and n: s.bateria = n
        elif o == "descansar" and not s.cola: s.perder(t, "descanso"); s.descanso = True
        elif o == "no-guarda": s.no_guarda = set(p[1:])
        else: s.decir("perder [S] | volver | ocupado [S] | agotar [N] | incompleta [N] | pilas V | descansar | no-guarda [CAMPO...]"); return
        s.decir("FALLA %s" % linea)

    def perder(s, t, motivo="sin_aviso"):
        if s.lista_en is not None and t >= s.lista_en: s.corte = {"motivo": motivo, "numero": (s.corte or {"numero": 0})["numero"] + 1}
        s.lista_en, s.fuera = None, t
        if s.cola and (s.cola[0].inicio is not None or s.cola[0].espera is not None):         # la que iba por la mitad falla; las que esperan siguen, hasta que venzan
            s.cerrar(s.cola[0], "se corto la conexion", **({"fin": "cortada"} if s.cola[0].accion == "mantener" else {}))

    # --- lo que llega
    def mensaje(s, dato, t, retenida=False):
        if retenida or len(dato) > LARGO: s.decir("orden retenida o muy larga: ignorada"); return
        i = None
        try:
            try: j = json.loads(dato)
            except (ValueError, RecursionError): j = None
            if not isinstance(j, dict): raise Mala("no es JSON")
            i = j.get("id")
            if not isinstance(i, str) or not 0 < len(i.encode(errors="replace")) < 40: i = i[:39] if isinstance(i, str) and i else None; raise Mala("falta id, o es muy largo")
            a = j.get("accion")
            if a in ("guardar_captura", "leer_captura", "borrar_captura"): s.de_capturas(a, i, j); return
            if a == "cancelar": s.cancelar(i); return
            if i in s.vistos: return                        # repetida: ni se emite ni se contesta otra vez
            if a == "soltar" and s.contrato > 1: s.anotar(i); s.soltar(i); return
            if s.contrato > 1 and a in ("leer_ajustes", "escribir_ajustes") and "vence_ms" not in j: vence = 30000        # el contrato no se lo exige a estas dos
            else: vence = numero(j, "vence_ms", 100, VENCE_MAX); veces(j)
            if a not in V1 + (V2 if s.contrato > 1 else []): raise Mala("accion desconocida")
            o = Orden(i, a, t + vence, **getattr(s, "pide_" + a)(j))
            if len(s.cola) >= COLA: raise Mala("cola llena")
        except Mala as e: s.resultado(i, str(e)); return
        s.anotar(i); s.cola.append(o)
        if s.descanso: s.descanso, s.lista_en = False, t + s.conectar_ms
        s.relevo(t)

    def anotar(s, i): s.vistos = (s.vistos + [i])[-VISTOS:]

    def pide_emitir(s, j):
        return dict(veces=veces(j), equipo=equipo(j.get("equipo")), tecla=tecla(j.get("tecla")))

    def guardada(s, j):
        n = nombre(j.get("captura"))
        if n not in s.capturas: raise Mala("no existe esa captura")
        return n

    def pide_emitir_captura(s, j): return dict(veces=veces(j), captura=s.guardada(j))
    def pide_aprender(s, j): return dict(captura=nombre(j.get("captura")))

    def pide_mantener(s, j):
        tope = numero(j, "tope_ms", 100, s.mantener_ms)
        if "captura" not in j: return dict(equipo=equipo(j.get("equipo")), tecla=tecla(j.get("tecla")), tope=tope)
        if "equipo" in j or "tecla" in j: raise Mala("equipo y tecla, o captura: no los dos")
        n = s.guardada(j)
        if not s.mantiene_capturas: raise Mala("captura no se puede mantener")
        return dict(captura=n, tope=tope)

    def pide_secuencia(s, j):
        e, q = equipo(j.get("equipo")), j.get("teclas")
        if not isinstance(q, list) or not 1 <= len(q) <= 8: raise Mala("teclas: una lista de 1 a 8")
        return dict(equipo=e, teclas=[tecla(x) for x in q], pausa=numero(j, "pausa_ms", 100, 2000))

    def pide_leer_ajustes(s, j): return {}

    def pide_escribir_ajustes(s, j):
        n = {k: v for k, v in j.items() if k not in ("id", "accion", "vence_ms")}
        for k, v in n.items():
            if k in ("perfil", "horario"): raise Mala("%s: solo lectura" % k)
            if k not in ("autoapagado_min", "nombre"): raise Mala("ajuste desconocido")
            if k == "autoapagado_min" and (isinstance(v, bool) or not isinstance(v, (int, float)) or not 120 <= v <= 1080 or v != int(v)): raise Mala("autoapagado_min: entero de 120 a 1080")
            if k == "nombre" and not (isinstance(v, str) and re.fullmatch(r"[ -~]{1,20}", v)): raise Mala("nombre: 1 a 20 caracteres ASCII imprimibles")
        if not n: raise Mala("ningun ajuste que escribir")
        return dict(nuevos=n)

    def de_capturas(s, a, i, j):
        if a == "guardar_captura":
            n, d = nombre(j.get("captura")), j.get("datos")
            if not (isinstance(d, str) and re.fullmatch(r"00([0-9a-fA-F]{2}){4,218}", d)): raise Mala("datos invalidos")
            s.capturas[n] = d.lower(); s.resultado(i, captura=n)
        else:
            n = j.get("captura")
            if not isinstance(n, str) or n not in s.capturas: raise Mala("no existe esa captura")
            if a == "leer_captura": s.resultado(i, captura=n, datos=s.capturas[n]); return
            del s.capturas[n]; s.resultado(i, captura=n)
        s.json("capturas", sorted(s.capturas), True)

    def cancelar(s, i):
        habia = False
        for o in s.cola[::-1]:
            if o.accion not in ("aprender", "secuencia"): continue
            habia = True
            if o.accion == "secuencia" and o.hasta is not None: o.cancelada = True      # la tecla que ya salió termina
            else: s.cerrar(o, CANCELADA)
        s.resultado(i, None if habia else "no se esta aprendiendo")

    def soltar(s, i):
        for o in s.cola[::-1]:
            if o.accion == "mantener": s.cerrar(o, fin="soltada")
        s.resultado(i)

    def relevo(s, t):
        """Llegó otra orden con una `mantener` en curso: si es la misma tecla, corre el tope; si no, la detiene."""
        while len(s.cola) > 1 and s.cola[0].accion == "mantener" and s.cola[0].inicio is not None:
            o, n = s.cola[:2]; igual = n.accion == "mantener" and all(o.x.get(k) == n.x.get(k) for k in ("equipo", "tecla", "captura"))
            if igual:
                n.inicio, n.hasta = o.inicio, min(t + n.x["tope"], o.inicio + s.mantener_ms); o.inicio = None
                s.decir("  sigue emitiendo: renovada, quedan %d ms" % (n.hasta - t))
            s.cerrar(o, fin="renovada" if igual else "reemplazada")
            if not igual: break

    # --- el paso del tiempo
    def reloj(s, t):
        if s.vuelve is not None and t >= s.vuelve: s.vuelve, s.lista_en = None, t + s.conectar_ms
        for o in s.cola[:]:
            if o.inicio is None and o.espera is None and t >= o.vence: s.cerrar(o, "vencida")
        if s.cola and s.sesion(t) == "lista": s.avanzar(s.cola[0], t)
        s.estado(t)

    def avanzar(s, o, t):
        if o.hasta is None:                                 # por empezar, o entre dos teclas de una secuencia
            if t < s.sigue: return
            if t < s.ocupado_hasta:
                if o.espera is None: o.espera = t           # ya salió: no vence, se insiste
                if t - o.espera >= T_ORDEN: s.cerrar(o, "sin respuesta")
                return
            o.espera = None
            if o.inicio is None: o.inicio = t
            s.empezar(o, t); return
        if t < o.hasta: return
        s.terminar(o, t)

    def empezar(s, o, t):
        x = o.x; que = "captura %s" % x["captura"] if "captura" in x else "equipo %04X tecla %02X" % (x["equipo"], x["teclas"][o.paso] if "teclas" in x else x["tecla"]) if "equipo" in x else ""
        if o.accion in ("emitir", "emitir_captura", "secuencia"): s.decir("EMITIRÍA %s" % que); o.hasta = t + s.emitir_ms
        elif o.accion == "mantener": s.decir("EMITIRÍA SIN PARAR %s, tope %d ms" % (que, x["tope"])); o.hasta = t + x["tope"]; s.relevo(t)
        elif o.accion == "aprender": s.decir("APRENDIENDO %s" % x["captura"]); o.hasta = t + (s.agotar_ms if s.agotar else s.aprender_ms)
        else: o.hasta = t + s.ajuste_ms

    def terminar(s, o, t):
        x = o.x
        if o.accion == "mantener": s.cerrar(o, fin="tope")
        elif o.accion in ("emitir", "emitir_captura"):
            x["veces"] -= 1; o.hasta = None
            if not x["veces"]: s.cerrar(o)
        elif o.accion == "secuencia":
            o.paso += 1; o.hasta = None
            if o.paso == len(x["teclas"]): s.cerrar(o)
            elif o.cancelada: s.cerrar(o, CANCELADA)
            else: s.sigue = t + x["pausa"]
        elif o.accion == "aprender":
            if s.agotar: s.agotar -= 1; s.cerrar(o, "tiempo agotado al aprender"); return
            if s.incompletas: s.incompletas -= 1; s.cerrar(o, "senal incompleta: acerca el control, de frente, y repite"); return
            n = x["captura"]; s.capturas[n] = d = captura_sintetica(n)
            s.cerrar(o, captura=n, datos=d); s.json("capturas", sorted(s.capturas), True)
        else:
            nuevos = x.get("nuevos", {}); mal = [k for k in nuevos if k in s.no_guarda]
            for k, v in nuevos.items():
                if k not in mal: s.ajustes[k] = int(v) if k == "autoapagado_min" else v; s.decir("ESCRIBIRÍA %s = %s" % (k, v))
            s.json("ajustes", s.ajustes, True); s.cerrar(o, "%s: el aparato no lo guardo" % mal[0] if mal else None)


def cliente(a, paso_s=0.05):
    """Une la lógica con el broker. Devuelve (cliente, puente, parar)."""
    import paho.mqtt.client as mqtt
    ahora = lambda: time.monotonic() * 1000
    llave = threading.RLock(); base = a.base.strip("/"); fin = threading.Event()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=a.cliente or "", clean_session=True)
    def publicar(tema, dato, retener):                      # sin broker no se guarda nada: al volver se publica el estado del momento
        print("%s  %s %s" % (time.strftime("%T"), tema, dato), flush=True)
        if c.is_connected(): c.publish("%s/%s" % (base, tema), dato, 1, retener)
    p = Puente(publicar, lambda x: print("%s  %s" % (time.strftime("%T"), x), flush=True), a.contrato, a.emitir_ms, a.aprender_ms, a.agotar_ms, a.conectar_ms, a.perdida_ms,
               mantiene_capturas=a.mantener_capturas)
    p.lista_en = p.fuera = ahora(); p.lista_en += a.conectar_ms
    def llega(_, __, m):
        with llave:
            if m.topic == base + "/orden": print("%s> orden %s" % (time.strftime("%T"), m.payload.decode(errors="replace")), flush=True); p.mensaje(m.payload, ahora(), m.retain)
            elif not m.retain: p.falla(m.payload.decode(errors="replace"), ahora())
    def conecta(_, __, ___, razon, *____):
        if razon.is_failure: print("el broker no acepta: %s" % razon, flush=True); return
        c.subscribe([(base + "/orden", 1), (base + "/simulador", 1)])
        with llave: p.conectado()
    c.on_message, c.on_connect = llega, conecta
    c.will_set(base + "/disponible", "offline", 1, True); c.reconnect_delay_set(1, 5)
    if a.usuario: c.username_pw_set(a.usuario, a.clave)
    c.connect(a.broker, a.puerto, 30); c.loop_start()
    def vueltas():
        while not fin.wait(paso_s):
            with llave: p.reloj(ahora())
    h = threading.Thread(target=vueltas, daemon=True); h.start()
    def parar():
        fin.set(); h.join(); m = c.publish(base + "/disponible", "offline", 1, True)
        try: m.wait_for_publish(2)
        except RuntimeError: pass                           # ya no había broker
        c.disconnect(); c.loop_stop()
    def falla(l):
        with llave: p.falla(l, ahora())
    p.por_consola = falla
    return c, p, parar


def argumentos(v=None):
    e = os.environ.get; a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--broker", default=e("SIM_BROKER", "localhost")); a.add_argument("--puerto", type=int, default=int(e("SIM_PUERTO", 1883)))
    a.add_argument("--base", default=e("SIM_BASE", "ir/simulador")); a.add_argument("--cliente", default=e("SIM_CLIENTE"), help="id de cliente MQTT; sin él, al azar")
    a.add_argument("--usuario", default=e("SIM_USUARIO")); a.add_argument("--clave", default=e("SIM_CLAVE"), help="mejor por SIM_CLAVE: un argumento se ve en la lista de procesos")
    a.add_argument("--contrato", type=int, choices=(1, 2), default=int(e("SIM_CONTRATO", 2)))
    for n, x, h in (("emitir", 280, "lo que tarda una tecla"), ("aprender", 3000, "lo que tarda en llegar la captura"), ("agotar", 31000, "lo que espera un aprendizaje que se agota"),
                    ("conectar", 1000, "de perdida a lista"), ("perdida", 60000, "sin aparato este tiempo: «perdida»")): a.add_argument("--%s-ms" % n, type=int, default=x, help=h)
    a.add_argument("--mantener-capturas", action="store_true", help="acepta mantener una captura; el Gear4 no puede")
    return a.parse_args(v)


def main():
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    a = argumentos()
    try: c, p, parar = cliente(a)
    except OSError as e: sys.exit("no hay broker en %s:%d: %s" % (a.broker, a.puerto, e))
    p.por_consola("ayuda")
    try:
        for l in sys.stdin: l.strip() and p.por_consola(l.strip())
        threading.Event().wait()                            # sin consola (un servicio): sigue hasta que lo paren
    except KeyboardInterrupt: pass
    finally: parar()


if __name__ == "__main__": main()
