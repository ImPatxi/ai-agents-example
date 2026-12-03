from game_mcp.redact import REDACTADO, redact


def test_redact_claves_y_texto():
    r = redact({"ip": "1.2.3.4", "nota": "ip 10.0.0.1 license:abc123 discord:99 steam:11ff"})
    assert "ip" not in r
    assert "10.0.0.1" not in r["nota"]
    assert "license:abc123" not in r["nota"]
    assert "discord:99" not in r["nota"]
    assert "steam:11ff" not in r["nota"]
    assert REDACTADO in r["nota"]


def test_redact_recursivo_y_tipos():
    r = redact([{"a": [{"fivem": "x", "b": 3}]}, 5, None])
    assert r == [{"a": [{"b": 3}]}, 5, None]
