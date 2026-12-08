"""Multi-stage Telegram channel discovery.

Sources used:
  * global Telegram public-message search;
  * links found in recent posts of accepted channels;
  * Telegram's channel recommendations;
  * owner-supplied /seed channels, which are trusted as graph starting points.

No channel is joined, no user is messaged, and no invite links are followed.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from typing import Any, Awaitable, Callable, Iterable

from telethon import TelegramClient, errors, functions, types

from .classifier import CATEGORY_IRRELEVANT, ChannelClassifier
from .config import Settings
from .database import FloodWaitPause, Store
from .language import detect_language
from .queries import all_queries

log = logging.getLogger("channel_finder.discovery")

URL_RE = re.compile(r"(?:https?://)?t\.me/(?:s/)?([A-Za-z][A-Za-z0-9_]{3,})(?=[\s/?#]|$)", re.I)
MENTION_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z][A-Za-z0-9_]{3,})")
RESERVED_USERNAMES = {
    "joinchat", "share", "addstickers", "proxy", "s", "c", "addemoji", "iv",
    "telegram", "durov", "contact", "settings", "premium", "boost",
}

# Generic words that must not become standalone /seed searches.  Querying
# global messages for bare "youtube" or "ии" pulls in news channels that
# mention the topic once, so /seed uses specific phrases and expansions.
SEED_STOPWORDS = {
    "youtube", "ютуб", "ютуб", "ютьюб", "youtuber",
    "ai", "ии", "gpt", "нейросети", "нейросеть", "нейросетей",
    "канал", "каналы", "канала", "видео", "контент", "бизнес", "маркетинг",
    "заработок", "заработка", "работа", "работы", "новости", "новость",
    "телеграм", "telegram", "тг", "про", "для", "на", "и", "с", "по", "в",
    "автоматизация", "автоматизации", "монтаж", "дизайн", "реклама",
    "the", "and", "for", "with", "of", "to", "a", "an",
}

SEED_EXPANSIONS = {
    "youtube_automation": (
        "автоматизация производства роликов для YouTube",
        "faceless YouTube production workflow",
    ),
    "ai_video": (
        "генерация видео нейросетью",
        "AI video generation workflow",
    ),
    "youtube_traffic": (
        "SEO продвижение YouTube видео",
        "YouTube traffic growth strategy",
    ),
    "creator_tools": (
        "обложки и CTR YouTube канала",
        "AI video editing workflow",
    ),
}

ProgressCallback = Callable[[int, int, "RunStats"], Awaitable[None]]


@dataclass
class RunStats:
    queries_total: int = 0
    queries_processed: int = 0
    results_seen: int = 0
    unique_channels: int = 0
    new_channels: int = 0
    updated_channels: int = 0
    duplicates: int = 0
    rejected: int = 0
    errors: int = 0
    flood_waits: int = 0
    limit_skipped: int = 0
    paused_seconds: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict | None) -> "RunStats":
        data = data or {}
        allowed = {field.name for field in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in allowed})

    def report(self, total_active: int, max_channels: int, paused: bool = False) -> str:
        title = "Поиск приостановлен." if paused else "Поиск завершён."
        lines = [
            title,
            "",
            f"Обработано поисковых запросов: {self.queries_processed}",
            f"Обнаружено результатов: {self.results_seen}",
            f"Уникальных каналов: {self.unique_channels}",
            f"Добавлено новых: {self.new_channels}",
            f"Обновлено: {self.updated_channels}",
            f"Дубликатов: {self.duplicates}",
            f"Отклонено как неспециализированные: {self.rejected}",
            f"Ошибок обработки: {self.errors}",
            f"Всего в базе: {total_active}/{max_channels}",
        ]
        if self.limit_skipped:
            lines.append(f"Пропущено из-за лимита базы: {self.limit_skipped}")
        if self.flood_waits:
            lines.append(f"Ожиданий FloodWait: {self.flood_waits}")
        if paused:
            lines.append("")
            lines.append(
                "Telegram попросил подождать дольше настроенного лимита. "
                "Запусти /resume позже, чтобы продолжить с того же запроса."
            )
        return "\n".join(lines)


def is_public_broadcast(entity: Any) -> bool:
    return (
        isinstance(entity, types.Channel)
        and bool(getattr(entity, "broadcast", False))
        and bool(getattr(entity, "username", None))
        and not bool(getattr(entity, "megagroup", False))
        and not bool(getattr(entity, "scam", False))
        and not bool(getattr(entity, "fake", False))
        and not bool(getattr(entity, "restricted", False))
    )


def extract_usernames(text: str) -> list[str]:
    if not text:
        return []
    found: list[tuple[int, str]] = []
    found.extend((match.start(), match.group(1)) for match in URL_RE.finditer(text))
    found.extend((match.start(), match.group(1)) for match in MENTION_RE.finditer(text))
    found.sort(key=lambda item: item[0])

    result: list[str] = []
    seen: set[str] = set()
    for _, username in found:
        username = username.strip().lstrip("@")
        lowered = username.casefold()
        if lowered in RESERVED_USERNAMES or len(username) < 4:
            continue
        if lowered in seen:
            continue
        seen.add(lowered)
        result.append(username)
    return result


class DiscoveryEngine:
    def __init__(
        self,
        client: TelegramClient,
        store: Store,
        settings: Settings,
        classifier: ChannelClassifier,
    ):
        self.client = client
        self.store = store
        self.settings = settings
        self.classifier = classifier

        self._stats = RunStats()
        self._seen_ids: set[int] = set()
        self._seen_usernames: set[str] = set()
        self._resolved: dict[str, Any | None] = {}
        self._scanned_related: set[int] = set()
        self._run_id: int | None = None

    # ------------------------------------------------------------- run state
    def _reset_session(self, stats: RunStats) -> None:
        self._stats = stats
        self._seen_ids.clear()
        self._seen_usernames.clear()
        self._resolved.clear()
        self._scanned_related.clear()

    async def run(
        self,
        plan: Iterable[str],
        *,
        run_id: int | None = None,
        stats: RunStats | None = None,
        start_index: int = 0,
        progress: ProgressCallback | None = None,
    ) -> RunStats:
        plan = list(plan)
        stats = stats or RunStats(queries_total=len(plan))
        stats.queries_total = len(plan)
        self._reset_session(stats)
        self._run_id = run_id or await self.store.start_run(plan)

        paused = False
        last_index = max(0, start_index)
        if last_index == 0 and self.settings.catalog_channels:
            try:
                await self._discover_catalog_seeds()
            except FloodWaitPause as exc:
                stats.paused_seconds = exc.seconds
                await self.store.update_run(
                    self._run_id,
                    stats=stats.to_dict(),
                    last_query_index=0,
                    status="paused",
                )
                return stats

        for index in range(max(0, start_index), len(plan)):
            last_index = index
            if await self.store.count_active() >= self.settings.max_channels:
                log.info("Database limit reached (%s), stopping the run.", self.settings.max_channels)
                break

            query = plan[index]
            try:
                await self._execute_query(query)
                stats.queries_processed += 1
                last_index = index + 1
            except FloodWaitPause as exc:
                stats.paused_seconds = exc.seconds
                paused = True
                log.warning("Search paused by FloodWait for %s seconds", exc.seconds)
                await self.store.update_run(
                    self._run_id,
                    stats=stats.to_dict(),
                    last_query_index=index,
                    status="paused",
                )
                break
            except Exception as exc:
                stats.errors += 1
                stats.queries_processed += 1
                last_index = index + 1
                log.exception("Query failed: %r: %s", query, exc)

            await self.store.update_run(
                self._run_id,
                stats=stats.to_dict(),
                last_query_index=last_index,
                status="paused" if paused else "running",
                current_query=plan[index] if index < len(plan) else None,
            )
            if progress and (index + 1) % max(1, self.settings.progress_every) == 0:
                try:
                    await progress(index + 1, len(plan), stats)
                except Exception:
                    log.debug("Progress callback failed", exc_info=True)
            if not paused:
                await asyncio.sleep(max(0.0, self.settings.request_delay))

        if paused:
            await self.store.update_run(
                self._run_id,
                stats=stats.to_dict(),
                last_query_index=last_index,
                status="paused",
            )
        else:
            await self.store.finish_run(self._run_id, stats=stats.to_dict(), status="completed")
        return stats

    async def seed(self, username: str, *, run_id: int | None = None) -> tuple[RunStats, str, list[str]]:
        """Discover a channel by example and run additional related searches."""
        seed = username.strip().lstrip("@").split("/")[0]
        plan = [f"seed:{seed}"]
        stats = RunStats(queries_total=1)
        self._reset_session(stats)
        self._run_id = run_id or await self.store.start_run(plan, kind="seed")

        try:
            # A seed is explicitly supplied by the owner. Use it as a graph
            # starting point even if its public profile has too little text
            # for the automated specialization gate.
            item = await self._consider_username(
                seed,
                f"seed: @{seed}",
                depth=0,
                scan_related=True,
                force_scan=True,
            )
        except FloodWaitPause as exc:
            stats.paused_seconds = exc.seconds
            await self.store.finish_run(self._run_id, stats=stats.to_dict(), status="completed")
            return stats, seed, []
        stats.queries_processed = 1
        title = (item or {}).get("title") or seed
        queries: list[str] = []

        if item:
            queries = self._seed_queries(item)
        if queries:
            stats.queries_total += len(queries)
        await self.store.update_run(
            self._run_id,
            stats=stats.to_dict(),
            last_query_index=1,
            status="running",
            current_query=f"Канал-образец: @{seed}",
        )
        if queries:
            for index, query in enumerate(queries):
                if await self.store.count_active() >= self.settings.max_channels:
                    break
                try:
                    await self._execute_query(query)
                    stats.queries_processed += 1
                except FloodWaitPause as exc:
                    stats.paused_seconds = exc.seconds
                    await self.store.update_run(
                        self._run_id,
                        stats=stats.to_dict(),
                        last_query_index=index,
                        status="paused",
                    )
                    break
                except Exception as exc:
                    stats.errors += 1
                    log.exception("Seed query failed: %r: %s", query, exc)
                await self.store.update_run(
                    self._run_id,
                    stats=stats.to_dict(),
                    last_query_index=index + 2,
                    status="running",
                    current_query=query,
                )
                await asyncio.sleep(max(0.0, self.settings.request_delay))

        # A seed run is not resumable via /resume (its plan is a channel, not a
        # list of search queries), so it is always finalised as completed.
        await self.store.finish_run(self._run_id, stats=stats.to_dict(), status="completed")
        return stats, title, queries

    async def refresh(self, username: str) -> dict | None:
        """Re-read one channel from Telegram and update its stored card."""
        seed = username.strip().lstrip("@").split("/")[0]
        self._reset_session(RunStats())
        return await self._consider_username(
            seed, "manual refresh", depth=0, scan_related=False
        )

    def _seed_queries(self, item: dict) -> list[str]:
        """Build a few specific queries from a sample channel.

        Broad single words ("youtube", "нейросети") are deliberately skipped:
        they return news channels that mention the topic once.  The seed title
        and curated topic expansions are much better starting points.
        """
        queries: list[str] = []
        seen: set[str] = set()

        def add(value: str) -> None:
            value = re.sub(r"\*+", "", value or "")
            value = re.sub(r"\s+", " ", value).strip(" .,;:!?()[]{}\"'«»")
            if not (3 <= len(value) <= 60):
                return
            lowered = value.casefold()
            if "@" in value or "http" in lowered or "t.me" in lowered:
                return
            words = re.findall(r"[A-Za-zА-Яа-яЁё0-9+.#-]+", value)
            if not words:
                return
            meaningful = [w for w in words if w.casefold() not in SEED_STOPWORDS]
            # A single generic word or a phrase made only of generic words is
            # too broad for global search.
            if len(words) < 2 and (not meaningful or meaningful[0].casefold() in SEED_STOPWORDS):
                return
            if len(words) >= 2 and not meaningful:
                return
            if lowered in seen:
                return
            seen.add(lowered)
            queries.append(value)

        title = (item.get("title") or "").strip()
        for separator in (" — ", " – ", " - ", " | ", ":"):
            if separator in title:
                tail = title.rsplit(separator, 1)[1].strip()
                if 8 <= len(tail) <= 60:
                    title = tail
                break
        add(title)

        try:
            details = json.loads(item.get("classification_json") or "{}").get("details", {}) or {}
        except (TypeError, ValueError):
            details = {}

        matched = details.get("matched", {}) or {}
        for group in (
            "youtube_automation",
            "ai_video",
            "youtube_traffic",
            "creator_tools",
        ):
            block = matched.get(group, {}) or {}
            for field_name in ("title", "about"):
                for term in (block.get(field_name) or [])[:2]:
                    # Stems like "нейросет*" become truncated words; the
                    # curated expansions below are cleaner.
                    if "*" in term:
                        continue
                    add(term)
            if len(queries) >= 4:
                break

        scores = details.get("group_scores", {}) or {}
        for group, score in sorted(scores.items(), key=lambda pair: pair[1], reverse=True):
            if group not in SEED_EXPANSIONS or score <= 0:
                continue
            for phrase in SEED_EXPANSIONS.get(group, ()):
                add(phrase)
            if len(queries) >= 5:
                break

        return queries[:6]

    # ----------------------------------------------------------------- search
    async def _discover_catalog_seeds(self) -> None:
        """Inspect optional public catalog channels and their outgoing links."""
        for username in self.settings.catalog_channels:
            try:
                await self._consider_username(
                    username,
                    f"catalog: @{username}",
                    depth=0,
                    scan_related=True,
                    force_scan=True,
                )
            except FloodWaitPause:
                raise
            except Exception as exc:
                log.debug("Catalog seed @%s failed: %s", username, exc)
            await asyncio.sleep(max(0.0, self.settings.request_delay))

    async def _execute_query(self, query: str) -> None:
        source = f"global search: {query}"
        pages = await self._search_global(query)
        for result in pages:
            messages = list(getattr(result, "messages", []) or [])
            chats = list(getattr(result, "chats", []) or [])
            # Count raw results once.  Chats are paired with messages in
            # Telegram responses, so counting both would double the number.
            self._stats.results_seen += len(messages) if messages else len(chats)

            for chat in chats:
                if await self._should_stop_for_limit():
                    return
                await self._consider_entity(chat, source, depth=0, scan_related=True)

    async def _search_global(self, query: str) -> list[Any]:
        results: list[Any] = []
        offset_rate = 0
        offset_id = 0
        for page in range(max(1, self.settings.search_pages)):
            async def call():
                return await self.client(
                    functions.messages.SearchGlobalRequest(
                        q=query,
                        filter=types.InputMessagesFilterEmpty(),
                        min_date=None,
                        max_date=None,
                        offset_rate=offset_rate,
                        offset_peer=types.InputPeerEmpty(),
                        offset_id=offset_id,
                        limit=max(1, min(100, self.settings.search_limit)),
                        broadcasts_only=True,
                    )
                )

            result = await self._call(call, f"global search {query!r}")
            results.append(result)
            next_rate = getattr(result, "next_rate", None)
            if not next_rate or page + 1 >= self.settings.search_pages:
                break
            offset_rate = int(next_rate)
            offset_id = 0
            await asyncio.sleep(max(0.0, self.settings.request_delay))
        return results

    async def _should_stop_for_limit(self) -> bool:
        return await self.store.count_active() >= self.settings.max_channels

    # ------------------------------------------------------------- channel
    async def _consider_username(
        self,
        username: str,
        source: str,
        *,
        depth: int,
        scan_related: bool,
        force_scan: bool = False,
    ) -> dict | None:
        username = username.strip().lstrip("@")
        if not username:
            return None
        key = username.casefold()
        if key in RESERVED_USERNAMES:
            return None
        if key in self._seen_usernames:
            self._stats.duplicates += 1
            entity = self._resolved.get(key)
            if entity is not None:
                await self.store.append_source(int(entity.id), source)
            return None

        if key in self._resolved:
            entity = self._resolved[key]
        else:
            try:
                entity = await self._call(
                    lambda: self.client.get_entity(username),
                    f"resolve @{username}",
                )
            except FloodWaitPause:
                raise
            except errors.UsernameNotOccupiedError:
                self._resolved[key] = None
                return None
            except errors.UsernameInvalidError:
                self._resolved[key] = None
                return None
            except errors.ChannelPrivateError:
                self._resolved[key] = None
                return None
            except Exception as exc:
                log.debug("Could not resolve @%s: %s", username, exc)
                self._resolved[key] = None
                return None

            if entity is None or not is_public_broadcast(entity):
                self._resolved[key] = None
                return None
            self._resolved[key] = entity

        return await self._consider_entity(
            entity,
            source,
            depth=depth,
            scan_related=scan_related,
            force_scan=force_scan,
        )

    async def _consider_entity(
        self,
        entity: Any,
        source: str,
        *,
        depth: int,
        scan_related: bool,
        force_scan: bool = False,
    ) -> dict | None:
        if not is_public_broadcast(entity):
            return None
        channel_id = int(entity.id)
        username = (entity.username or "").casefold()
        if channel_id in self._seen_ids:
            self._stats.duplicates += 1
            await self.store.append_source(channel_id, source)
            return None
        if username and username in self._seen_usernames:
            self._stats.duplicates += 1
            await self.store.append_source(channel_id, source)
            return None

        self._seen_ids.add(channel_id)
        if username:
            self._seen_usernames.add(username)
            self._resolved.setdefault(username, entity)
        self._stats.unique_channels += 1

        try:
            item = await self._hydrate(entity, source)
        except FloodWaitPause:
            raise
        except Exception as exc:
            self._stats.errors += 1
            log.warning("Could not read channel @%s: %s", entity.username, exc)
            return None
        if not item:
            return None

        item["run_id"] = self._run_id

        # OTHER-language channels are outside the RU/EN target even if they
        # happen to mention YouTube or AI.
        if item["language"] == "OTHER":
            item["category"] = CATEGORY_IRRELEVANT
            item["relevance"] = min(item["relevance"], 10)
            item["relevance_score"] = item["relevance"]
            item["relevance_reason"] = (
                "язык канала определён как OTHER; целевые языки — RU/EN/MULTI. "
                + (item.get("relevance_reason") or "")
            )[:900]
            item["status"] = "rejected"
            try:
                payload = json.loads(item["classification_json"])
            except (TypeError, ValueError):
                payload = {}
            payload.update(
                {
                    "category": CATEGORY_IRRELEVANT,
                    "relevance": item["relevance"],
                    "reason": item["relevance_reason"],
                    "provider": "language-filter",
                }
            )
            item["classification_json"] = json.dumps(payload, ensure_ascii=False)

        existing = await self.store.exists(channel_id)
        if not existing and await self.store.count_active() >= self.settings.max_channels:
            self._stats.limit_skipped += 1
            return item

        outcome = await self.store.upsert(item)
        if outcome.status == "inserted":
            self._stats.new_channels += 1
        elif outcome.status == "updated":
            self._stats.updated_channels += 1
        else:
            self._stats.rejected += 1

        if (
            (outcome.status in {"inserted", "updated"} or force_scan)
            and scan_related
            and (force_scan or item["category"] != CATEGORY_IRRELEVANT)
            and channel_id not in self._scanned_related
        ):
            self._scanned_related.add(channel_id)
            try:
                await self._scan_related(entity, item, depth)
            except FloodWaitPause:
                raise
            except Exception as exc:
                log.debug("Related scan failed for @%s: %s", entity.username, exc)

        return item

    async def _hydrate(self, entity: Any, source: str) -> dict | None:
        username = entity.username
        if not username:
            return None
        title = getattr(entity, "title", None) or username
        about = ""
        subscribers = getattr(entity, "participants_count", None)
        try:
            full = await self._call(
                lambda: self.client(functions.channels.GetFullChannelRequest(channel=entity)),
                f"full info @{username}",
            )
            about = getattr(full.full_chat, "about", "") or ""
            subscribers = getattr(full.full_chat, "participants_count", None) or subscribers
        except FloodWaitPause:
            raise
        except Exception as exc:
            log.debug("Could not read full info for @%s: %s", username, exc)

        posts: list[str] = []
        post_dates: list[datetime] = []
        try:
            messages = await self._call(
                lambda: self.client.get_messages(entity, limit=30),
                f"messages @{username}",
            )
            for message in messages or []:
                body = getattr(message, "message", None)
                if body:
                    posts.append(body)
                date = getattr(message, "date", None)
                if date is not None:
                    post_dates.append(date)
        except FloodWaitPause:
            raise
        except Exception as exc:
            log.debug("Could not read messages for @%s: %s", username, exc)

        language = detect_language(title=title, about=about, posts=posts)
        classification = await self.classifier.classify(
            title=title,
            about=about,
            posts=posts,
            language=language.code,
        )

        last_post_at = max(post_dates).isoformat() if post_dates else None
        content = "\n\n".join(posts)[:12000]
        payload = classification.as_json()
        payload["language"] = language.as_dict()
        return {
            "channel_id": int(entity.id),
            "username": username,
            "title": title,
            "url": f"https://t.me/{username}",
            "language": language.code,
            "category": classification.category,
            "relevance": classification.relevance,
            "relevance_score": classification.relevance,
            "subscribers": subscribers,
            "description": about[:4000],
            "content": content,
            "source": source,
            "last_post_at": last_post_at,
            "posts_count": len(posts),
            "relevance_reason": classification.reason,
            "classification_json": json.dumps(payload, ensure_ascii=False),
        }

    async def _scan_related(self, entity: Any, item: dict, depth: int) -> None:
        """Crawl links from recent posts and Telegram recommendations."""
        next_scan = self.settings.link_depth > depth + 1
        username = item.get("username") or ""

        if self.settings.enable_link_crawl:
            links = extract_usernames(item.get("content") or "")
            for linked in links[: max(0, self.settings.max_links_per_channel)]:
                if linked.casefold() == username.casefold():
                    continue
                await self._consider_username(
                    linked,
                    f"linked from @{username}",
                    depth=depth + 1,
                    scan_related=next_scan,
                )
                await asyncio.sleep(max(0.0, self.settings.request_delay))

        if self.settings.enable_recommendations and self.settings.max_recommendations > 0:
            try:
                result = await self._call(
                    lambda: self.client(
                        functions.channels.GetChannelRecommendationsRequest(channel=entity)
                    ),
                    f"recommendations @{username}",
                )
            except FloodWaitPause:
                raise
            except Exception as exc:
                log.debug("Recommendations unavailable for @%s: %s", username, exc)
                return

            chats = getattr(result, "chats", None)
            if chats is None and isinstance(result, (list, tuple)):
                chats = result
            for chat in list(chats or [])[: self.settings.max_recommendations]:
                if await self._should_stop_for_limit():
                    break
                if is_public_broadcast(chat):
                    await self._consider_entity(
                        chat,
                        f"recommendations: @{username}",
                        depth=depth + 1,
                        scan_related=False,
                    )
                    await asyncio.sleep(max(0.0, self.settings.request_delay))

    # ------------------------------------------------------------- Telegram
    async def _call(self, factory: Callable[[], Awaitable[Any]], context: str = "") -> Any:
        retries = 0
        while True:
            try:
                return await factory()
            except errors.FloodWaitError as exc:
                self._stats.flood_waits += 1
                seconds = int(getattr(exc, "seconds", 0) or 0)
                if seconds > self.settings.max_flood_wait:
                    raise FloodWaitPause(seconds)
                log.warning("FloodWait %ss for %s; sleeping.", seconds, context)
                await asyncio.sleep(seconds + 2)
            except (errors.ServerError, ConnectionError, asyncio.TimeoutError, OSError) as exc:
                retries += 1
                if retries > 2:
                    raise
                log.warning("Temporary Telegram error for %s: %s; retry %s/2", context, exc, retries)
                await asyncio.sleep(2 * retries)


async def default_plan(settings: Settings) -> list[str]:
    plan = list(all_queries(include_catalogs=False, include_extras=True))
    if settings.query_limit and settings.query_limit > 0:
        plan = plan[: settings.query_limit]
    return plan
