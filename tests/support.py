import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
import app as workspace

@contextmanager
def temporary_workspace():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        files = root / 'images'
        files.mkdir()
        @contextmanager
        def db():
            conn = sqlite3.connect(root / 'test.sqlite3')
            conn.row_factory = sqlite3.Row
            try:
                with conn:
                    yield conn
            finally:
                conn.close()
        with db() as c:
            c.executescript('CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT); CREATE TABLE items (id TEXT PRIMARY KEY, value TEXT); CREATE TABLE tasks (id TEXT PRIMARY KEY, value TEXT); CREATE TABLE example_scans (id TEXT PRIMARY KEY, value TEXT); CREATE TABLE example_products (scan_id TEXT, product_id INTEGER, value TEXT, PRIMARY KEY(scan_id, product_id));')
        with patch.object(workspace, 'db', db), patch.object(workspace, 'FILES', files):
            yield workspace
