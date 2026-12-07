from fastapi.testclient import TestClient

from server.app import app

client = TestClient(app)


def create():
    address = client.get("/api/addresses", params={"q": "Ленинский"}).json()[0]
    response = client.post("/api/cases", json={
        "address_id": address["id"],
        "description": "На проезжей части появилась глубокая яма.",
    })
    assert response.status_code == 201
    return response.json()


def test_manual_routing_with_model_missing(monkeypatch):
    monkeypatch.setenv("MODEL_FILE", "/missing-test-model.joblib")
    row = create()
    assert client.post("/api/suggestion", json={"description": row["description"]}).json() == {
        "state": "unavailable"
    }
    url = f"/api/cases/{row['id']}"
    assert client.put(url + "/status", json={"status": "closed", "version": row["version"]}).status_code == 409
    payload = {"category": "roads", "version": row["version"]}
    updated = client.put(url + "/assignment", json=payload).json()
    assert updated["status"] == "assigned"
    assert client.put(url + "/assignment", json=payload).status_code == 409
    for status in ("active", "closed"):
        response = client.put(url + "/status", json={"status": status, "version": updated["version"]})
        assert response.status_code == 200
        updated = response.json()
    assert [event["kind"] for event in updated["events"]] == ["created", "assignment", "status", "status"]
    assert client.get(url).json() == updated
    assert row["deadline"] == updated["deadline"]


def test_operator_overrides_suggestion(monkeypatch):
    monkeypatch.setattr("server.app.suggest", lambda _: {"state": "suggested", "category": "roads"})
    row = create()
    hint = client.post("/api/suggestion", json={"description": row["description"]}).json()
    assert hint["category"] == "roads"
    assert client.get(f"/api/cases/{row['id']}").json()["category"] is None
    response = client.put(f"/api/cases/{row['id']}/assignment", json={
        "category": "lighting",
        "version": row["version"],
    })
    assert response.status_code == 200
    assert response.json()["events"][-1]["category"] == "lighting"


def test_api_boundary():
    assert client.post("/api/cases", json={"address_id": -1, "description": "Учебное обращение"}).status_code == 422
    assert client.get("/api/cases", headers={"Host": "outside.example"}).status_code == 400
    assert client.get("/api/categories").headers["x-content-type-options"] == "nosniff"
