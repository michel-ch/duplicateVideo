"""Run the app against a throwaway database and thumbnail folder, never the user's own."""

import os
import tempfile

# Must be set before any test imports config: settings are read once, at import.
_data_dir = tempfile.TemporaryDirectory(prefix="duplicate-video-tests-", ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_data_dir.name}/test.db"
os.environ["THUMBNAILS_DIR"] = os.path.join(_data_dir.name, "thumbnails")
