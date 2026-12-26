#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copia a la integración los datos que genera el proyecto: teclas del contrato, códigos del chip, nombres de tecla y marcas.
Uso: actualizar_datos.py [CARPETA], la del repo del puente. Sin ella, busca en el mismo repo y luego en ../ir-blaster-unlocked."""
import json
import pathlib
import re
import shutil
import sys

AQUI = pathlib.Path(__file__).resolve().parent
GEAR4 = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else AQUI.parents[1]
if not (GEAR4 / "equipos-de-fabrica.tsv").exists():
    GEAR4 = AQUI.parent / "ir-blaster-unlocked"
if not (GEAR4 / "equipos-de-fabrica.tsv").exists():
    sys.exit("No encuentro el repo ir-blaster-unlocked. Clónalo al lado de este o pasa su ruta.")
DATOS = AQUI / "custom_components" / "mqtt_ir_remote" / "data"

teclas = dict(re.findall(r'\{"([^"]+)", 0x([0-9A-Fa-f]{2})\}', (GEAR4 / "impl/esp32/main/contrato.c").read_text()))
assert len(teclas) > 20, "cambió el formato de contrato.c"
(DATOS / "contract_keys.json").write_text(json.dumps({k: v.upper() for k, v in teclas.items()}, ensure_ascii=False, indent=0))



def codigo(texto):
    """«R/M1295» son dos letras para el mismo código; el contrato escribe R. Lo que no se puede escribir en el contrato se descarta."""
    texto = texto.replace("R/M", "R")
    return texto if re.fullmatch(r"[TCNSVYRMADH][0-9]{4}", texto) else None


filas = [f.split("\t") for f in (GEAR4 / "equipos-de-fabrica.tsv").read_text().splitlines()][1:]
filas = [(codigo(f[1]), f[2]) for f in filas if len(f) >= 3 and f[2].strip()]
omitidas = sum(c is None for c, _ in filas)
(DATOS / "codes.tsv").write_text("codigo\tteclas\n" + "".join(f"{c}\t{t}\n" for c, t in filas if c))
print(len(teclas), "teclas del contrato;", len(filas) - omitidas, "códigos;", omitidas, "que no se pueden escribir en el contrato")

for origen, destino, columnas in (("teclas.tsv", "keys.tsv", {"codigo", "nombre", "estado"}), ("marcas.tsv", "brands.tsv", {"marca", "codigo"})):
    if not (GEAR4 / origen).exists():
        print("falta", origen)
        continue
    cabeza = next(l for l in (GEAR4 / origen).read_text().splitlines() if not l.startswith("#")).split("\t")
    assert columnas <= set(cabeza), f"{origen}: columnas {cabeza}"
    if origen == "marcas.tsv":
        lineas = (GEAR4 / origen).read_text().splitlines()
        i = cabeza.index("codigo")
        campos = [l.split("\t") for l in lineas if l and not l.startswith("#")][1:]
        campos = [f[:i] + [codigo(f[i])] + f[i + 1:] for f in campos if codigo(f[i])]
        (DATOS / destino).write_text("\t".join(cabeza) + "\n" + "".join("\t".join(f) + "\n" for f in campos))
    else:
        shutil.copy(GEAR4 / origen, DATOS / destino)
    print(origen, "copiado")
