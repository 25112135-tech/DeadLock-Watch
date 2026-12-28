import time

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_static_analyze_and_invalid_syntax() -> None:
    bad_code = "def a(x,y):\n with x:\n  with y:\n   pass\ndef b(x,y):\n with y:\n  with x:\n   pass"
    res = client.post("/api/static-analyze", json={"source": bad_code})
    assert res.status_code == 200
    assert res.json()["has_risk"] is True

    err = client.post("/api/static-analyze", json={"source": "def broken(:"})
    assert err.status_code == 400


def test_banker_and_cmh_endpoints() -> None:
    b_res = client.post(
        "/api/banker/request",
        json={
            "available": [3, 3, 2],
            "max_need": [[7, 5, 3], [3, 2, 2], [9, 0, 2], [2, 2, 2], [4, 3, 3]],
            "allocation": [[0, 1, 0], [2, 0, 0], [3, 0, 2], [2, 1, 1], [0, 0, 2]],
            "pid": 1,
            "request": [1, 0, 2],
        },
    )
    assert b_res.status_code == 200
    assert b_res.json()["granted"] is True

    c_res = client.post(
        "/api/cmh/simulate",
        json={"wait_for": {"1": [2], "2": [3], "3": [1]}, "site_of": {"1": 0, "2": 1, "3": 2}, "initiator": 1},
    )
    assert c_res.status_code == 200
    assert c_res.json()["deadlock_detected"] is True


def test_live_demo_and_websocket() -> None:
    r = client.post("/api/demo/start/two_way_transfer?duration=0.6")
    assert r.status_code == 200
    time.sleep(0.2)

    with client.websocket_connect("/ws/wfg") as ws:
        data = ws.receive_json()
        assert data["has_deadlock"] is True
        assert len(data["cycle"]) == 2
        assert len(data["victim"]["victims"]) == 1

    client.post("/api/demo/reset")