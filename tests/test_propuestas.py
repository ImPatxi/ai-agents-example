import pytest

from staff_agent.propuestas import ErrorAprobacion, EstadoPropuesta, RegistroPropuestas


@pytest.fixture
def registro(tmp_path):
    return RegistroPropuestas(f"sqlite:///{(tmp_path / 'agente.db').as_posix()}")


def _nueva(registro, thread="t1"):
    return registro.crear(thread, "reembolso", "ABCD1234", 5000, "caída del servidor", "ana")


def test_crear_y_pendientes(registro):
    p = _nueva(registro)
    assert p["estado"] == EstadoPropuesta.PENDIENTE and p["aprobaciones"] == []
    assert registro.pendiente_de("t1")["id"] == p["id"]
    assert [x["id"] for x in registro.pendientes()] == [p["id"]]
    assert registro.obtener(p["id"])["importe"] == 5000


def test_dos_aprobaciones_distintas_aprueban(registro):
    p = _nueva(registro)
    assert registro.aprobar(p["id"], "luis", "ok")["estado"] == EstadoPropuesta.PENDIENTE
    final = registro.aprobar(p["id"], "marta", "")
    assert final["estado"] == EstadoPropuesta.APROBADA
    assert [a["revisor"] for a in final["aprobaciones"]] == ["luis", "marta"]
    assert registro.pendiente_de("t1") is None and registro.pendientes() == []


def test_mismo_revisor_error(registro):
    p = _nueva(registro)
    registro.aprobar(p["id"], "luis", "")
    with pytest.raises(ErrorAprobacion) as e:
        registro.aprobar(p["id"], "luis", "")
    assert e.value.codigo == "mismo_revisor"


def test_solicitante_error(registro):
    p = _nueva(registro)
    with pytest.raises(ErrorAprobacion) as e:
        registro.aprobar(p["id"], "ana", "")
    assert e.value.codigo == "solicitante"


def test_rechazar_resuelve(registro):
    p = _nueva(registro)
    registro.aprobar(p["id"], "luis", "")
    assert registro.rechazar(p["id"], "marta", "sin pruebas")["estado"] == EstadoPropuesta.RECHAZADA


def test_operar_resuelta_error(registro):
    p = _nueva(registro)
    registro.rechazar(p["id"], "luis", "")
    with pytest.raises(ErrorAprobacion) as e:
        registro.aprobar(p["id"], "marta", "")
    assert e.value.codigo == "resuelta"
    with pytest.raises(ErrorAprobacion) as e:
        registro.aprobar("no-existe", "marta", "")
    assert e.value.codigo == "no_encontrada"


def test_decision_concurrente_no_se_pierde(registro):
    """Dos revisores leen la misma versión; el segundo en escribir recibe conflicto en vez de pisar al primero."""
    p = _nueva(registro)
    leida_por_marta = registro.obtener(p["id"])
    registro.aprobar(p["id"], "luis", "")
    with pytest.raises(ErrorAprobacion) as e:
        registro._aplicar(leida_por_marta, "marta", "", aprobado=True)
    assert e.value.codigo == "conflicto"
    assert [a["revisor"] for a in registro.obtener(p["id"])["aprobaciones"]] == ["luis"]


def test_revisor_sin_distinguir_mayusculas(registro):
    p = _nueva(registro)
    registro.aprobar(p["id"], "luis", "")
    with pytest.raises(ErrorAprobacion):
        registro.aprobar(p["id"], "Luis", "")


def test_similar_reciente(registro):
    p = _nueva(registro)
    assert registro.similar("ABCD1234", 5000)["id"] == p["id"]
    assert registro.similar("ABCD1234", 4000) is None
