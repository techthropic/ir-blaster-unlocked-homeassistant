#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas del simulador: la lógica con un reloj falso y, al final, el programa completo contra un broker mínimo en 127.0.0.1. No sale a la red."""
import json, os, socket, struct, subprocess, sys, threading, time, unittest
sys.dont_write_bytecode = True
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
import puente_simulado as ps


class Base(unittest.TestCase):
    contrato = 2; extra = {}
    def setUp(s):
        s.pub, s.dicho, s.t = [], [], 0
        s.p = ps.Puente(lambda a, d, r: s.pub.append((a, json.loads(d) if a != "disponible" else d, r)), s.dicho.append, s.contrato, **s.extra)
        s.pasa(1100); s.pub.clear()
    def pasa(s, ms):
        for _ in range(0, ms, 50): s.t += 50; s.p.reloj(s.t)
    def m(s, **o): s.p.mensaje(json.dumps(o).encode(), s.t)
    def r(s, i=None): return [d for a, d, _ in s.pub if a == "resultado" and (i is None or d["id"] == i)]
    def uno(s, i): x = s.r(i); s.assertEqual(len(x), 1, x); return x[0]
    def emitidas(s): return [x for x in s.dicho if x.startswith("EMITIRÍA")]
    def ocupados(s): return [d["ocupado"] for a, d, _ in s.pub if a == "estado"]
    def tecla(s, i="a", **o): s.m(**dict(dict(id=i, accion="emitir", equipo="T0812", tecla="vol+", vence_ms=5000), **o))
    def mantener(s, i="m", **o): s.m(**dict(dict(id=i, accion="mantener", equipo="T0812", tecla="vol+", tope_ms=2000, vence_ms=5000), **o))
    def secuencia(s, i="s", **o): s.m(**dict(dict(id=i, accion="secuencia", equipo="T0812", teclas=["1", "2", "3"], pausa_ms=500, vence_ms=5000), **o))


class Version1(Base):
    contrato = 1
    def test_estado_y_acciones(s):
        s.p.conectado(); s.pasa(50)
        s.assertIn(("disponible", "online", True), s.pub); s.assertIn(("capturas", [], True), s.pub); s.assertIn(("estado", {"sesion": "lista", "bateria_v": 3.9}, True), s.pub)
        s.mantener(); s.assertEqual(s.uno("m"), {"id": "m", "ok": False, "error": "accion desconocida"})
        s.tecla(); s.pasa(400); s.assertEqual(s.uno("a"), {"id": "a", "ok": True})


class Version2(Base):
    def test_emitir_veces(s): s.tecla(veces=3); s.pasa(1500); s.assertEqual(len(s.emitidas()), 3); s.assertTrue(s.uno("a")["ok"])
    def test_cola_de_ocho(s):
        for i in range(9): s.tecla("q%d" % i)
        s.assertEqual(s.uno("q8")["error"], "cola llena"); s.pasa(4000); s.assertEqual([x["id"] for x in s.r()], ["q8"] + ["q%d" % i for i in range(8)])
    def test_id_repetido(s): s.tecla(); s.tecla(); s.pasa(1000); s.tecla(); s.pasa(1000); s.assertEqual((len(s.emitidas()), len(s.r())), (1, 1))
    def test_id_vuelve_a_valer_tras_16(s):
        for i in range(17): s.tecla("i%d" % i); s.pasa(400)
        s.tecla("i0"); s.pasa(400); s.assertEqual(len(s.r("i0")), 2)
    def test_vence(s): s.p.perder(s.t); s.tecla(vence_ms=1000); s.pasa(1100); s.assertEqual(s.uno("a")["error"], "vencida"); s.p.falla("volver", s.t); s.pasa(3000); s.assertFalse(s.emitidas())
    def test_retenida_y_larga(s):
        s.p.mensaje(b'{"id":"a","accion":"cancelar"}', s.t, True); s.assertFalse(s.pub)
        for n, hay in ((1023, 1), (1024, 0)):
            s.pub.clear(); b = b'{"id":"a","accion":"cancelar","x":""}'; s.p.mensaje(b.replace(b'""', b'"' + b"x" * (n - len(b)) + b'"'), s.t); s.assertEqual(len(s.pub), hay)
    def test_mantener_tope(s):
        s.mantener(); s.pasa(100); s.assertIn("manteniendo", s.ocupados()); s.pasa(1700); s.assertFalse(s.r()); s.pasa(400)
        s.assertEqual(s.uno("m"), {"id": "m", "ok": True, "fin": "tope"}); s.assertIsNone(s.ocupados()[-1])
    def test_mantener_soltada(s): s.mantener(); s.pasa(500); s.m(id="x", accion="soltar"); s.assertEqual(s.uno("m")["fin"], "soltada"); s.assertEqual(s.uno("x"), {"id": "x", "ok": True})
    def test_soltar_sin_nada(s): s.m(id="x", accion="soltar"); s.assertEqual(s.r(), [{"id": "x", "ok": True}])
    def test_soltar_antes_de_empezar(s):
        s.p.perder(s.t); s.mantener(); s.tecla(); s.m(id="x", accion="soltar"); s.assertEqual(s.uno("m"), {"id": "m", "ok": True, "fin": "soltada"})
        s.p.falla("volver", s.t); s.pasa(2000); s.assertEqual(len(s.emitidas()), 1); s.assertTrue(s.uno("a")["ok"])
    def test_renovar(s):
        s.mantener("m1"); s.pasa(1500); s.mantener("m2"); s.assertEqual(s.uno("m1")["fin"], "renovada"); s.pasa(1800); s.assertFalse(s.r("m2")); s.pasa(400)
        s.assertEqual(s.uno("m2")["fin"], "tope"); s.assertEqual(len(s.emitidas()), 1)
    def test_renovar_no_pasa_del_maximo(s):
        s.mantener("m0", tope_ms=6000); s.pasa(5800); s.mantener("m1", tope_ms=6000); s.assertEqual(s.uno("m0")["fin"], "renovada"); s.pasa(300); s.assertEqual(s.uno("m1")["fin"], "tope")
    def test_reemplazada(s): s.mantener(); s.pasa(300); s.tecla(); s.assertEqual(s.uno("m")["fin"], "reemplazada"); s.pasa(500); s.assertTrue(s.uno("a")["ok"])
    def test_otra_tecla_reemplaza(s): s.mantener("m1"); s.pasa(300); s.mantener("m2", tecla="vol-"); s.assertEqual(s.uno("m1")["fin"], "reemplazada"); s.pasa(2200); s.assertEqual(s.uno("m2")["fin"], "tope")
    def test_cortada(s): s.mantener(); s.pasa(300); s.p.falla("perder", s.t); s.assertEqual(s.uno("m"), {"id": "m", "ok": False, "error": "se corto la conexion", "fin": "cortada"})
    def test_mantener_captura(s):
        s.p.capturas["tv"] = ps.captura_sintetica("tv"); o = dict(id="m", accion="mantener", captura="tv", tope_ms=500, vence_ms=5000)
        s.m(**o); s.assertEqual(s.uno("m")["error"], "captura no se puede mantener"); s.p.mantiene_capturas = True; s.m(**dict(o, id="n")); s.pasa(700); s.assertEqual(s.uno("n")["fin"], "tope")
    def test_secuencia(s):
        s.secuencia(); s.tecla(tecla="ok"); s.pasa(200); s.assertIn("secuencia", s.ocupados()); s.pasa(3000)
        s.assertEqual([x[-2:] for x in s.emitidas()], ["09", "0A", "0B", "2A"]); s.assertEqual([x["id"] for x in s.r()], ["s", "a"]); s.assertEqual(s.uno("s"), {"id": "s", "ok": True})
    def test_secuencia_cortada(s): s.secuencia(); s.pasa(900); s.p.perder(s.t); s.assertEqual(s.uno("s"), {"id": "s", "ok": False, "error": "se corto la conexion", "paso": 1}); s.p.falla("volver", s.t); s.pasa(3000); s.assertEqual(len(s.emitidas()), 2)
    def test_secuencia_cancelada(s):
        for espera, salen in ((100, 1), (500, 1), (900, 2)):
            s.setUp(); s.secuencia(); s.pasa(espera); s.m(id="c", accion="cancelar"); s.assertTrue(s.uno("c")["ok"]); s.pasa(3000)
            s.assertEqual(s.uno("s"), {"id": "s", "ok": False, "error": "cancelada", "paso": salen}); s.assertEqual(len(s.emitidas()), salen)
    def test_cancelar(s):
        s.m(id="c", accion="cancelar"); s.assertEqual(s.uno("c")["error"], "no se esta aprendiendo")
        s.m(id="l", accion="aprender", captura="tv", vence_ms=5000); s.pasa(500); s.assertIn("aprendiendo", s.ocupados()); s.m(id="d", accion="cancelar"); s.assertEqual(s.uno("l")["error"], "cancelada"); s.assertFalse(s.p.capturas)
    def test_aprender(s):
        s.m(id="l", accion="aprender", captura="tv", vence_ms=5000); s.pasa(3200); r = s.uno("l"); d = bytes.fromhex(r["datos"])
        s.assertEqual(r["captura"], "tv"); s.assertEqual((d[0], d[3]), (0, len(d) - 4)); n = d[6]; k = 7 + 4 * n; s.assertEqual(len(d), k + 1 + (d[k] + 1) // 2); s.assertTrue(all(x >> 4 < n and x & 15 < n for x in d[k + 1:]))
        s.assertIn(("capturas", ["tv"], True), s.pub); s.m(id="g", accion="guardar_captura", captura="copia", datos=r["datos"]); s.assertTrue(s.uno("g")["ok"])
        s.m(id="r", accion="leer_captura", captura="copia"); s.assertEqual(s.uno("r")["datos"], r["datos"]); s.m(id="e", accion="emitir_captura", captura="copia", vence_ms=500); s.pasa(400); s.assertTrue(s.uno("e")["ok"])
        s.m(id="b", accion="borrar_captura", captura="copia"); s.assertEqual(s.pub[-1], ("capturas", ["tv"], True)); s.m(id="b2", accion="borrar_captura", captura="copia"); s.assertFalse(s.uno("b2")["ok"])
    def test_aprender_que_falla(s):
        s.p.falla("agotar", s.t); s.m(id="l", accion="aprender", captura="tv", vence_ms=5000); s.pasa(30900); s.assertFalse(s.r()); s.pasa(300); s.assertEqual(s.uno("l")["error"], "tiempo agotado al aprender")
        s.p.falla("incompleta", s.t); s.m(id="i", accion="aprender", captura="tv", vence_ms=5000); s.pasa(3200); s.assertIn("senal incompleta", s.uno("i")["error"]); s.assertFalse(s.p.capturas)
    def test_chip_ocupado(s):
        s.p.falla("ocupado 2", s.t); s.tecla(); s.pasa(1900); s.assertFalse(s.r()); s.pasa(500); s.assertTrue(s.uno("a")["ok"])
        s.p.falla("ocupado 20", s.t); s.tecla("b"); s.pasa(9200); s.assertEqual(s.uno("b")["error"], "sin respuesta")
    def test_perder_y_volver_solo(s):
        s.p.falla("perder 5", s.t); s.pasa(100); s.tecla(vence_ms=9000); s.assertEqual(s.p.ultimo["sesion"], "conectando"); s.pasa(6500); s.assertTrue(s.uno("a")["ok"])
        s.p.falla("perder", s.t); s.pasa(61000); s.assertEqual(s.p.ultimo["sesion"], "perdida")
    def test_ajustes(s):
        s.m(id="l", accion="leer_ajustes"); s.pasa(400); s.assertTrue(s.uno("l")["ok"])
        s.assertIn(("ajustes", {"autoapagado_min": 120, "nombre": "UnityRemote", "perfil": "de_fabrica", "horario": {"activo": False, "desde": 0, "hasta": 0}}, True), s.pub)
        s.m(id="e", accion="escribir_ajustes", autoapagado_min=1080, nombre="Estudio"); s.pasa(400); s.assertTrue(s.uno("e")["ok"]); s.assertEqual((s.p.ajustes["autoapagado_min"], s.p.ajustes["nombre"]), (1080, "Estudio"))
        s.p.falla("no-guarda nombre", s.t); s.m(id="n", accion="escribir_ajustes", nombre="Otro"); s.pasa(400); s.assertIn("nombre", s.uno("n")["error"]); s.assertEqual(s.p.ajustes["nombre"], "Estudio")
    def test_ajustes_malos(s):
        antes = json.dumps(s.p.ajustes)
        for k, x in enumerate(({}, dict(perfil="de_fabrica"), dict(horario={}), dict(otro=1), dict(autoapagado_min=119), dict(autoapagado_min=1081), dict(autoapagado_min="200"), dict(autoapagado_min=True), dict(autoapagado_min=200.5),
                               dict(autoapagado_min=1e999), dict(nombre=""), dict(nombre="x" * 21), dict(nombre="ñ"), dict(nombre="a\n"), dict(nombre=5), dict(nombre="bien", autoapagado_min=1), dict(nombre="bien", perfil="x"))):
            s.m(id="z%d" % k, accion="escribir_ajustes", **x); s.assertFalse(s.uno("z%d" % k)["ok"], x)
        s.pasa(1000); s.assertEqual(json.dumps(s.p.ajustes), antes); s.assertFalse([1 for a, _, _ in s.pub if a == "ajustes"])
    def test_ordenes_malas(s):
        n = 0
        for x in (b"", b"x", b"[]", b"null", b"\xff", b'{"id":5}', b'{"id":"a"}', b"[" * 900, b'{"id":"a","accion":["emitir"],"vence_ms":500}'): s.p.mensaje(x, s.t); n += 1
        for x in (dict(accion="emitir", tecla="vol+", equipo=7), dict(accion="emitir", equipo="T9999", tecla=[]), dict(accion="mantener", equipo="T0812", tecla="vol+"), dict(accion="mantener", equipo="T0812", tecla="vol+", tope_ms="500"),
                  dict(accion="mantener", equipo="T0812", tecla="vol+", tope_ms=6001), dict(accion="mantener", equipo="T0812", tecla="vol+", captura="x", tope_ms=500), dict(accion="mantener", tope_ms=99), dict(accion="secuencia", equipo="T0812", teclas=[], pausa_ms=100),
                  dict(accion="secuencia", equipo="T0812", teclas=["1"] * 9, pausa_ms=100), dict(accion="secuencia", equipo="T0812", teclas="123", pausa_ms=100), dict(accion="secuencia", equipo="T0812", teclas=["1", 2], pausa_ms=100),
                  dict(accion="secuencia", equipo="T0812", teclas=["1"], pausa_ms=99), dict(accion="borrar")): s.m(id="z%d" % n, vence_ms=500, **x); n += 1
        s.pasa(500); s.assertEqual(len(s.r()), n); s.assertFalse([x for x in s.r() if x["ok"]]); s.assertFalse(s.emitidas())
    def test_ultimo_corte(s):
        e = lambda: [d for a, d, _ in s.pub if a == "estado"][-1]["ultimo_corte"]
        s.p.conectado(); s.pasa(50); s.assertIsNone(e())
        s.p.falla("perder 1", s.t); s.pasa(3000); s.assertEqual(e(), {"motivo": "sin_aviso", "numero": 1})
        s.p.falla("descansar", s.t); s.pasa(100); s.assertEqual(e(), {"motivo": "descanso", "numero": 2})
    def test_estado(s):
        s.p.conectado(); s.pasa(50); e = s.pub[-1][1]; s.assertEqual((e["contrato"], e["ocupado"], e["max_mantener_ms"], len(e["capacidades"])), (2, None, 6000, 12)); n = len(s.pub); s.pasa(1000); s.assertEqual(len(s.pub), n)


class Broker(threading.Thread):
    """MQTT 3.1.1 mínimo, solo en 127.0.0.1: retenidos, testamento y QoS 1 hacia el broker; reparte en QoS 0."""
    def __init__(s): super().__init__(daemon=True); s.s = socket.create_server(("127.0.0.1", 0)); s.puerto = s.s.getsockname()[1]; s.temas, s.ret, s.l = [], {}, threading.RLock(); s.start()
    def run(s):
        while True: threading.Thread(target=s.atiende, args=(s.s.accept()[0],), daemon=True).start()
    def reparte(s, tema, d, ret):
        with s.l:
            if ret: s.ret[tema] = d
            for q, f in s.temas:
                if f == tema or f.endswith("#") and tema.startswith(f[:-1]): s.manda(q, tema, d, 0)
    def manda(s, q, tema, d, ret):
        b = struct.pack("!H", len(tema)) + tema.encode() + d; n, l = len(b), b""
        while True:
            l += bytes([n % 128 | (128 if n > 127 else 0)]); n //= 128
            if not n: break
        try: q.sendall(bytes([0x30 | ret]) + l + b)
        except OSError: pass
    def atiende(s, q):
        f = q.makefile("rb"); final = None
        txt = lambda b, p: (b[p + 2:p + 2 + struct.unpack_from("!H", b, p)[0]], p + 2 + struct.unpack_from("!H", b, p)[0])
        try:
            while True:
                h = f.read(1)
                if not h: break
                n = k = 0
                while True:
                    x = f.read(1)[0]; n |= (x & 127) << k; k += 7
                    if x < 128: break
                b = f.read(n); c = h[0] >> 4
                if c == 1:
                    _, p = txt(b, 10)
                    if b[7] & 4: a, p = txt(b, p); d, p = txt(b, p); final = (a.decode(), d, b[7] & 32)
                    q.sendall(b"\x20\2\0\0")
                elif c == 8:
                    p, g = 2, b""
                    with s.l:
                        while p < len(b):
                            a, p = txt(b, p); p += 1; g += b"\1"; s.temas.append((q, a.decode()))
                            for t, d in s.ret.items():
                                if a.decode() == t or a.endswith(b"#") and t.startswith(a.decode()[:-1]): s.manda(q, t, d, 1)
                    q.sendall(bytes([0x90, 2 + len(g)]) + b[:2] + g)
                elif c == 3:
                    a, p = txt(b, 0)
                    if h[0] & 6: q.sendall(b"\x40\2" + b[p:p + 2]); p += 2
                    s.reparte(a.decode(), b[p:], h[0] & 1)
                elif c == 12: q.sendall(b"\xd0\0")
                elif c == 14: final = None; break
        except (OSError, IndexError): pass
        with s.l: s.temas = [x for x in s.temas if x[0] is not q]
        q.close()
        if final: s.reparte(*final)


class Completo(unittest.TestCase):
    def test_programa(s):
        import paho.mqtt.client as mqtt
        b = Broker(); vino = []; q = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2); q.on_message = lambda _, __, m: vino.append((m.topic, m.payload.decode()))
        q.connect("127.0.0.1", b.puerto); q.loop_start(); q.subscribe("t/ir/#"); q.publish("t/ir/orden", '{"id":"vieja","accion":"soltar"}', 1, True).wait_for_publish(3)
        h = subprocess.Popen([sys.executable, "-B", os.path.join(AQUI, "puente_simulado.py"), "--broker", "127.0.0.1", "--puerto", str(b.puerto), "--base", "t/ir", "--conectar-ms", "200"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
        def espera(x, seg=5):
            f = time.time() + seg
            while time.time() < f:
                if any(x(t, json.loads(d) if d[:1] in "{[" else d) for t, d in vino): return True
                time.sleep(0.02)
            return False
        try:
            s.assertTrue(espera(lambda t, d: t == "t/ir/disponible" and d == "online")); s.assertTrue(espera(lambda t, d: t == "t/ir/estado" and d["sesion"] == "lista"))
            q.publish("t/ir/orden", '{"id":"m","accion":"mantener","equipo":"T0812","tecla":"vol+","tope_ms":5000,"vence_ms":3000}', 1); s.assertTrue(espera(lambda t, d: t == "t/ir/estado" and d["ocupado"] == "manteniendo"))
            q.publish("t/ir/orden", '{"id":"x","accion":"soltar"}', 1); s.assertTrue(espera(lambda t, d: t == "t/ir/resultado" and d["id"] == "m" and d["fin"] == "soltada"))
            q.publish("t/ir/simulador", "perder 1", 1); s.assertTrue(espera(lambda t, d: t == "t/ir/estado" and d["sesion"] == "conectando" and d["ocupado"] is None))
            s.assertFalse(espera(lambda t, d: t == "t/ir/resultado" and d["id"] == "vieja", 0.3)); s.assertIn("t/ir/estado", b.ret); s.assertIn("t/ir/capturas", b.ret)
            vino.clear(); h.kill(); h.wait(); s.assertTrue(espera(lambda t, d: t == "t/ir/disponible" and d == "offline"))
        finally: h.kill(); h.wait(); h.stdin.close(); q.disconnect(); q.loop_stop()


if __name__ == "__main__": unittest.main()
