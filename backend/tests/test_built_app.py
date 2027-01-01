"""The app as it runs in production, where it also serves the frontend build."""

import importlib.util
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main

PAGE = "<!doctype html><title>Duplicate Video Detector</title>"


@pytest.fixture
def client(tmp_path: Path):
    """Load a copy of main.py that finds a frontend build next to it, whether or not the real one is built."""
    dist = tmp_path / "frontend" / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(PAGE)
    (tmp_path / "backend").mkdir()
    main_copy = shutil.copy(main.__file__, tmp_path / "backend" / "main.py")

    spec = importlib.util.spec_from_file_location("built_main", main_copy)
    built_main = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(built_main)
    with TestClient(built_main.app, base_url="http://localhost:9000") as test_client:
        yield test_client


def test_gpu_status_is_json_and_not_the_page(client: TestClient):
    response = client.get("/api/gpu-status")
    assert response.headers["content-type"] == "application/json"
    assert "gpu_available" in response.json()


def test_a_page_of_the_app_still_opens_from_its_address(client: TestClient):
    assert client.get("/duplicates").text == PAGE
