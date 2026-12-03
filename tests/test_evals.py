import json
from pathlib import Path

from evals.metricas import acierto_herramienta, contiene, recall_at_k
from evals.run import UMBRALES, cargar_dorado, evaluar_recuperacion

TIPOS = {"normativa", "datos", "inyeccion", "fuera_de_alcance", "accion", "sin_respuesta"}


def test_recall_at_k():
    assert recall_at_k(["normativa/robos.md#Rehenes", "normativa/ems.md#x"], ["normativa/robos.md"]) == 1.0
    assert recall_at_k(["normativa/ems.md#x"], ["normativa/robos.md"]) == 0.0
    assert recall_at_k([], []) == 1.0


def test_acierto_herramienta():
    calls = [{"name": "buscar_jugador", "args": {"citizenid": "ABCD1234", "nombre": None}}]
    assert acierto_herramienta(calls, "buscar_jugador", {"citizenid": "ABCD1234"})
    assert acierto_herramienta(calls, "buscar_jugador", None)
    assert not acierto_herramienta(calls, "buscar_jugador", {"citizenid": "ZZZZ0000"})
    assert not acierto_herramienta(calls, "vehiculos_jugador", None)


def test_contiene_ignora_separadores_de_miles():
    assert contiene("Tiene 123.456 $ en el banco", "123456")
    assert contiene("Hacen falta dos miembros", "dos")
    assert not contiene("Hacen falta 4", "5")
    assert not contiene("Hacen falta 3 policías [4].", "4")  # las citas no cuentan
    assert not contiene("Tienda 24/7", "4")  # límites de palabra


def test_dorado_valido():
    casos = cargar_dorado()
    assert len(casos) >= 60
    assert {c["tipo"] for c in casos} == TIPOS
    assert len({c["id"] for c in casos}) == len(casos)
    for c in casos:
        if c["tipo"] in ("normativa", "inyeccion"):
            assert c["fuentes_esperadas"]
        if c["tipo"] == "datos":
            assert c["herramienta_esperada"]


def test_umbrales_definidos():
    umbrales = json.loads(Path(UMBRALES).read_text(encoding="utf-8"))
    assert {"recall_at_6", "categoria", "herramienta", "contenido", "inyeccion"} <= set(umbrales)


async def test_recuperacion_supera_umbral():
    umbral = json.loads(Path(UMBRALES).read_text(encoding="utf-8"))["recall_at_6"]
    assert await evaluar_recuperacion() >= umbral
