"""SQLite storage with backward-compatible schema migration.

The original v1 database is preserved.  New columns are added in-place with
ALTER TABLE, and old category/relevance values are copied to ``legacy_*``
columns before a one-time local re-classification.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import aiosqlite

SCHEMA_VERSION = 3

CHANNEL_COLUMNS: dict[str, str] = {
    "relevance_score": "INTEGER NOT NULL DEFAULT 0",
    "content": "TEXT",
    "last_post_at": "TEXT",
    "posts_count": "INTEGER NOT NULL DEFAULT 0",
    "relevance_reason": "TEXT",
    "classification_json": "TEXT",
    "updated_at": "TEXT",
    "status": "TEXT NOT NULL DEFAULT 'active'",
    "legacy_category": "TEXT",
    "legacy_relevance": "INTEGER",
    "legacy_language": "TEXT",
    "run_id": "INTEGER",
}

RUN_COLUMNS: dict[str, str] = {
    "kind": "TEXT NOT NULL DEFAULT 'search'",
    "current_query": "TEXT",
    "query_group": "TEXT",
    "language_filter": "TEXT NOT NULL DEFAULT 'ALL'",
    "seed_channel": "TEXT",
}

# Columns used by in-chat browsing.  ``content`` is deliberately excluded:
# listing hundreds of channels should not load megabytes of post text.
CARD_COLUMNS = (
    "channel_id, username, title, url, language, category, relevance_score, "
    "subscribers, description, source, last_post_at, posts_count, "
    "discovered_at, last_checked, status, run_id"
)

SORT_SQL = {
    "relevance": "relevance_score DESC, COALESCE(subscribers, 0) DESC, title COLLATE NOCASE",
    "subscribers": "COALESCE(subscribers, 0) DESC, relevance_score DESC",
    "new": "discovered_at DESC, relevance_score DESC",
    "last_post": "last_post_at DESC, relevance_score DESC",
    "title": "title COLLATE NOCASE",
    "random": "RANDOM()",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class FloodWaitPause(Exception):
    """Raised when Telegram asks us to wait longer than configured."""

    def __init__(self, seconds: int):
        self.seconds = int(seconds)
        super().__init__(f"Telegram FloodWait: {self.seconds} seconds")


@dataclass
class UpsertResult:
    status: str  # inserted | updated | rejected
    existing: bool
    channel_id: int


class Store:
    def __init__(self, path: str):
        self.path = path
        self._lock = asyncio.Lock()
        self._needs_legacy_reclassify = False

    @property
    def needs_legacy_reclassify(self) -> bool:
        return self._needs_legacy_reclassify

    @asynccontextmanager
    async def _db(self):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute("PRAGMA busy_timeout=8000")
            yield db

    async def init(self) -> None:
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        async with self._lock:
            async with self._db() as db:
                try:
                    await db.execute("PRAGMA journal_mode=WAL")
                except Exception:
                    pass

                existed = bool(
                    (
                        await (
                            await db.execute(
                                "SELECT name FROM sqlite_master WHERE type='table' AND name='channels'"
                            )
                        ).fetchone()
                    )
                )

                await db.execute(
                    """CREATE TABLE IF NOT EXISTS channels (
                        channel_id INTEGER PRIMARY KEY,
                        username TEXT,
                        title TEXT NOT NULL,
                        url TEXT,
                        language TEXT,
                        category TEXT NOT NULL,
                        relevance INTEGER NOT NULL DEFAULT 0,
                        relevance_score INTEGER NOT NULL DEFAULT 0,
                        subscribers INTEGER,
                        description TEXT,
                        content TEXT,
                        source TEXT,
                        last_checked TEXT,
                        discovered_at TEXT NOT NULL,
                        last_post_at TEXT,
                        posts_count INTEGER NOT NULL DEFAULT 0,
                        relevance_reason TEXT,
                        classification_json TEXT,
                        updated_at TEXT,
                        status TEXT NOT NULL DEFAULT 'active',
                        legacy_category TEXT,
                        legacy_relevance INTEGER,
                        legacy_language TEXT,
                        run_id INTEGER
                    )"""
                )

                await db.execute(
                    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                await db.execute(
                    """CREATE TABLE IF NOT EXISTS search_runs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        started_at TEXT NOT NULL,
                        finished_at TEXT,
                        status TEXT NOT NULL DEFAULT 'running',
                        plan_json TEXT NOT NULL,
                        stats_json TEXT NOT NULL DEFAULT '{}',
                        last_query_index INTEGER NOT NULL DEFAULT 0,
                        queries_total INTEGER NOT NULL DEFAULT 0,
                        kind TEXT NOT NULL DEFAULT 'search',
                        current_query TEXT,
                        query_group TEXT,
                        language_filter TEXT NOT NULL DEFAULT 'ALL',
                        seed_channel TEXT
                    )"""
                )

                columns = {
                    row["name"]
                    for row in (
                        await (await db.execute("PRAGMA table_info(channels)")).fetchall()
                    )
                }
                for column, ddl in CHANNEL_COLUMNS.items():
                    if column not in columns:
                        await db.execute(f"ALTER TABLE channels ADD COLUMN {column} {ddl}")

                run_columns = {
                    row["name"]
                    for row in (
                        await (await db.execute("PRAGMA table_info(search_runs)")).fetchall()
                    )
                }
                for column, ddl in RUN_COLUMNS.items():
                    if column not in run_columns:
                        await db.execute(
                            f"ALTER TABLE search_runs ADD COLUMN {column} {ddl}"
                        )

                await db.execute(
                    "CREATE INDEX IF NOT EXISTS idx_channels_category ON channels(category)"
                )
                await db.execute(
                    "CREATE INDEX IF NOT EXISTS idx_channels_username ON channels(username)"
                )
                await db.execute(
                    "CREATE INDEX IF NOT EXISTS idx_channels_relevance ON channels(relevance_score DESC)"
                )
                await db.execute(
                    "CREATE INDEX IF NOT EXISTS idx_channels_status ON channels(status)"
                )
                await db.execute(
                    "CREATE INDEX IF NOT EXISTS idx_runs_status ON search_runs(status)"
                )

                # Migrate v1 values into the new fields without touching the
                # user's original titles/descriptions.
                await db.execute(
                    """UPDATE channels
                       SET relevance_score = relevance
                       WHERE (relevance_score IS NULL OR relevance_score = 0)
                         AND relevance IS NOT NULL AND relevance > 0"""
                )
                await db.execute(
                    """UPDATE channels
                       SET updated_at = COALESCE(updated_at, last_checked, discovered_at)
                       WHERE updated_at IS NULL"""
                )
                await db.execute(
                    """UPDATE channels
                       SET status = 'active'
                       WHERE status IS NULL OR status = ''"""
                )

                version_row = await (
                    await db.execute("SELECT value FROM meta WHERE key='schema_version'")
                ).fetchone()
                version = int(version_row["value"]) if version_row else 0
                if existed and version < SCHEMA_VERSION:
                    self._needs_legacy_reclassify = True
                await db.execute(
                    "INSERT INTO meta(key, value) VALUES('schema_version', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (str(SCHEMA_VERSION),),
                )
                await db.commit()

    # ------------------------------------------------------------------ CRUD
    async def exists(self, channel_id: int) -> bool:
        async with self._db() as db:
            row = await (
                await db.execute("SELECT 1 FROM channels WHERE channel_id=?", (channel_id,))
            ).fetchone()
            return bool(row)

    async def get(self, channel_id: int) -> aiosqlite.Row | None:
        async with self._db() as db:
            return await (
                await db.execute("SELECT * FROM channels WHERE channel_id=?", (channel_id,))
            ).fetchone()

    async def append_source(self, channel_id: int, source: str | None) -> None:
        """Keep distinct discovery sources for an already-seen channel."""
        source = (source or "").strip()
        if not source:
            return
        async with self._lock:
            async with self._db() as db:
                await db.execute(
                    """UPDATE channels
                       SET source = CASE
                         WHEN source IS NULL OR source = '' THEN ?
                         WHEN instr('|' || replace(source, ' | ', '|') || '|', '|' || ? || '|') > 0 THEN source
                         ELSE substr(source || ' | ' || ?, 1, 1000)
                       END
                       WHERE channel_id = ?""",
                    (source, source, source, int(channel_id)),
                )
                await db.commit()

    async def upsert(self, item: dict) -> UpsertResult:
        """Insert or update a channel, returning what actually happened."""
        category = item.get("category") or "Периодический"
        # This project now keeps only specialized channels in the active list.
        # Periodic candidates are retained in the archive for later review.
        is_rejected = category in {"Нерелевантный", "Периодический"}
        status = "rejected" if is_rejected else "active"
        now = now_iso()
        values = {
            "channel_id": item["channel_id"],
            "username": item.get("username"),
            "title": item.get("title") or item.get("username") or "Без названия",
            "url": item.get("url"),
            "language": item.get("language"),
            "category": category,
            "relevance": int(item.get("relevance", item.get("relevance_score", 0)) or 0),
            "relevance_score": int(item.get("relevance_score", item.get("relevance", 0)) or 0),
            "subscribers": item.get("subscribers"),
            "description": item.get("description"),
            "content": item.get("content"),
            "source": item.get("source"),
            "last_checked": item.get("last_checked") or now,
            "discovered_at": item.get("discovered_at") or now,
            "last_post_at": item.get("last_post_at"),
            "posts_count": int(item.get("posts_count") or 0),
            "relevance_reason": item.get("relevance_reason"),
            "classification_json": item.get("classification_json"),
            "updated_at": now,
            "status": status,
            "run_id": item.get("run_id"),
        }

        async with self._lock:
            async with self._db() as db:
                existing = await (
                    await db.execute(
                        "SELECT channel_id FROM channels WHERE channel_id=?",
                        (values["channel_id"],),
                    )
                ).fetchone()

                if existing is None and category == "Нерелевантный":
                    return UpsertResult("rejected", existing=False, channel_id=values["channel_id"])

                await db.execute(
                    """INSERT INTO channels
                       (channel_id, username, title, url, language, category, relevance,
                        relevance_score, subscribers, description, content, source,
                        last_checked, discovered_at, last_post_at, posts_count,
                        relevance_reason, classification_json, updated_at, status, run_id)
                       VALUES
                       (:channel_id, :username, :title, :url, :language, :category, :relevance,
                        :relevance_score, :subscribers, :description, :content, :source,
                        :last_checked, :discovered_at, :last_post_at, :posts_count,
                        :relevance_reason, :classification_json, :updated_at, :status, :run_id)
                       ON CONFLICT(channel_id) DO UPDATE SET
                         username=COALESCE(excluded.username, channels.username),
                         title=excluded.title,
                         url=COALESCE(excluded.url, channels.url),
                         language=COALESCE(excluded.language, channels.language),
                         category=excluded.category,
                         relevance=excluded.relevance,
                         relevance_score=excluded.relevance_score,
                         subscribers=COALESCE(excluded.subscribers, channels.subscribers),
                         description=COALESCE(excluded.description, channels.description),
                         content=CASE
                           WHEN excluded.content IS NULL THEN channels.content
                           WHEN channels.content IS NULL THEN excluded.content
                           WHEN length(excluded.content) >= length(channels.content) THEN excluded.content
                           ELSE channels.content END,
                         source=CASE
                           WHEN excluded.source IS NULL OR excluded.source = '' THEN channels.source
                           WHEN channels.source IS NULL OR channels.source = '' THEN excluded.source
                           WHEN instr('|' || replace(channels.source, ' | ', '|') || '|', '|' || excluded.source || '|') > 0
                             THEN channels.source
                           ELSE substr(channels.source || ' | ' || excluded.source, 1, 1000)
                         END,
                         last_checked=excluded.last_checked,
                         last_post_at=COALESCE(excluded.last_post_at, channels.last_post_at),
                         posts_count=MAX(channels.posts_count, excluded.posts_count),
                         relevance_reason=excluded.relevance_reason,
                         classification_json=excluded.classification_json,
                         updated_at=excluded.updated_at,
                         status=excluded.status,
                         run_id=COALESCE(excluded.run_id, channels.run_id)""",
                    values,
                )
                await db.commit()

        if is_rejected:
            result_status = "rejected"
        elif existing is not None:
            result_status = "updated"
        else:
            result_status = "inserted"
        return UpsertResult(
            result_status,
            existing=existing is not None,
            channel_id=values["channel_id"],
        )

    async def reclassify_row(
        self,
        channel_id: int,
        *,
        language: str,
        category: str,
        relevance: int,
        reason: str,
        classification_json: str | None,
        status: str | None = None,
    ) -> None:
        if status is None:
            status = (
                "rejected"
                if category in {"Нерелевантный", "Периодический"}
                else "active"
            )
        async with self._lock:
            async with self._db() as db:
                await db.execute(
                    """UPDATE channels
                       SET legacy_category = COALESCE(legacy_category, category),
                           legacy_relevance = COALESCE(legacy_relevance, relevance),
                           legacy_language = COALESCE(legacy_language, language),
                           language=?, category=?, relevance=?, relevance_score=?,
                           relevance_reason=?, classification_json=?, status=?,
                           updated_at=?
                       WHERE channel_id=?""",
                    (
                        language,
                        category,
                        relevance,
                        relevance,
                        reason,
                        classification_json,
                        status,
                        now_iso(),
                        channel_id,
                    ),
                )
                await db.commit()

    async def all_rows(self, include_archived: bool = True) -> list[aiosqlite.Row]:
        query = "SELECT * FROM channels"
        if not include_archived:
            query += " WHERE status='active' AND category <> 'Нерелевантный'"
        query += " ORDER BY relevance_score DESC, title COLLATE NOCASE"
        async with self._db() as db:
            return list(await (await db.execute(query)).fetchall())

    async def count_active(self) -> int:
        async with self._db() as db:
            row = await (
                await db.execute(
                    "SELECT COUNT(*) AS n FROM channels WHERE status='active' AND category <> 'Нерелевантный'"
                )
            ).fetchone()
            return int(row["n"])

    async def count_total(self) -> int:
        async with self._db() as db:
            row = await (await db.execute("SELECT COUNT(*) AS n FROM channels")).fetchone()
            return int(row["n"])

    async def count_archived(self) -> int:
        async with self._db() as db:
            row = await (
                await db.execute(
                    "SELECT COUNT(*) AS n FROM channels WHERE status='rejected' OR category='Нерелевантный'"
                )
            ).fetchone()
            return int(row["n"])

    async def category_stats(self, active_only: bool = True) -> dict[str, int]:
        query = "SELECT category, COUNT(*) AS n FROM channels"
        if active_only:
            query += " WHERE status='active' AND category <> 'Нерелевантный'"
        query += " GROUP BY category"
        async with self._db() as db:
            rows = await (await db.execute(query)).fetchall()
            return {row["category"]: int(row["n"]) for row in rows}

    async def language_stats(self, active_only: bool = True) -> dict[str, int]:
        query = "SELECT COALESCE(language, 'UNKNOWN') AS language, COUNT(*) AS n FROM channels"
        if active_only:
            query += " WHERE status='active' AND category <> 'Нерелевантный'"
        query += " GROUP BY language"
        async with self._db() as db:
            rows = await (await db.execute(query)).fetchall()
            return {row["language"]: int(row["n"]) for row in rows}

    async def export_rows(self, include_archived: bool = False) -> list[aiosqlite.Row]:
        query = "SELECT * FROM channels"
        if not include_archived:
            query += " WHERE status='active' AND category <> 'Нерелевантный'"
        query += " ORDER BY relevance_score DESC, title COLLATE NOCASE"
        async with self._db() as db:
            return list(await (await db.execute(query)).fetchall())

    # -------------------------------------------------------------- browsing
    @staticmethod
    def _browse_filter(
        category: str | None,
        language: str | None,
        include_archived: bool,
        run_id: int | None = None,
    ) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if include_archived:
            clauses.append("(status='rejected' OR category IN ('Нерелевантный', 'Периодический'))")
        else:
            clauses.append("status='active'")
            clauses.append("category <> 'Нерелевантный'")
        if category and category != "all":
            clauses.append("category = ?")
            params.append(category)
        if language and language != "all":
            clauses.append("language = ?")
            params.append(language)
        if run_id is not None:
            clauses.append("run_id = ?")
            params.append(int(run_id))
        where = "WHERE " + " AND ".join(clauses) if clauses else ""
        return where, params

    async def browse(
        self,
        *,
        category: str | None = None,
        language: str | None = None,
        sort: str = "relevance",
        limit: int = 5,
        offset: int = 0,
        include_archived: bool = False,
        run_id: int | None = None,
    ) -> list[aiosqlite.Row]:
        """Return a filtered page of channels for in-chat browsing."""
        where, params = self._browse_filter(category, language, include_archived, run_id)
        order = SORT_SQL.get(sort, SORT_SQL["relevance"])
        query = (
            f"SELECT {CARD_COLUMNS} FROM channels {where} "
            f"ORDER BY {order} LIMIT ? OFFSET ?"
        )
        params.extend([max(1, int(limit)), max(0, int(offset))])
        async with self._db() as db:
            return list(await (await db.execute(query, params)).fetchall())

    async def count_browse(
        self,
        *,
        category: str | None = None,
        language: str | None = None,
        include_archived: bool = False,
        run_id: int | None = None,
    ) -> int:
        where, params = self._browse_filter(category, language, include_archived, run_id)
        async with self._db() as db:
            row = await (
                await db.execute(f"SELECT COUNT(*) AS n FROM channels {where}", params)
            ).fetchone()
            return int(row["n"])

    async def search_local(
        self, query: str, *, include_archived: bool = False
    ) -> list[aiosqlite.Row]:
        """Search collected channels by title/username/description.

        Filtering is done in Python because SQLite's ``LIKE``/``NOCASE`` only
        fold ASCII; Cyrillic search must be case-insensitive too.
        """
        needle = (query or "").casefold().strip()
        if not needle:
            return []
        where, params = self._browse_filter(None, None, include_archived)
        sql = (
            f"SELECT {CARD_COLUMNS} FROM channels {where} "
            "ORDER BY relevance_score DESC, title COLLATE NOCASE"
        )
        async with self._db() as db:
            rows = list(await (await db.execute(sql, params)).fetchall())
        return [
            row
            for row in rows
            if needle
            in " ".join(
                (row["title"] or "", row["username"] or "", row["description"] or "")
            ).casefold()
        ]

    async def get_by_username(self, username: str) -> aiosqlite.Row | None:
        username = (username or "").strip().lstrip("@")
        if not username:
            return None
        async with self._db() as db:
            return await (
                await db.execute(
                    "SELECT * FROM channels WHERE username = ? COLLATE NOCASE LIMIT 1",
                    (username,),
                )
            ).fetchone()

    async def set_status(self, channel_id: int, status: str) -> None:
        async with self._lock:
            async with self._db() as db:
                await db.execute(
                    "UPDATE channels SET status=?, updated_at=? WHERE channel_id=?",
                    (status, now_iso(), int(channel_id)),
                )
                await db.commit()

    async def restore_channel(self, channel_id: int) -> None:
        """Bring a channel back into the active database.

        An archived channel classified as irrelevant is promoted to
        ``Периодический`` with a minimal relevance so that a manual restore is
        actually visible in the active list.
        """
        async with self._lock:
            async with self._db() as db:
                await db.execute(
                    """UPDATE channels
                       SET status='active',
                           relevance = CASE WHEN category='Нерелевантный'
                                            THEN MAX(relevance, 17) ELSE relevance END,
                           relevance_score = CASE WHEN category='Нерелевантный'
                                                  THEN MAX(relevance_score, 17)
                                                  ELSE relevance_score END,
                           category = CASE WHEN category='Нерелевантный'
                                           THEN 'Периодический' ELSE category END,
                           relevance_reason = CASE WHEN category='Нерелевантный'
                                                   THEN 'восстановлен вручную; требуется перепроверка'
                                                   ELSE relevance_reason END,
                           updated_at=?
                       WHERE channel_id=?""",
                    (now_iso(), int(channel_id)),
                )
                await db.commit()

    # ------------------------------------------------------------------ runs
    async def start_run(
        self,
        plan: Iterable[str],
        *,
        kind: str = "search",
        query_group: str | None = None,
        language_filter: str = "ALL",
        seed_channel: str | None = None,
    ) -> int:
        plan_list = list(plan)
        plan_json = json.dumps(plan_list, ensure_ascii=False)
        async with self._lock:
            async with self._db() as db:
                cur = await db.execute(
                    """INSERT INTO search_runs
                       (started_at, status, plan_json, stats_json, last_query_index,
                        queries_total, kind, query_group, language_filter, seed_channel)
                       VALUES (?, 'running', ?, '{}', 0, ?, ?, ?, ?, ?)""",
                    (now_iso(), plan_json, len(plan_list), kind, query_group, language_filter, seed_channel),
                )
                await db.commit()
                return int(cur.lastrowid)

    async def update_run(
        self,
        run_id: int,
        *,
        stats: dict,
        last_query_index: int,
        status: str = "running",
        current_query: str | None = None,
    ) -> None:
        async with self._lock:
            async with self._db() as db:
                await db.execute(
                    """UPDATE search_runs
                       SET stats_json=?, last_query_index=?, status=?, queries_total=?, current_query=?
                       WHERE id=?""",
                    (
                        json.dumps(stats, ensure_ascii=False),
                        int(last_query_index),
                        status,
                        int(stats.get("queries_total", 0)),
                        current_query,
                        run_id,
                    ),
                )
                await db.commit()

    async def finish_run(self, run_id: int, *, stats: dict, status: str = "completed") -> None:
        async with self._lock:
            async with self._db() as db:
                await db.execute(
                    """UPDATE search_runs
                       SET stats_json=?, last_query_index=?, status=?, queries_total=?, finished_at=?
                       WHERE id=?""",
                    (
                        json.dumps(stats, ensure_ascii=False),
                        int(stats.get("queries_processed", 0)),
                        status,
                        int(stats.get("queries_total", 0)),
                        now_iso(),
                        run_id,
                    ),
                )
                await db.commit()

    async def latest_resumable_run(self) -> aiosqlite.Row | None:
        async with self._db() as db:
            return await (
                await db.execute(
                    """SELECT * FROM search_runs
                       WHERE status IN ('paused', 'running', 'interrupted')
                         AND kind IN ('search', 'quick_test', 'group')
                       ORDER BY id DESC LIMIT 1"""
                )
            ).fetchone()

    async def recent_runs(self, limit: int = 3) -> list[aiosqlite.Row]:
        async with self._db() as db:
            return list(
                await (
                    await db.execute(
                        "SELECT * FROM search_runs ORDER BY id DESC LIMIT ?", (int(limit),)
                    )
                ).fetchall()
            )

    async def get_run(self, run_id: int) -> aiosqlite.Row | None:
        async with self._db() as db:
            return await (await db.execute("SELECT * FROM search_runs WHERE id=?", (int(run_id),))).fetchone()

    async def has_running_run(self) -> bool:
        async with self._db() as db:
            row = await (await db.execute("SELECT 1 FROM search_runs WHERE status='running' LIMIT 1")).fetchone()
            return bool(row)

    async def mark_interrupted_runs(self) -> None:
        """Called on startup: runs left in 'running' were interrupted."""
        async with self._lock:
            async with self._db() as db:
                await db.execute(
                    "UPDATE search_runs SET status='interrupted' WHERE status='running'"
                )
                await db.commit()
