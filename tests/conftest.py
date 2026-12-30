import os
import tempfile

# Loaded before any test imports app.main: keep test logs and files out of the real storage/
os.environ["LOG_DIR"] = tempfile.mkdtemp(prefix="test-logs-")
os.environ["STORAGE_DRIVER"] = "local"
os.environ["STORAGE_LOCAL_DIR"] = tempfile.mkdtemp(prefix="test-storage-")
