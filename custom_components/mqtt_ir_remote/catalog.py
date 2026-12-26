# SPDX-License-Identifier: GPL-3.0-or-later
"""Catálogo de códigos: qué equipos trae la biblioteca del chip, qué teclas tiene cada uno y a qué marcas sirve.

Los archivos de data/ los genera el proyecto; si falta alguno, el asistente sigue sin esa parte.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent / "data"


def _rows(name: str) -> list[dict[str, str]]:
    path = DATA / name
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as file:
        lines = (line for line in file if line.strip() and not line.startswith("#"))
        return list(csv.DictReader(lines, delimiter="\t"))


class Catalog:
    """Datos de solo lectura, cargados una vez."""

    def __init__(self) -> None:
        # nombre del contrato -> número hexadecimal
        self.names: dict[str, str] = json.loads((DATA / "contract_keys.json").read_text(encoding="utf-8"))
        self.codes: dict[str, list[str]] = {}
        for row in _rows("codes.tsv"):
            self.codes[row["codigo"]] = [k.upper() for k in row["teclas"].split()]
        self.keys = [
            {"key": r["codigo"].upper(), "name": r["nombre"], "confirmed": r["estado"] == "confirmada"}
            for r in _rows("keys.tsv")
        ]
        # marca -> letra del tipo -> códigos, primero los que confirman varias fuentes
        self.brands: dict[str, dict[str, list[str]]] = {}
        real: set[str] = set()
        for row in sorted(_rows("brands.tsv"), key=lambda r: r.get("confianza") != "varias"):
            code = row["codigo"]
            if code in self.codes:
                codes = self.brands.setdefault(row["marca"], {}).setdefault(code[0], [])
                if code not in codes:
                    codes.append(code)
                if not (row.get("fuentes") == "insignia" and row.get("tipo") in ("cable", "otros")):
                    real.add(row["marca"])
        # Operadores de cable que solo trae una lista: aparecen al buscarlos, no en la lista general
        self.operators = sorted(set(self.brands) - real)

    def has_key(self, code: str, key: str) -> bool:
        """Si el código trae esa tecla. De un código que no está en el catálogo no se afirma nada."""
        if len(code) == 4:  # escrito en hexadecimal: no se busca
            return False
        number = self.names.get(key, key).upper()
        return number in self.codes.get(code, ())

    def as_dict(self) -> dict[str, Any]:
        return {"names": self.names, "codes": self.codes, "keys": self.keys, "brands": self.brands, "operators": self.operators}
