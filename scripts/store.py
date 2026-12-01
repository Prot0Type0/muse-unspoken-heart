"""Cross-platform SQLite persistence with file locking for muse-unspoken-heart."""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from engine import initial, tick, transition, wrap

DEFAULT_SCOPE = "global"


def default_db_path() -> Path:
    """Resolve persistent SQLite path outside the git skill folder so git pull never conflicts."""
    override = os.environ.get("UNSPOKEN_HEART_DB")
    if override:
        return Path(override).expanduser()
    workspace_dir = Path.home() / "workspace"
    if workspace_dir.is_dir():
        return workspace_dir / "unspoken-heart" / "affect.sqlite3"
    return Path.home() / ".local" / "share" / "unspoken-heart" / "affect.sqlite3"


@contextlib.contextmanager
def file_lock(lock_path: Path, timeout_sec: float = 5.0):
    """Cross-process file lock (POSIX fcntl on Linux/macOS VM, msvcrt on Windows)."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        deadline = time.monotonic() + timeout_sec
        if os.name == "nt":
            import msvcrt

            while True:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise TimeoutError("muse-unspoken-heart lock busy")
                    time.sleep(0.025)
            try:
                yield
            finally:
                handle.seek(0)
                with contextlib.suppress(OSError):
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            while True:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise TimeoutError("muse-unspoken-heart lock busy")
                    time.sleep(0.025)
            try:
                yield
            finally:
                with contextlib.suppress(OSError):
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class AffectStore:
    """Lightweight SQLite store for Muse cross-session affect/desire persistence."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path).expanduser() if path is not None else default_db_path()
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), timeout=5.0)
        self.db.row_factory = sqlite3.Row
        if str(self.path) != ":memory:":
            with contextlib.suppress(sqlite3.Error):
                self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA busy_timeout=5000")
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS affect_state (
            scope_id TEXT PRIMARY KEY,
            snapshot TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL)"""
        )
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS affect_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope_id TEXT NOT NULL,
            event TEXT NOT NULL,
            snapshot TEXT NOT NULL,
            created_at TEXT NOT NULL)"""
        )
        self.db.commit()

    @staticmethod
    def _now() -> tuple[str, float]:
        stamp = datetime.now(timezone.utc)
        return stamp.isoformat(), stamp.timestamp() * 1000

    def get(self, scope_id: str = DEFAULT_SCOPE) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT snapshot FROM affect_state WHERE scope_id=?",
            (scope_id,),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def peek(
        self,
        scope_id: str = DEFAULT_SCOPE,
        *,
        now_ms: float | None = None,
        lang: str | None = None,
    ) -> dict[str, Any]:
        """Read current state with passive time decay applied (no write, no turn consumed)."""
        when, current_ms = self._now()
        current_ms = current_ms if now_ms is None else now_ms
        existing = self.get(scope_id)
        base_lang = lang or (existing["affect"].get("lastLang", "ja") if existing else "ja")
        state = tick(existing["affect"], current_ms) if existing else initial(current_ms, lang=base_lang)
        return wrap(state, when, lang=lang or state.get("lastLang", "ja"))

    def apply(
        self,
        event: dict[str, str] | None,
        *,
        scope_id: str = DEFAULT_SCOPE,
        interaction: bool = True,
        now_ms: float | None = None,
        lang: str | None = None,
    ) -> dict[str, Any]:
        """Apply time decay, turn relaxation (if interaction=True), and optional event."""
        when, current_ms = self._now()
        current_ms = current_ms if now_ms is None else now_ms
        existing = self.get(scope_id)
        init_lang = lang or (existing["affect"].get("lastLang", "ja") if existing else "ja")
        prev_state = existing["affect"] if existing else initial(current_ms, lang=init_lang)
        next_state = transition(
            prev_state,
            event,
            current_ms,
            interaction=interaction,
            lang=lang,
        )
        snapshot = wrap(next_state, when, lang=lang or next_state.get("lastLang", "ja"))
        raw = json.dumps(snapshot, ensure_ascii=False)
        self.db.execute(
            """INSERT INTO affect_state(scope_id, snapshot, revision, updated_at)
            VALUES(?, ?, 0, ?)
            ON CONFLICT(scope_id) DO UPDATE SET
              snapshot=excluded.snapshot,
              revision=affect_state.revision+1,
              updated_at=excluded.updated_at""",
            (scope_id, raw, when),
        )
        if event:
            self.db.execute(
                "INSERT INTO affect_events(scope_id, event, snapshot, created_at) VALUES(?, ?, ?, ?)",
                (scope_id, json.dumps(event, ensure_ascii=False), raw, when),
            )
        self.db.commit()
        return snapshot

    def reset(self, *, scope_id: str = DEFAULT_SCOPE, lang: str = "ja") -> dict[str, Any]:
        when, current_ms = self._now()
        snapshot = wrap(initial(current_ms, lang=lang), when, lang=lang)
        raw = json.dumps(snapshot, ensure_ascii=False)
        self.db.execute(
            """INSERT INTO affect_state(scope_id, snapshot, revision, updated_at)
            VALUES(?, ?, 0, ?)
            ON CONFLICT(scope_id) DO UPDATE SET
              snapshot=excluded.snapshot,
              revision=affect_state.revision+1,
              updated_at=excluded.updated_at""",
            (scope_id, raw, when),
        )
        self.db.commit()
        return snapshot

    def recent_events(self, *, limit: int = 10, scope_id: str = DEFAULT_SCOPE) -> list[dict[str, Any]]:
        rows = self.db.execute(
            """SELECT id, event, snapshot, created_at
            FROM affect_events WHERE scope_id=? ORDER BY id DESC LIMIT ?""",
            (scope_id, limit),
        ).fetchall()
        out: list[dict[str, Any]] = []
        for row in rows:
            snap = json.loads(row["snapshot"])
            st = snap.get("affect", {})
            out.append(
                {
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "event": json.loads(row["event"]),
                    "mood": st.get("mood"),
                    "mood_tag_ja": snap.get("mood_tag_ja"),
                    "mood_tag_zh": snap.get("mood_tag_zh"),
                    "intensity": round(float(st.get("moodIntensity", 0)), 1),
                    "desire": round(float(st.get("desire", 0)), 1),
                    "restraint": round(float(st.get("restraint", 0)), 1),
                }
            )
        return out

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> "AffectStore":
        return self

    def __exit__(self, *_args: Any) -> None:
        self.close()
