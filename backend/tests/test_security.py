"""The app has no login: these tests make sure only its own pages can use it."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from config import settings
from main import app
from security import allowed_hosts, resolve_inside
from services.file_manager import is_protected_path

APP_URL = "http://localhost:9000"
VITE_ORIGIN = "http://localhost:3000"
FOREIGN_ORIGIN = "https://evil.example"


@pytest.fixture(scope="module")
def client():
    with TestClient(app, base_url=APP_URL) as test_client:
        yield test_client


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    (tmp_path / "secret.txt").write_text("secret")
    (tmp_path / "dist-old").mkdir()
    (tmp_path / "dist-old" / "index.html").write_text("old")
    root = tmp_path / "dist"
    root.mkdir()
    (root / "logo.svg").write_text("logo")
    return root


# ---- Files served from the frontend build ----

def test_serves_a_file_inside_the_build(dist: Path):
    assert resolve_inside(dist, "logo.svg") == dist / "logo.svg"


@pytest.mark.parametrize("path", ["../secret.txt", "a/../../secret.txt", "../dist-old/index.html", "//etc/passwd", "missing", "", "\0"])
def test_refuses_a_file_outside_the_build_or_missing(dist: Path, path: str):
    assert resolve_inside(dist, path) is None


def test_refuses_an_absolute_path(dist: Path):
    assert resolve_inside(dist, str(dist.parent / "secret.txt")) is None


# ---- Requests sent by other websites ----

@pytest.mark.parametrize("origin", [FOREIGN_ORIGIN, "null", "http://[", "http://localhost:8000", f"{APP_URL}.evil.example"])
def test_refuses_a_deletion_requested_by_another_website(client: TestClient, origin: str):
    response = client.post("/api/delete", content='{"file_ids": [1]}', headers={"Origin": origin})
    assert response.status_code == 403


@pytest.mark.parametrize("headers", [{"Origin": APP_URL}, {"Origin": VITE_ORIGIN}, {}])
def test_accepts_a_deletion_requested_by_the_app_or_a_script(client: TestClient, headers: dict):
    response = client.post("/api/delete", json={"file_ids": []}, headers=headers)
    assert response.status_code == 200


def test_every_state_changing_route_refuses_another_website(client: TestClient):
    paths = client.get("/openapi.json").json()["paths"]
    changing = [(method, path) for path, methods in paths.items() for method in methods if method != "get"]
    assert changing
    for method, path in changing:
        response = client.request(method, path.replace("{", "").replace("}", ""), headers={"Origin": FOREIGN_ORIGIN})
        assert response.status_code == 403, f"{method} {path}"


def test_refuses_an_image_tag_pointing_at_the_api(client: TestClient):
    response = client.get("/api/browse", params={"path": "/"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 403


def test_a_link_from_another_website_can_open_the_app(client: TestClient):
    assert client.get("/", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200


# ---- Host names ----

def test_refuses_an_unknown_host_name(client: TestClient):
    assert client.get("/api/stats", headers={"Host": "evil.example"}).status_code == 400


def test_answers_to_the_host_of_an_allowed_origin():
    assert "videos.example.com" in allowed_hosts(["https://videos.example.com"])


# ---- WebSocket ----

def test_websocket_refuses_another_website(client: TestClient):
    headers = {"Origin": FOREIGN_ORIGIN, "Host": "localhost:9000"}
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/scan/1/ws", headers=headers):
        pass


def test_websocket_accepts_the_app(client: TestClient):
    with client.websocket_connect("/api/scan/1/ws", headers={"Origin": APP_URL, "Host": "localhost:9000"}) as websocket:
        websocket.send_text("ping")
        assert websocket.receive_json() == {"type": "pong"}


# ---- Protected folders ----

def test_protects_the_folder_but_not_one_with_a_longer_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "PROTECTED_PATHS", [str(tmp_path / "videos")])
    assert is_protected_path(str(tmp_path / "videos" / "a.mp4"))
    assert not is_protected_path(str(tmp_path / "videos2" / "a.mp4"))
