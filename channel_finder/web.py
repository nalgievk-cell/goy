"""Owner-only Telegram Mini App API and static frontend."""

from __future__ import annotations

import asyncio
import csv
import hashlib
import hmac
import io
import json
import logging
import re
import time
from pathlib import Path
from urllib.parse import parse_qsl

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .classifier import CATEGORY_ADJACENT, CATEGORY_MAIN, CATEGORY_PERIODIC
from .config import Settings
from .database import Store
from .discovery import DiscoveryEngine, RunStats
from .llm import LLMClassifier
from .queries import build_default_plan, queries_for_group, query_groups

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
DIST_DIR = WEB_DIR / "dist"

CATEGORY_TO_UI = {
    CATEGORY_MAIN: "primary",
    CATEGORY_ADJACENT: "adjacent",
    CATEGORY_PERIODIC: "periodic",
    "Нерелевантный": "rejected",
}
CATEGORY_FROM_UI = {value: key for key, value in CATEGORY_TO_UI.items()}


class StartRunRequest(BaseModel):
    mode: str = "quick_test"
    query_group: str | None = None
    language_filter: str = "ALL"
    seed_channel: str | None = None


def _verify_init_data(raw: str, token: str, owner_id: int) -> None:
    if not raw:
        raise HTTPException(401, "Открой Mini App через Telegram")
    try:
        values = dict(parse_qsl(raw, keep_blank_values=True, strict_parsing=True))
        supplied_hash = values.pop("hash")
        auth_date = int(values["auth_date"])
        user = json.loads(values["user"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise HTTPException(401, "Некорректные данные Telegram") from None

    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, supplied_hash):
        raise HTTPException(401, "Подпись Telegram не прошла проверку")
    if auth_date > int(time.time()) + 60 or time.time() - auth_date > 86400:
        raise HTTPException(401, "Данные Telegram устарели, открой Mini App заново")
    if int(user.get("id", 0)) != owner_id:
        raise HTTPException(403, "Доступ разрешён только владельцу бота")


def _decode_json(value: str | None) -> dict:
    try:
        decoded = json.loads(value or "{}")
        return decoded if isinstance(decoded, dict) else {}
    except (TypeError, ValueError):
        return {}


def _channel(row) -> dict:
    available = set(row.keys())
    def field(name: str, default=None):
        return row[name] if name in available else default

    category = row["category"] or "Нерелевантный"
    classification = _decode_json(field("classification_json"))
    details = classification.get("details", {})
    if not isinstance(details, dict):
        details = {}
    groups = details.get("group_scores", {}) or {}
    signals = [
        {"label": name.replace("_", " ").title(), "score": score, "max": max(1, max(groups.values(), default=1))}
        for name, score in groups.items()
        if isinstance(score, (int, float))
    ]
    matched = details.get("matched", {}) or {}
    terms: list[str] = []
    for values in matched.values() if isinstance(matched, dict) else []:
        if isinstance(values, dict):
            for field in ("title", "about", "posts"):
                terms.extend(x for x in values.get(field, []) if isinstance(x, str))
    content = field("content") or ""
    snippets = [chunk.strip() for chunk in content.split("\n\n") if chunk.strip()][-5:]
    posts = [
        {"id": index, "date": row["last_post_at"] or "", "text": text}
        for index, text in enumerate(snippets, 1)
    ]
    return {
        "id": row["channel_id"],
        "username": row["username"] or "",
        "title": row["title"] or row["username"] or "Без названия",
        "description": row["description"] or "",
        "subscribers": row["subscribers"] or 0,
        "category": CATEGORY_TO_UI.get(category, "rejected"),
        "previous_category": None,
        "relevance_score": row["relevance_score"] or field("relevance", 0) or 0,
        "relevance_reason": row["relevance_reason"] or "",
        "language": row["language"] if row["language"] in {"RU", "EN", "MULTI"} else "OTHER",
        "posts_analyzed": details.get("posts_analyzed", row["posts_count"] or 0),
        "last_post_at": row["last_post_at"] or "",
        "discovered_at": row["discovered_at"] or "",
        "last_checked": row["last_checked"] or "",
        "source": row["source"] or "",
        "run_id": row["run_id"] or 0,
        "is_archived": row["status"] == "rejected",
        "classification_json": {
            "matched_terms": list(dict.fromkeys(terms)),
            "topic_post_share": round(float(details.get("topic_density", 0) or 0) * 100),
            "total_posts_analyzed": details.get("posts_analyzed", row["posts_count"] or 0),
            "signals": signals,
            "llm_summary": classification.get("reason", "") if classification.get("used_llm") else "",
        },
        "recent_posts": posts,
    }


def _run(row) -> dict:
    stats = _decode_json(row["stats_json"])
    try:
        plan = json.loads(row["plan_json"] or "[]")
    except (TypeError, ValueError):
        plan = []
    plan_items = plan if isinstance(plan, list) else []
    index = int(row["last_query_index"] or 0)
    kind = row["kind"] or "search"
    return {
        "id": row["id"],
        "mode": "seed" if kind == "seed" else ("quick_test" if kind == "quick_test" else "group"),
        "query_group": row["query_group"],
        "language_filter": row["language_filter"] or "ALL",
        "seed_channel": row["seed_channel"] or (str(plan_items[0]).removeprefix("seed:") if kind == "seed" and plan_items else None),
        "status": (
            "paused" if row["status"] == "paused" or (row["status"] == "interrupted" and kind in {"search", "quick_test", "group"})
            else "failed" if row["status"] == "interrupted"
            else row["status"]
        ),
        "total_queries": row["queries_total"] or len(plan_items),
        "processed_queries": stats.get("queries_processed", index),
        "current_query": row["current_query"] or (plan_items[index] if index < len(plan_items) else ""),
        "results_found": stats.get("results_seen", 0),
        "unique_channels": stats.get("unique_channels", 0),
        "new_channels": stats.get("new_channels", 0),
        "updated_channels": stats.get("updated_channels", 0),
        "duplicates": stats.get("duplicates", 0),
        "rejected": stats.get("rejected", 0),
        "flood_wait_until": None,
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
    }


def create_web_app(
    *, store: Store, client, settings: Settings, classifier, llm: LLMClassifier
) -> FastAPI:
    api = FastAPI(title="Channel Finder Mini App API", docs_url=None, redoc_url=None)
    active_tasks: dict[int, asyncio.Task] = {}

    async def owner(init_data: str = Header(default="", alias="X-Telegram-Init-Data")):
        _verify_init_data(init_data, settings.bot_token, settings.owner_id)

    @api.get("/api/channels", dependencies=[Depends(owner)])
    async def channels(
        category: str = "all",
        language: str = "ALL",
        sort: str = "relevance",
        archived: bool = False,
        run_id: int | None = None,
        offset: int = Query(0, ge=0),
        limit: int = Query(20, ge=1, le=100),
    ):
        db_category = CATEGORY_FROM_UI.get(category, category)
        archived = archived or category == "periodic"
        db_language = None if language.upper() in {"ALL", ""} else language.upper()
        db_sort = {"discovered": "new"}.get(sort, sort)
        total = await store.count_browse(category=db_category, language=db_language, include_archived=archived, run_id=run_id)
        rows = await store.browse(category=db_category, language=db_language, sort=db_sort, limit=limit, offset=offset, include_archived=archived, run_id=run_id)
        return {"items": [_channel(row) for row in rows], "total": total, "offset": offset, "limit": limit, "hasMore": offset + len(rows) < total}

    @api.get("/api/search", dependencies=[Depends(owner)])
    async def search(q: str = "", archived: bool = False):
        rows = await store.search_local(q, include_archived=archived)
        return {"items": [_channel(row) for row in rows], "total": len(rows)}

    @api.get("/api/channels/{username}", dependencies=[Depends(owner)])
    async def channel_detail(username: str):
        row = await store.get_by_username(username)
        if not row:
            raise HTTPException(404, "Канал не найден в базе")
        return _channel(row)

    @api.post("/api/channels/{username}/refresh", dependencies=[Depends(owner)])
    async def refresh(username: str):
        engine = DiscoveryEngine(client, store, settings, classifier)
        item = await engine.refresh(username)
        row = await store.get_by_username(username)
        if not item or not row:
            raise HTTPException(404, "Не удалось обновить канал из Telegram")
        return _channel(row)

    async def set_channel_status(username: str, archived: bool):
        row = await store.get_by_username(username)
        if not row:
            raise HTTPException(404, "Канал не найден в базе")
        if archived:
            await store.set_status(row["channel_id"], "rejected")
        else:
            await store.restore_channel(row["channel_id"])
        updated = await store.get_by_username(username)
        return _channel(updated)

    @api.post("/api/channels/{username}/reject", dependencies=[Depends(owner)])
    async def reject(username: str):
        return await set_channel_status(username, True)

    @api.post("/api/channels/{username}/restore", dependencies=[Depends(owner)])
    async def restore(username: str):
        return await set_channel_status(username, False)

    @api.get("/api/stats", dependencies=[Depends(owner)])
    async def stats():
        active = await store.count_active()
        total = await store.count_total()
        archived = await store.count_archived()
        categories = await store.category_stats()
        languages = await store.language_stats()
        top = await store.browse(limit=5)
        runs = await store.recent_runs(5)
        return {
            "activeCount": active,
            "totalCount": total,
            "archivedCount": archived,
            "categoryStats": [{"category": CATEGORY_TO_UI.get(name, "rejected"), "label": name, "count": count} for name, count in categories.items()],
            "languageStats": [{"language": key if key in {"RU", "EN", "MULTI"} else "OTHER", "count": count} for key, count in languages.items()],
            "topChannels": [_channel(row) for row in top],
            "recentRuns": [_run(row) for row in runs],
        }

    @api.get("/api/query-groups", dependencies=[Depends(owner)])
    async def query_group_list():
        return [{"id": group.key, "label": group.title_ru, "query_count": len(group.queries()), "sample_queries": list(group.queries()[:3])} for group in query_groups()]

    @api.get("/api/runs", dependencies=[Depends(owner)])
    async def runs():
        return [_run(row) for row in await store.recent_runs(20)]

    @api.get("/api/runs/{run_id}", dependencies=[Depends(owner)])
    async def run_status(run_id: int):
        row = await store.get_run(run_id)
        if not row:
            raise HTTPException(404, "Запуск не найден")
        return _run(row)

    @api.post("/api/runs", dependencies=[Depends(owner)])
    async def start_run(payload: StartRunRequest):
        language = {"RU": "ru", "EN": "en"}.get(payload.language_filter.upper(), "all")
        if payload.mode == "seed":
            username = (payload.seed_channel or "").strip().removeprefix("@").split("/")[0]
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,}", username):
                raise HTTPException(400, "Укажи публичный @username канала-образца")
            plan, kind = [f"seed:{username}"], "seed"
        elif payload.mode == "group":
            if not payload.query_group or not queries_for_group(payload.query_group, language):
                raise HTTPException(400, "Выбери существующую группу запросов")
            plan, kind = list(queries_for_group(payload.query_group, language)), "group"
        elif payload.mode == "quick_test":
            plan, kind = build_default_plan(language=language, include_catalogs=False, limit=20), "quick_test"
        else:
            raise HTTPException(400, "Неизвестный режим поиска")
        if await store.has_running_run() or any(not task.done() for task in active_tasks.values()):
            raise HTTPException(409, "Поиск уже выполняется")
        run_id = await store.start_run(plan, kind=kind, query_group=payload.query_group if kind == "group" else None, language_filter=payload.language_filter.upper(), seed_channel=payload.seed_channel if kind == "seed" else None)

        async def execute():
            try:
                engine = DiscoveryEngine(client, store, settings, classifier)
                if kind == "seed":
                    await engine.seed(payload.seed_channel or "", run_id=run_id)
                else:
                    await engine.run(plan, run_id=run_id)
            except Exception:
                log.exception("Mini App search run %s failed", run_id)
                row = await store.get_run(run_id)
                if row:
                    await store.finish_run(run_id, stats=_decode_json(row["stats_json"]), status="failed")

        task = asyncio.create_task(execute())
        active_tasks[run_id] = task
        row = await store.get_run(run_id)
        return _run(row)

    @api.post("/api/runs/{run_id}/resume", dependencies=[Depends(owner)])
    async def resume_run(run_id: int):
        row = await store.get_run(run_id)
        if not row or row["status"] not in {"paused", "interrupted"} or row["kind"] not in {"search", "quick_test", "group"}:
            raise HTTPException(409, "Этот запуск нельзя продолжить через интерфейс")
        if await store.has_running_run() or any(not task.done() for task in active_tasks.values()):
            raise HTTPException(409, "Другой поиск уже выполняется")
        plan = _decode_json(row["plan_json"])
        if not isinstance(plan, list):
            raise HTTPException(409, "У запуска повреждён план запросов")
        stats = RunStats.from_dict(_decode_json(row["stats_json"]))
        await store.update_run(run_id, stats=stats.to_dict(), last_query_index=row["last_query_index"], status="running")

        async def resume():
            try:
                engine = DiscoveryEngine(client, store, settings, classifier)
                await engine.run(plan, run_id=run_id, stats=stats, start_index=row["last_query_index"])
            except Exception:
                log.exception("Mini App resumed run %s failed", run_id)
                current = await store.get_run(run_id)
                if current:
                    await store.finish_run(run_id, stats=_decode_json(current["stats_json"]), status="failed")

        active_tasks[run_id] = asyncio.create_task(resume())
        return _run(await store.get_run(run_id))

    @api.get("/api/settings", dependencies=[Depends(owner)])
    async def get_settings():
        try:
            me = await client.get_me()
            account = getattr(me, "username", None) or getattr(me, "first_name", "Telegram")
            phone = getattr(me, "phone", "") or ""
            masked = f"+***{phone[-4:]}" if phone else "номер скрыт"
            connected = bool(await client.is_user_authorized())
        except Exception:
            account, masked, connected = "—", "—", False
        return {
            "telethonConnected": connected,
            "telethonAccount": account,
            "telethonPhoneMasked": masked,
            "sessionFile": Path(settings.session_name).name,
            "llmEnabled": bool(llm.enabled),
            "llmProvider": settings.llm_provider,
            "queryLimit": settings.query_limit,
            "floodWaitPolicy": f"Пауза при FloodWait больше {settings.max_flood_wait} секунд",
            "ownerId": str(settings.owner_id),
            "telegramAuthVerified": True,
            "isTelegramEnv": True,
        }

    @api.get("/api/export.csv", dependencies=[Depends(owner)])
    async def export_csv():
        rows = await store.export_rows(include_archived=False)
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(["username", "title", "category", "language", "relevance_score", "subscribers", "url", "relevance_reason"])
        for row in rows:
            writer.writerow([row["username"], row["title"], row["category"], row["language"], row["relevance_score"], row["subscribers"], row["url"], row["relevance_reason"]])
        return Response("\ufeff" + buffer.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=channels.csv"})

    if (DIST_DIR / "assets").is_dir():
        api.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")

    @api.get("/{frontend_path:path}", include_in_schema=False)
    async def frontend(frontend_path: str = ""):
        index = DIST_DIR / "index.html"
        if not index.is_file():
            raise HTTPException(503, "Frontend не собран. Выполни: cd web; npm install; npm run build")
        requested = (DIST_DIR / frontend_path).resolve()
        if frontend_path and requested.is_file() and DIST_DIR.resolve() in requested.parents:
            return FileResponse(requested)
        return FileResponse(index)

    return api
