"""Structured, extensible search-query catalogue.

The dictionary is deliberately data-driven: adding a new topic group (or a
few phrases to an existing group) does not require changing the discovery
engine.  Every group carries both Russian and English phrases.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class QueryGroup:
    key: str
    title_ru: str
    title_en: str
    queries_ru: tuple[str, ...]
    queries_en: tuple[str, ...]

    def queries(self, language: str = "all") -> tuple[str, ...]:
        language = language.lower()
        if language == "ru":
            return self.queries_ru
        if language == "en":
            return self.queries_en
        return self.queries_ru + self.queries_en


# A. YouTube -----------------------------------------------------------------
YOUTUBE = QueryGroup(
    key="youtube",
    title_ru="YouTube",
    title_en="YouTube",
    queries_ru=(
        "SEO для YouTube канала",
        "как увеличить просмотры YouTube",
        "удержание аудитории YouTube",
        "CTR обложки YouTube",
        "источники трафика YouTube",
        "продвижение YouTube канала",
        "алгоритмы рекомендаций YouTube",
        "рост YouTube канала просмотры",
        "thumbnail CTR YouTube",
    ),
    queries_en=(
        "YouTube channel SEO",
        "how to get YouTube views",
        "YouTube audience retention",
        "YouTube thumbnail CTR",
        "YouTube traffic sources",
        "YouTube channel growth strategy",
        "YouTube recommendation algorithm growth",
        "YouTube audience acquisition",
    ),
)

# B. YouTube automation -------------------------------------------------------
YOUTUBE_AUTOMATION = QueryGroup(
    key="youtube_automation",
    title_ru="YouTube Automation",
    title_en="YouTube Automation",
    queries_ru=(
        "автоматизация YouTube",
        "ютуб автоматизация",
        "автоматизация ютуб канала",
        "безликий YouTube канал автоматизация",
        "конвейер производства YouTube видео",
        "массовое производство видео YouTube канал",
        "автоматизация производства роликов для YouTube",
        "YouTube канал без лица производство контента",
        "создание faceless YouTube каналов",
    ),
    queries_en=(
        "YouTube Automation",
        "Faceless YouTube",
        "Faceless YouTube channel",
        "YouTube faceless channel automation",
        "YouTube content production workflow",
        "automated YouTube video production",
        "faceless YouTube channel business",
        "YouTube channel content factory",
        "YouTube Automation Business",
        "Automated YouTube",
        "Automated YouTube channel",
        "YouTube automation workflow",
        "faceless YouTube channel production",
        "YouTube channel automation",
    ),
)

# C. AI video generation ----------------------------------------------------
AI = QueryGroup(
    key="ai",
    title_ru="Генерация видео с ИИ",
    title_en="AI video generation",
    queries_ru=(
        "генерация видео нейросетью",
        "создание видео с помощью нейросети",
        "нейросети для генерации видео",
        "генерация роликов из текста ИИ",
        "генерация видео из изображения ИИ",
        "Runway генерация видео",
        "Kling генерация видео",
        "Sora генерация видео",
        "Veo генерация видео",
        "Pika генерация видео",
        "AI аватары для видео",
        "нейросетевой видеомонтаж",
        "автоматизация создания AI видео",
    ),
    queries_en=(
        "AI video generation",
        "text to video AI workflow",
        "image to video AI generator",
        "Runway AI video generation tutorial",
        "Kling AI video generation workflow",
        "Sora video generation workflow",
        "Veo AI video production",
        "Pika AI video creator",
        "AI avatar video production",
        "AI video editing workflow",
    ),
)

# D. AI automation -----------------------------------------------------------
AI_AUTOMATION = QueryGroup(
    key="ai_automation",
    title_ru="AI Automation",
    title_en="AI Automation",
    queries_ru=(
        "автоматизация YouTube производства через AI",
        "автоматизация создания YouTube видео нейросетью",
        "автоматизация faceless YouTube канала",
        "автоматизация публикации видео YouTube",
        "AI workflow для YouTube канала",
        "автоматизация генерации и монтажа видео",
    ),
    queries_en=(
        "YouTube channel AI automation workflow",
        "automated faceless YouTube production",
        "AI workflow for YouTube video production",
        "automate YouTube video publishing",
        "AI video automation",
        "automated AI video editing and publishing",
    ),
)

# E. Automation tools / integrations -----------------------------------------
AUTOMATION_TOOLS = QueryGroup(
    key="automation_tools",
    title_ru="Инструменты автоматизации",
    title_en="Automation tools",
    queries_ru=(
        "n8n автоматизация YouTube канала",
        "Make.com автоматизация YouTube видео",
        "n8n публикация видео YouTube",
        "автоматизация YouTube через API",
        "связка нейросетей для производства видео",
    ),
    queries_en=(
        "n8n YouTube channel automation",
        "Make.com YouTube video workflow",
        "automate YouTube publishing with API",
        "AI video production automation workflow",
    ),
)

# F. Content creation / editing ----------------------------------------------
CONTENT = QueryGroup(
    key="content",
    title_ru="Создание и монтаж контента",
    title_en="Content creation and editing",
    queries_ru=(
        "AI видеомонтаж для YouTube",
        "создание YouTube Shorts нейросетью",
        "AI сценарии для YouTube видео",
        "AI озвучка для YouTube роликов",
        "обложки и CTR YouTube канала",
        "автоматизация монтажа YouTube Shorts",
    ),
    queries_en=(
        "AI video editing",
        "AI scripts for YouTube videos",
        "AI voiceover for YouTube channel",
        "YouTube thumbnail design and CTR",
        "automated YouTube Shorts editing",
        "faceless YouTube video production workflow",
    ),
)

# G. Adjacent business / marketing topics ------------------------------------
MARKETING = QueryGroup(
    key="marketing",
    title_ru="Смежные направления",
    title_en="Adjacent business topics",
    queries_ru=(
        "трафик на YouTube канал",
        "SEO продвижение YouTube видео",
        "CTR обложки и заголовка YouTube",
        "удержание зрителей YouTube аналитика",
        "источники просмотров YouTube",
        "рост просмотров YouTube канал",
    ),
    queries_en=(
        "YouTube traffic growth strategy",
        "YouTube SEO and channel growth",
        "YouTube audience retention analytics",
        "YouTube impressions click through rate",
        "YouTube thumbnail title CTR optimization",
        "YouTube traffic source analysis",
    ),
)

QUERY_GROUPS: tuple[QueryGroup, ...] = (
    YOUTUBE,
    YOUTUBE_AUTOMATION,
    AI,
    AI_AUTOMATION,
    AUTOMATION_TOOLS,
    CONTENT,
    MARKETING,
)

# Catalog/index queries.  Telegram has no complete public directory API, so
# these queries are used to find catalog posts and their outgoing channel links.
CATALOG_QUERIES_RU: tuple[str, ...] = (
    "каталог телеграм каналов",
    "каталог telegram каналов",
    "подборка телеграм каналов",
    "полезные телеграм каналы",
    "топ телеграм каналов",
    "база телеграм каналов",
    "индекс телеграм каналов",
    "telegram каталог",
    "каналы про автоматизацию YouTube",
    "каналы про генерацию видео нейросетью",
    "каналы про трафик YouTube",
    "tgstat",
    "telemetr",
)

CATALOG_QUERIES_EN: tuple[str, ...] = (
    "telegram channel directory",
    "telegram channels list",
    "best telegram channels",
    "telegram channel catalog",
    "list of telegram channels",
    "YouTube automation telegram channels",
    "AI video generation telegram channels",
    "YouTube traffic growth telegram channels",
    "telegram channel index",
)

EXTRA_DISCOVERY_QUERIES: tuple[str, ...] = (
    "YouTube automation channel",
    "faceless YouTube production workflow",
    "AI video generation channel",
    "AI видео генерация YouTube",
    "трафик и продвижение YouTube канала",
    "n8n YouTube automation workflow",
)


def _dedupe(items: Iterable[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        value = " ".join(str(item).split())
        if not value:
            continue
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return tuple(result)


def group_by_key(key: str) -> QueryGroup | None:
    for group in QUERY_GROUPS:
        if group.key.casefold() == key.casefold():
            return group
    return None


def query_groups() -> tuple[QueryGroup, ...]:
    return QUERY_GROUPS


def queries_for_group(key: str, language: str = "all") -> tuple[str, ...]:
    group = group_by_key(key)
    if not group:
        return ()
    return _dedupe(group.queries(language))


def core_queries(language: str = "all") -> tuple[str, ...]:
    items: list[str] = []
    for group in QUERY_GROUPS:
        items.extend(group.queries(language))
    return _dedupe(items)


def catalog_queries(language: str = "all") -> tuple[str, ...]:
    if language == "ru":
        return _dedupe(CATALOG_QUERIES_RU)
    if language == "en":
        return _dedupe(CATALOG_QUERIES_EN)
    return _dedupe(CATALOG_QUERIES_RU + CATALOG_QUERIES_EN)


def all_queries(
    language: str = "all",
    include_catalogs: bool = False,
    include_extras: bool = True,
) -> tuple[str, ...]:
    items: list[str] = list(core_queries(language))
    if include_catalogs:
        items.extend(catalog_queries(language))
    if include_extras:
        items.extend(EXTRA_DISCOVERY_QUERIES)
    return _dedupe(items)


def build_default_plan(
    language: str = "all",
    include_catalogs: bool = False,
    limit: int = 0,
) -> list[str]:
    """Return the default search plan, de-duplicated and optionally capped."""
    plan = list(all_queries(language=language, include_catalogs=include_catalogs))
    if limit and limit > 0:
        plan = plan[:limit]
    return plan


def query_stats() -> dict[str, int]:
    stats = {
        "groups": len(QUERY_GROUPS),
        "core": len(core_queries()),
        "catalogs": len(catalog_queries()),
        "extras": len(EXTRA_DISCOVERY_QUERIES),
    }
    stats["total"] = len(all_queries())
    return stats
