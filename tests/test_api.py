"""API response formats, validation, CSV export, monitoring controls, simulator."""
import csv
import io

from services.traffic_service import TrafficSimulator
from database import database as db


# ---------------------------------------------------------------- health
def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.get_json()
    assert body["status"] == "ok" and body["demo_mode"] is True
    assert body["application"] == "LiveNet"


# ------------------------------------------------------------- dashboard
def test_dashboard_empty(client):
    r = client.get("/api/dashboard")
    assert r.status_code == 200
    body = r.get_json()
    assert body["stats"]["count"] == 0 and body["stats"]["mean"] is None
    assert body["latest"] is None and body["series"] == []


def test_dashboard_with_data(seeded):
    body = seeded.test_client().get("/api/dashboard").get_json()
    s = body["stats"]
    assert s["count"] == 5
    assert s["mean"] == 67.1            # (20+40+95.5+60+120)/5
    assert s["max"] == 120.0 and s["min"] == 20.0
    assert s["high_count"] == 2          # 95.5 and 120 are above 80
    assert s["peak_time"] == "2026-10-24T10:00:08Z"
    assert body["latest"]["traffic_mbps"] == 120.0


def test_dashboard_range_and_bad_range(seeded):
    c = seeded.test_client()
    body = c.get("/api/dashboard?start=2026-10-24T10:00:04Z&end=2026-10-24T10:00:08Z").get_json()
    assert body["scope"] == "range" and body["stats"]["count"] == 3
    assert c.get("/api/dashboard?start=nonsense").status_code == 400
    assert c.get("/api/dashboard?start=2026-10-25T00:00:00Z&end=2026-10-24T00:00:00Z").status_code == 400


# --------------------------------------------------------------- traffic
def test_traffic_empty(client):
    body = client.get("/api/traffic").get_json()
    assert body["reading"] is None and "No readings yet" in body["message"]


def test_traffic_latest_does_not_create(seeded):
    path = seeded.config["DATABASE_PATH"]
    before = db.count_readings(path)
    c = seeded.test_client()
    for _ in range(3):
        r = c.get("/api/traffic")
        assert r.status_code == 200 and r.get_json()["reading"]["traffic_mbps"] == 120.0
    assert db.count_readings(path) == before        # refreshing never makes data


# --------------------------------------------------------------- history
def test_history_format_and_pagination(seeded):
    c = seeded.test_client()
    body = c.get("/api/history?per_page=2&page=2").get_json()
    assert set(body) >= {"items", "page", "per_page", "total", "pages"}
    assert body["total"] == 5 and body["pages"] == 3 and len(body["items"]) == 2
    assert set(body["items"][0]) == {"id", "timestamp", "traffic_mbps", "status", "simulated"}


def test_history_filters(seeded):
    c = seeded.test_client()
    assert c.get("/api/history?status=High%20Traffic").get_json()["total"] == 2
    assert c.get("/api/history?status=normal").get_json()["total"] == 3
    assert c.get("/api/history?search=95").get_json()["total"] == 1
    assert c.get("/api/history?start=2026-10-24T10:00:06Z").get_json()["total"] == 2


def test_history_invalid_input(client):
    for query in ["page=0", "page=abc", "per_page=1000", "status=attack",
                  "sort=name;DROP", "start=yesterday", "search=" + "x" * 80]:
        r = client.get("/api/history?" + query)
        assert r.status_code == 400, query
        assert "error" in r.get_json()


# ---------------------------------------------------------------- export
def test_csv_export(seeded):
    r = seeded.test_client().get("/api/export")
    assert r.status_code == 200
    assert r.mimetype == "text/csv"
    assert "attachment" in r.headers["Content-Disposition"]
    rows = list(csv.reader(io.StringIO(r.get_data(as_text=True))))
    assert rows[0] == ["id", "timestamp_utc", "traffic_mbps", "status", "simulated"]
    assert len(rows) == 6                        # header + 5 readings
    assert rows[1][2] == "20.0" and rows[1][4] == "yes"


def test_csv_export_filtered_and_invalid(seeded):
    c = seeded.test_client()
    rows = list(csv.reader(io.StringIO(c.get("/api/export?status=High%20Traffic").get_data(as_text=True))))
    assert len(rows) == 3
    assert c.get("/api/export?status=bogus").status_code == 400


def test_csv_export_empty(client):
    rows = list(csv.reader(io.StringIO(client.get("/api/export").get_data(as_text=True))))
    assert len(rows) == 1                        # header only


# -------------------------------------------------------------- settings
def test_get_and_update_threshold(client):
    assert client.get("/api/settings").get_json()["threshold"] == 80.0
    r = client.put("/api/settings", json={"threshold": 65})
    assert r.status_code == 200 and r.get_json()["threshold"] == 65.0
    assert client.get("/api/settings").get_json()["threshold"] == 65.0


def test_invalid_threshold_rejected(client):
    for payload in [{"threshold": "abc"}, {"threshold": -1}, {"threshold": 0}, {"threshold": 99999},
                    {"threshold": None}, {"threshold": True}, {}, {"other": 5}]:
        r = client.put("/api/settings", json=payload)
        assert r.status_code == 400, payload
        assert "error" in r.get_json()
    assert client.put("/api/settings", data="not json").status_code == 400
    assert client.put("/api/settings", json=[1, 2]).status_code == 400
    assert client.get("/api/settings").get_json()["threshold"] == 80.0   # unchanged


def test_admin_token_enforced(app):
    app.config["ADMIN_TOKEN"] = "s3cret"
    c = app.test_client()
    assert c.put("/api/settings", json={"threshold": 70}).status_code == 403
    assert c.put("/api/settings", json={"threshold": 70}, headers={"X-Admin-Token": "wrong"}).status_code == 403
    assert c.put("/api/settings", json={"threshold": 70}, headers={"X-Admin-Token": "s3cret"}).status_code == 200
    assert c.post("/api/monitor/pause").status_code == 403


def test_remote_clients_blocked_without_token(app):
    c = app.test_client()
    r = c.put("/api/settings", json={"threshold": 70}, environ_overrides={"REMOTE_ADDR": "10.0.0.5"})
    assert r.status_code == 403


# ------------------------------------------------------------ monitoring
def test_monitor_start_pause(client):
    assert client.get("/api/monitor").get_json()["monitoring"] is False
    assert client.post("/api/monitor/start").get_json()["monitoring"] is True
    assert client.get("/api/monitor").get_json()["monitoring"] is True
    assert client.post("/api/monitor/pause").get_json()["monitoring"] is False


def test_unknown_api_route_returns_json_404(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and "error" in r.get_json()


def test_pages_render(client):
    for path in ["/", "/history", "/reports", "/settings"]:
        r = client.get(path)
        assert r.status_code == 200 and b"LiveNet" in r.data


# ------------------------------------------------------------- simulator
def test_simulator_tick_stores_labeled_reading(db_path):
    sim = TrafficSimulator(db_path, seed=1)
    reading = sim.tick()
    assert reading["simulated"] is True
    assert reading["status"] in ("Normal", "High Traffic")
    assert db.count_readings(db_path) == 1


def test_simulator_values_and_spikes(db_path):
    sim = TrafficSimulator(db_path, seed=7, spike_probability=1.0)
    values = [sim.generate_value() for _ in range(50)]
    assert all(v >= 1.0 for v in values)
    assert max(values) > 80                        # spikes push past the default threshold
    calm = TrafficSimulator(db_path, seed=7, spike_probability=0.0)
    assert max(calm.generate_value() for _ in range(200)) < 80


def test_simulator_is_repeatable_with_seed(db_path):
    a = TrafficSimulator(db_path, seed=3)
    b = TrafficSimulator(db_path, seed=3)
    assert [a.generate_value() for _ in range(10)] == [b.generate_value() for _ in range(10)]


def test_simulator_thread_pauses_and_resumes(db_path):
    import time
    sim = TrafficSimulator(db_path, interval=0.05, seed=1)
    sim.start_thread()
    try:
        time.sleep(0.3)
        assert db.count_readings(db_path) == 0        # not monitoring -> nothing stored
        sim.start_monitoring()
        time.sleep(0.4)
        n = db.count_readings(db_path)
        assert n >= 3
        sim.pause_monitoring()
        time.sleep(0.15)
        n_paused = db.count_readings(db_path)
        time.sleep(0.3)
        assert db.count_readings(db_path) == n_paused  # paused -> no growth
    finally:
        sim.shutdown()
