"""The encrypted engine must not use SQLAlchemy's SingletonThreadPool.

It closes connections that other threads are still using, which crashed
mypa-api with a segfault inside sqlcipher3 (12 times in December 2026).
"""
import sqlite3
import sys
import threading

from sqlalchemy import text
from sqlalchemy.pool import QueuePool

from mypa import db, settings as settings_mod


def _encrypted_engine(monkeypatch, tmp_path):
    # sqlcipher3 has no Windows wheel; sqlite3 has the same API and ignores
    # the cipher PRAGMAs, so the production branch runs on any platform.
    monkeypatch.setitem(sys.modules, "sqlcipher3", sqlite3)
    monkeypatch.setenv("TEST_NO_ENCRYPTION", "false")
    monkeypatch.setenv("SQLCIPHER_KEY", "test-key")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "pool.db"))
    settings_mod._settings = None
    return db._build_engine()


def test_encrypted_engine_uses_queue_pool(monkeypatch, tmp_path):
    engine = _encrypted_engine(monkeypatch, tmp_path)
    try:
        assert isinstance(engine.pool, QueuePool)
    finally:
        engine.dispose()


def test_connection_survives_many_other_threads(monkeypatch, tmp_path):
    engine = _encrypted_engine(monkeypatch, tmp_path)
    try:
        with engine.connect() as held:
            def use_db():
                with engine.connect() as conn:
                    conn.execute(text("SELECT 1"))

            for _ in range(20):
                t = threading.Thread(target=use_db)
                t.start()
                t.join()
            assert held.execute(text("SELECT 1")).scalar() == 1
    finally:
        engine.dispose()


def test_checkout_never_waits_for_a_free_connection(monkeypatch, tmp_path):
    # The auth middleware opens a session on the event loop. If the pool had a
    # cap, that checkout would block the loop that must run for others to finish.
    engine = _encrypted_engine(monkeypatch, tmp_path)
    monkeypatch.setattr(engine.pool, "_timeout", 0.1)
    held = []
    try:
        for _ in range(60):
            held.append(engine.connect())
    finally:
        for conn in held:
            conn.close()
        engine.dispose()
