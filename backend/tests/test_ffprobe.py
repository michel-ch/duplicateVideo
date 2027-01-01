"""Scans must work with the ffprobe of the Docker image (4.4) and with recent versions."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app
from services import error_log
from services.hasher import _get_video_info
from services.metadata import _extract_metadata_sync

# 2 seconds of 64x36 H.264 whose metadata asks the player to rotate it by 90 degrees.
ROTATED_VIDEO = Path(__file__).parent / "data" / "rotated_90.mp4"


@pytest.fixture(params=["installed", "4.4"])
def ffprobe_version(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    """Run the test with the installed ffprobe, then with one that refuses what ffprobe 4.4 refuses."""
    real_run = subprocess.run

    def run_as_ffprobe_4_4(cmd, **kwargs):
        # 4.4 knows the section stream_side_data_list, but not the name stream_side_data.
        if any(re.search(r"\bstream_side_data\b", arg) for arg in cmd):
            return subprocess.CompletedProcess(cmd, 1, b"", b"No match for section 'stream_side_data'")
        return real_run(cmd, **kwargs)

    if request.param == "4.4":
        monkeypatch.setattr(subprocess, "run", run_as_ffprobe_4_4)
    return request.param


def test_metadata_includes_the_rotation(ffprobe_version: str):
    metadata = _extract_metadata_sync(str(ROTATED_VIDEO))
    assert "error" not in metadata
    assert (metadata["width"], metadata["height"], metadata["rotation"]) == (64, 36, 90)


def test_hasher_probe_includes_the_rotation(ffprobe_version: str):
    info = _get_video_info(str(ROTATED_VIDEO))
    assert (info["width"], info["height"], info["rotation"]) == (64, 36, 90)


def test_scan_groups_a_video_and_its_copy(ffprobe_version: str, tmp_path: Path):
    shutil.copy(ROTATED_VIDEO, tmp_path / "video.mp4")
    shutil.copy(ROTATED_VIDEO, tmp_path / "copy.mp4")

    with TestClient(app, base_url="http://localhost:9000") as client:
        # The test client returns once the scan, a background task of this request, is over.
        scan_id = client.post("/api/scan", json={"path": str(tmp_path)}).json()["id"]
        scan = client.get(f"/api/scan/{scan_id}/status").json()
        # The other tests share this database and expect no scan in it.
        client.delete(f"/api/scan/{scan_id}")
        error_log.unregister(scan_id)

    assert (scan["status"], scan["duplicate_groups_found"]) == ("completed", 1)
