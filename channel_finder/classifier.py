"""Context-aware channel classification.

The classifier looks at the channel title, its description and up to 30 recent
posts. A channel only qualifies when specific target terms recur in its posts;
title and description help explain the result but cannot pass the specialization
gate on their own.

Categories:
    Основной       - YouTube automation, AI video generation, YouTube traffic
    Смежный        - practical tools for YouTube or AI video production
    Периодический  - some target posts, but not enough to prove specialization
    Нерелевантный  - no meaningful connection to the target topics

The rule-based classifier is fully offline.  An optional LLM can be plugged in
for borderline cases (see ``llm.py``); the offline result remains the fallback.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

CATEGORY_MAIN = "Основной"
CATEGORY_ADJACENT = "Смежный"
CATEGORY_PERIODIC = "Периодический"
CATEGORY_IRRELEVANT = "Нерелевантный"
CATEGORIES = (CATEGORY_MAIN, CATEGORY_ADJACENT, CATEGORY_PERIODIC, CATEGORY_IRRELEVANT)

# This bot targets channel specialization in these three areas.  The broader
# legacy groups below remain in the diagnostics, but cannot qualify a channel
# by themselves.
CORE_GROUPS = ("youtube_automation", "ai_video", "youtube_traffic")
ADJACENT_GROUPS = ("creator_tools",)

GROUP_LABELS = {
    "youtube": "YouTube",
    "youtube_automation": "YouTube Automation",
    "ai_automation": "AI Automation",
    "ai_video": "AI video generation",
    "youtube_traffic": "YouTube traffic and growth",
    "creator_tools": "tools for YouTube and AI video production",
    "ai": "AI / нейросети",
    "automation_tools": "инструменты автоматизации",
    "content": "создание и монтаж контента",
    "marketing": "маркетинг и онлайн-бизнес",
    "offtopic": "другая тематика",
}

# term -> weight.  A trailing '*' marks an intentional Russian stem.
GROUP_TERMS: dict[str, dict[str, float]] = {
    "youtube": {
        "youtube": 2.5,
        "ютуб*": 2.5,
        "ютьюб*": 2.5,
        "youtube канал*": 3.0,
        "youtube growth": 4.0,
        "youtube marketing": 4.0,
        "youtube monetization": 4.0,
        "youtube seo": 4.0,
        "youtube shorts": 3.0,
        "youtube creator*": 3.0,
        "youtube strategy": 3.0,
        "youtube business": 3.0,
        "youtube promotion*": 3.0,
        "youtuber*": 2.0,
        "youtube контент*": 2.5,
        "youtube видео": 2.0,
        "ютуб видео": 2.0,
        "продвижен* youtube": 4.0,
        "монетизац* youtube": 4.0,
        "монетизац* ютуб*": 4.0,
        "развити* youtube": 4.0,
        "заработ* на youtube": 4.0,
        "заработ* на ютуб*": 4.0,
        "создани* youtube": 4.0,
        "создани* ютуб*": 4.0,
        "ютуб канал*": 3.0,
        "ютуб шортс": 3.0,
        "ютуб shorts": 3.0,
        "стратеги* ютуб*": 3.0,
        "ютуб бизнес": 3.0,
        "youtube для бизнеса": 3.0,
        "обучени* youtube": 3.0,
        "youtube для новичков": 3.0,
    },
    "youtube_automation": {
        "youtube automation": 6.0,
        "faceless youtube": 5.0,
        "youtube channel automation": 6.0,
        "faceless youtube channel*": 5.0,
        "youtube passive income": 4.0,
        "automated youtube": 4.0,
        "youtube cash cow": 5.0,
        "cash cow youtube": 5.0,
        "автоматизац* youtube": 6.0,
        "автоматизац* ютуб*": 6.0,
        "безлик* youtube": 5.0,
        "безлик* ютуб*": 5.0,
        "безлик* youtube канал*": 5.0,
        "безлик* ютуб канал*": 5.0,
        "youtube канал* без лица": 5.0,
        "ютуб канал* без лица": 5.0,
        "создани* youtube канал* под ключ": 5.0,
        "автоматизац* youtube канал*": 6.0,
        "ютуб автоматизац*": 6.0,
        "пассивн* доход* на youtube канал*": 4.0,
    },
    "ai": {
        "artificial intelligence": 3.5,
        "ai": 1.0,
        "ии": 1.0,
        "ai tools": 3.0,
        "ai tool": 2.5,
        "ai news": 2.5,
        "chatgpt": 2.5,
        "claude ai": 2.5,
        "claude": 1.5,
        "gemini ai": 2.5,
        "gemini": 1.5,
        "midjourney": 2.5,
        "runway ai": 2.5,
        "runway": 1.5,
        "kling ai": 2.5,
        "kling": 1.5,
        "sora ai": 3.0,
        "sora": 1.5,
        "ai video generator": 3.5,
        "ai content creation": 3.5,
        "ai video": 3.0,
        "ai image*": 2.5,
        "ai art": 2.0,
        "generative ai": 3.0,
        "llm": 2.0,
        "prompt engineering": 3.0,
        "prompt*": 1.2,
        "openai": 2.0,
        "gpt": 1.5,
        "stable diffusion": 2.5,
        "machine learning": 2.5,
        "нейросет*": 2.5,
        "искусственн* интеллект*": 3.5,
        "генерац* видео": 3.0,
        "генерац* изображени*": 3.0,
        "генерац* картин*": 2.5,
        "ai для создани* контент*": 3.5,
        "нейросет* для видео": 3.0,
        "нейросет* для контент*": 3.0,
        "нейросет* для бизнес*": 2.5,
        "нейросет* обучени*": 2.5,
        "промпт*": 1.5,
        "промпт инжиниринг": 3.0,
        "ai инструмент*": 3.0,
        "ai новост*": 2.5,
        "chatgpt на русском": 2.5,
        "chatgpt промпт*": 2.5,
        "midjourney на русском": 2.5,
        "sora видео": 2.5,
        "нейрокартин*": 2.0,
        "нейросет* для маркетинг*": 2.5,
        "ai контент*": 2.5,
    },
    "ai_automation": {
        "ai automation": 6.0,
        "ai agent*": 4.5,
        "agentic ai": 4.0,
        "ai agent automation": 6.0,
        "workflow automation": 4.0,
        "business automation": 3.5,
        "no code automation": 3.5,
        "automation tools": 2.5,
        "ai workflow*": 4.0,
        "ai content automation": 6.0,
        "ai video automation": 6.0,
        "automate content creation": 5.0,
        "business process automation": 4.0,
        "ai automation agency": 5.0,
        "ai automation tool*": 4.0,
        "автоматизац* бизнес*": 4.0,
        "автоматизац* процесс*": 4.0,
        "автоматизац* работ*": 3.5,
        "автоматизац* контент*": 6.0,
        "автоматизац* маркетинг*": 4.0,
        "автоматизац* продаж*": 3.5,
        "автоматизац* youtube через ai": 6.0,
        "создани* видео с помощью ai": 5.0,
        "ai для автоматизац*": 4.0,
        "агент* искусственн* интеллект*": 4.0,
        "нейросет* автоматизац*": 4.0,
        "автоматизац* рутин*": 3.0,
        "автоматизац* бизнес-процесс*": 4.0,
        "автоматизац*": 1.5,
    },
    "automation_tools": {
        "n8n": 4.0,
        "make.com": 4.0,
        "zapier": 4.0,
        "activepieces": 3.5,
        "pipedream": 3.5,
        "airtable": 2.5,
        "notion": 2.0,
        "telegram automation": 4.0,
        "chatgpt automation": 3.0,
        "api automation": 3.0,
        "workflow integration*": 3.0,
        "no-code integration*": 3.0,
        "low-code automation": 3.0,
        "webhook*": 2.0,
        "n8n workflow*": 4.0,
        "интеграц* сервис*": 3.0,
        "автоматизац* через api": 3.0,
        "автоматизац* telegram": 3.5,
        "автоматизац* notion": 3.0,
        "автоматизац* airtable": 3.0,
        "связк* сервис*": 2.5,
        "webhook автоматизац*": 3.0,
        "low-code автоматизац*": 3.0,
        "no-code автоматизац*": 3.0,
        "make.com автоматизац*": 3.5,
        "zapier автоматизац*": 3.5,
        "интеграц*": 1.2,
    },
    "content": {
        "video editing": 3.5,
        "ai video editing": 4.0,
        "video production": 3.5,
        "content factory": 3.5,
        "content creation": 3.0,
        "short form content": 3.5,
        "reels automation": 4.0,
        "shorts automation": 4.0,
        "capcut": 2.5,
        "davinci resolve": 2.5,
        "premiere pro": 2.5,
        "faceless content": 3.0,
        "mass video production": 3.5,
        "automated video editing": 4.0,
        "content creation workflow": 3.0,
        "short form video": 3.0,
        "reels creation": 3.0,
        "shorts creation": 3.0,
        "video content factory": 3.5,
        "видеомонтаж*": 3.5,
        "монтаж* видео": 3.5,
        "создани* ролик*": 3.0,
        "автоматическ* монтаж*": 4.0,
        "массов* создани* видео": 3.5,
        "производств* контент*": 3.5,
        "создани* контент*": 2.5,
        "контент для соцсет*": 2.5,
        "контент-фабрик*": 3.5,
        "фабрик* контент*": 3.0,
        "монтаж* reels": 3.5,
        "монтаж* shorts": 3.5,
        "создани* рилс": 3.0,
        "создани* шортс": 3.0,
        "видео для tiktok": 3.0,
        "нейросетев* монтаж*": 4.0,
        "ai видеомонтаж*": 4.0,
        "создани* видео с нуля": 3.0,
        "сценари* для видео": 2.5,
        "контент*": 1.0,
        "видео": 0.6,
        "photoshop": 2.5,
        "фотошоп*": 2.5,
        "after effects": 2.5,
        "figma": 2.0,
        "дизайн*": 1.5,
        "графическ* дизайн*": 2.5,
        "motion design": 2.5,
        "моушн* дизайн*": 2.5,
        "цветокоррекц*": 2.0,
        "анимац*": 1.2,
        "blender": 2.0,
        "3d графика": 2.0,
        "видеопродакшн*": 2.5,
        "видеопродакшен*": 2.5,
    },
    "marketing": {
        "digital marketing": 3.0,
        "affiliate marketing": 3.0,
        "online business": 2.5,
        "creator economy": 3.0,
        "passive income": 2.5,
        "online entrepreneurship": 2.5,
        "content marketing": 2.5,
        "digital products": 2.5,
        "content creator business": 2.5,
        "digital product business": 2.5,
        "social media marketing": 2.5,
        "personal brand": 2.0,
        "monetize content": 2.5,
        "online course business": 2.5,
        "creator monetization": 2.5,
        "заработ* в интернет*": 3.0,
        "онлайн-бизнес*": 2.5,
        "партн* маркетинг*": 3.0,
        "контент-маркетинг*": 2.5,
        "цифров* продукт*": 2.5,
        "пассивн* доход*": 2.5,
        "удаленн* работ*": 1.5,
        "фриланс*": 1.5,
        "создани* digital-продукт*": 2.5,
        "инфобизнес*": 2.0,
        "продвижен* в соцсет*": 2.5,
        "маркетинг в телеграм*": 2.5,
        "монетизац* контент*": 2.5,
        "личн* бренд*": 2.0,
        "запуск онлайн-школ*": 2.5,
        "маркетинг*": 1.0,
        "бизнес*": 0.5,
        "заработ*": 1.0,
        "seo": 3.0,
        "поисков* оптимизац*": 3.0,
        "поисков* продвижен*": 3.0,
        "яндекс директ": 3.0,
        "google ads": 3.0,
        "гугл реклам*": 2.5,
        "таргет*": 2.0,
        "трафик*": 1.5,
        "воронк*": 2.0,
        "конверси*": 1.5,
        "веб-аналитик*": 2.5,
    },
    # Specific target terms.  General AI, automation, editing, or marketing
    # mentions intentionally do not qualify unless they describe these tasks.
    "ai_video": {
        "ai video generation": 5.0,
        "ai video generator": 5.0,
        "text to video": 4.5,
        "image to video": 4.5,
        "video generation workflow": 5.0,
        "runway video generation": 4.5,
        "kling video generation": 4.5,
        "sora video generation": 4.5,
        "veo video generation": 4.5,
        "pika video generation": 4.5,
        "ai avatar video": 4.0,
        "ai generated video": 5.0,
        "нейросет* для генерац* видео": 5.0,
        "генерац* видео нейросет*": 5.0,
        "создани* видео с помощью ai": 5.0,
        "создани* видео с помощью нейросет*": 5.0,
        "генерац* ролик* ai": 4.5,
        "runway генерац* видео": 4.5,
        "kling генерац* видео": 4.5,
        "sora генерац* видео": 4.5,
        "veo генерац* видео": 4.5,
        "pika генерац* видео": 4.5,
        "ai аватар* видео": 4.0,
        "нейросетев* видеомонтаж*": 4.0,
    },
    "youtube_traffic": {
        "youtube seo": 5.0,
        "youtube growth": 5.0,
        "youtube traffic": 5.0,
        "youtube audience retention": 5.0,
        "youtube thumbnail ctr": 5.0,
        "youtube click through rate": 5.0,
        "youtube recommendation algorithm": 4.5,
        "youtube traffic source*": 4.5,
        "get more youtube views": 4.5,
        "youtube channel growth": 5.0,
        "youtube impressions": 4.0,
        "youtube title optimization": 4.5,
        "seo для youtube": 5.0,
        "продвижен* youtube канал*": 5.0,
        "продвижен* ютуб канал*": 5.0,
        "трафик* на youtube": 4.5,
        "трафик* на ютуб": 4.5,
        "источник* трафик* youtube": 4.5,
        "источник* просмотров youtube": 4.5,
        "удержан* аудитори* youtube": 5.0,
        "удержан* зрител* youtube": 5.0,
        "обложк* youtube ctr": 5.0,
        "ctr обложк* youtube": 5.0,
        "алгоритм* рекомендац* youtube": 4.5,
        "увелич* просмотры youtube": 4.5,
        "рост* youtube канал* просмот*": 5.0,
    },
    "creator_tools": {
        "youtube thumbnail": 4.0,
        "youtube video script": 4.0,
        "ai voiceover for youtube": 4.0,
        "youtube shorts editing": 4.0,
        "youtube video editing workflow": 4.0,
        "youtube production workflow": 4.0,
        "youtube automation workflow": 4.5,
        "ai video editing workflow": 4.0,
        "обложк* youtube": 4.0,
        "сценари* youtube видео": 4.0,
        "озвучк* youtube видео": 4.0,
        "монтаж* youtube shorts": 4.0,
        "монтаж* youtube видео": 4.0,
        "производств* youtube видео": 4.0,
        "workflow для youtube канал*": 4.0,
    },
    "offtopic": {
        "новост*": 1.2,
        "news": 1.2,
        "политик*": 1.5,
        "выборы": 1.2,
        "выборов": 1.2,
        "войн*": 1.5,
        "арми*": 1.2,
        "футбол*": 1.5,
        "спорт*": 1.2,
        "криптовалют*": 1.2,
        "биткоин*": 1.2,
        "трейдинг*": 1.2,
        "инвестиц*": 1.0,
        "ставк*": 1.2,
        "казино*": 1.5,
        "гороскоп*": 1.2,
        "погод*": 1.0,
        "знакомств*": 1.2,
        "18+": 1.5,
        "секс*": 1.5,
        "порн*": 1.5,
        "мем*": 0.8,
        "юмор*": 0.8,
    },
}

# Terms that are too generic to prove the channel's topic on their own.  A
# medical channel that embeds YouTube links or a news channel that uses the
# word "контент"/"бизнес" must not become a YouTube/AI channel because of it.
# Phrases containing these words (e.g. "заработок на youtube") stay strong.
WEAK_TERMS: frozenset[str] = frozenset(
    {
        "youtube",
        "ютуб*",
        "ютьюб*",
        "ai",
        "ии",
        "контент*",
        "видео",
        "маркетинг*",
        "бизнес*",
        "заработ*",
        "интеграц*",
        "автоматизац*",
    }
)

# In a channel title even a bare "YouTube"/"AI" is an identity signal.  Only
# completely generic words stay weak there.
WEAK_TITLE_TERMS: frozenset[str] = frozenset({"видео", "контент*"})

_CYRILLIC = re.compile(r"[а-яё]", re.I)
_HYPHENS = re.compile(r"[-–—]")


def _token_pattern(token: str) -> str:
    """Build a regex for one term token (handles Russian stems and hyphens)."""
    token = token.casefold().replace("ё", "е")
    chunks = _HYPHENS.split(token)
    if len(chunks) > 1:
        parts = []
        for idx, chunk in enumerate(chunks):
            if idx:
                parts.append(r"[-\s]*")
            parts.append(_token_pattern(chunk))
        return "".join(parts)
    if token.endswith("*"):
        base = token[:-1]
        endings = r"[а-яе]*" if _CYRILLIC.search(base) else r"[a-z]*"
        return re.escape(base) + endings
    return re.escape(token)


def _term_pattern(term: str) -> str:
    normalized = " ".join(term.casefold().replace("ё", "е").split())
    pieces = [p for p in normalized.split(" ") if p]
    if not pieces:
        return r"(?!x)x"
    body = r"[\s\-_]+".join(_token_pattern(p) for p in pieces)
    return r"(?<![a-zа-яе0-9_])" + body + r"(?![a-zа-яе0-9_])"


_COMPILED_TERMS: dict[str, dict[str, tuple[re.Pattern, float]]] = {}
for _group, _terms in GROUP_TERMS.items():
    _COMPILED_TERMS[_group] = {
        term: (re.compile(_term_pattern(term), re.I), weight)
        for term, weight in _terms.items()
    }


_LINK_RE = re.compile(r"(?:https?://|www\.|t\.me/|telegram\.me/)\S+", re.I)


def _normalize_text(text: str | None) -> str:
    if not text:
        return ""
    # Links contribute brand noise ("https://youtube.com/..." is not a channel
    # about YouTube).  Bare tool domains such as ``make.com`` are kept.
    text = _LINK_RE.sub(" ", text)
    return text.casefold().replace("ё", "е")


def _count_terms(
    text: str, group: str, *, in_title: bool = False
) -> tuple[float, float, dict[str, int]]:
    """Return (all evidence, strong evidence, per-term counts) for one group.

    Title terms are treated more generously: a channel called "PRO YouTube" or
    "Нейросети" is about the topic by definition, while the same bare word in
    random posts only proves an incidental mention.
    """
    normalized = _normalize_text(text)
    weak = WEAK_TITLE_TERMS if in_title else WEAK_TERMS
    raw = 0.0
    strong = 0.0
    matches: dict[str, int] = {}
    for term, (pattern, weight) in _COMPILED_TERMS[group].items():
        count = len(pattern.findall(normalized))
        if count:
            matches[term] = count
            contribution = weight * min(count, 6)
            raw += contribution
            if term not in weak:
                strong += contribution
    return raw, strong, matches


@dataclass
class GroupEvidence:
    title_raw: float = 0.0
    about_raw: float = 0.0
    post_raw: float = 0.0
    title_strong_raw: float = 0.0
    about_strong_raw: float = 0.0
    post_strong_raw: float = 0.0
    post_presence: int = 0
    post_strong_presence: int = 0
    title_matches: dict[str, int] = field(default_factory=dict)
    about_matches: dict[str, int] = field(default_factory=dict)
    post_matches: dict[str, int] = field(default_factory=dict)

    @property
    def score(self) -> float:
        # Title is the strongest signal, description is next, posts add
        # frequency and a density bonus.
        return (
            min(30.0, self.title_raw * 5.0)
            + min(24.0, self.about_raw * 2.5)
            + min(26.0, self.post_raw * 1.4)
        )

    @property
    def strong_score(self) -> float:
        """Score built only from specific terms (no bare platform mentions)."""
        return (
            min(30.0, self.title_strong_raw * 5.0)
            + min(24.0, self.about_strong_raw * 2.5)
            + min(26.0, self.post_strong_raw * 1.4)
        )


@dataclass
class ClassificationResult:
    category: str
    relevance: int
    reason: str
    details: dict = field(default_factory=dict)
    confidence: float = 0.5
    used_llm: bool = False
    provider: str = "rules"

    def as_json(self) -> dict:
        return {
            "category": self.category,
            "relevance": self.relevance,
            "reason": self.reason,
            "confidence": round(self.confidence, 3),
            "provider": self.provider,
            "used_llm": self.used_llm,
            "details": self.details,
        }


def _top_terms(matches: dict[str, int], limit: int = 6) -> list[str]:
    return [term for term, _ in sorted(matches.items(), key=lambda item: (-item[1], item[0]))[:limit]]


def _fmt_terms(terms: Iterable[str], limit: int = 5) -> str:
    values = [term.replace("*", "") for term in terms if term != "видео" and term != "контент*"]
    return ", ".join(values[:limit])


def analyze_channel(
    title: str,
    about: str = "",
    posts: Iterable[str] | None = None,
) -> tuple[dict[str, GroupEvidence], dict]:
    """Return per-group evidence and aggregate metrics."""
    posts = [p for p in (posts or []) if p]
    evidence = {group: GroupEvidence() for group in GROUP_TERMS}

    for group in GROUP_TERMS:
        raw, strong, matches = _count_terms(title, group, in_title=True)
        evidence[group].title_raw = raw
        evidence[group].title_strong_raw = strong
        evidence[group].title_matches = matches

        raw, strong, matches = _count_terms(about, group)
        evidence[group].about_raw = raw
        evidence[group].about_strong_raw = strong
        evidence[group].about_matches = matches

    for post in posts:
        for group in GROUP_TERMS:
            raw, strong, matches = _count_terms(post, group)
            if raw <= 0:
                continue
            evidence[group].post_raw += raw
            evidence[group].post_strong_raw += strong
            evidence[group].post_presence += 1
            if strong > 0:
                evidence[group].post_strong_presence += 1
            for term, count in matches.items():
                evidence[group].post_matches[term] = evidence[group].post_matches.get(term, 0) + count

    posts_count = len(posts)
    any_topical_presence = sum(
        1
        for post in posts
        if any(
            _COMPILED_TERMS[group][term][0].search(_normalize_text(post))
            for group in CORE_GROUPS + ADJACENT_GROUPS
            for term in _COMPILED_TERMS[group]
        )
    )
    core_presence = 0
    adjacent_presence = 0
    strong_core_presence = 0
    strong_adjacent_presence = 0
    for post in posts:
        normalized = _normalize_text(post)
        core_hit = any(
            _COMPILED_TERMS[group][term][0].search(normalized)
            for group in CORE_GROUPS
            for term in _COMPILED_TERMS[group]
        )
        adjacent_hit = any(
            _COMPILED_TERMS[group][term][0].search(normalized)
            for group in ADJACENT_GROUPS
            for term in _COMPILED_TERMS[group]
        )
        strong_core_hit = any(
            _COMPILED_TERMS[group][term][0].search(normalized)
            for group in CORE_GROUPS
            for term in _COMPILED_TERMS[group]
            if term not in WEAK_TERMS
        )
        strong_adjacent_hit = any(
            _COMPILED_TERMS[group][term][0].search(normalized)
            for group in ADJACENT_GROUPS
            for term in _COMPILED_TERMS[group]
            if term not in WEAK_TERMS
        )
        core_presence += int(core_hit)
        adjacent_presence += int(adjacent_hit)
        strong_core_presence += int(strong_core_hit)
        strong_adjacent_presence += int(strong_adjacent_hit)

    metrics = {
        "posts_analyzed": posts_count,
        "topical_posts": any_topical_presence,
        "core_posts": core_presence,
        "adjacent_posts": adjacent_presence,
        "topic_density": round(any_topical_presence / posts_count, 3) if posts_count else 0.0,
        "core_density": round(core_presence / posts_count, 3) if posts_count else 0.0,
        "adjacent_density": round(adjacent_presence / posts_count, 3) if posts_count else 0.0,
        "strong_core_score": round(sum(evidence[g].strong_score for g in CORE_GROUPS), 3),
        "strong_adjacent_score": round(
            sum(evidence[g].strong_score for g in ADJACENT_GROUPS), 3
        ),
        "strong_core_density": round(strong_core_presence / posts_count, 3)
        if posts_count
        else 0.0,
        "strong_adjacent_density": round(strong_adjacent_presence / posts_count, 3)
        if posts_count
        else 0.0,
        "strong_topic_density": round(
            sum(
                1
                for post in posts
                if any(
                    _COMPILED_TERMS[group][term][0].search(_normalize_text(post))
                    for group in CORE_GROUPS + ADJACENT_GROUPS
                    for term in _COMPILED_TERMS[group]
                    if term not in WEAK_TERMS
                )
            )
            / posts_count,
            3,
        )
        if posts_count
        else 0.0,
    }
    return evidence, metrics


def classify_channel(
    title: str,
    about: str = "",
    posts: Iterable[str] | None = None,
) -> ClassificationResult:
    """Classify a channel using title, description and recent posts."""
    posts = [p for p in (posts or []) if p]
    evidence, metrics = analyze_channel(title, about, posts)

    group_scores = {group: ev.score for group, ev in evidence.items()}
    core_score = sum(group_scores[group] for group in CORE_GROUPS)
    adjacent_score = sum(group_scores[group] for group in ADJACENT_GROUPS)
    offtopic_score = group_scores["offtopic"]
    topical_score = core_score + adjacent_score

    title_core = any(evidence[group].title_matches for group in CORE_GROUPS)
    about_core = any(evidence[group].about_matches for group in CORE_GROUPS)
    title_adjacent = any(evidence[group].title_matches for group in ADJACENT_GROUPS)
    about_adjacent = any(evidence[group].about_matches for group in ADJACENT_GROUPS)

    strong_title_core = any(evidence[group].title_strong_raw > 0 for group in CORE_GROUPS)
    strong_about_core = any(evidence[group].about_strong_raw > 0 for group in CORE_GROUPS)
    strong_title_adjacent = any(
        evidence[group].title_strong_raw > 0 for group in ADJACENT_GROUPS
    )
    strong_about_adjacent = any(
        evidence[group].about_strong_raw > 0 for group in ADJACENT_GROUPS
    )

    topic_density = metrics["topic_density"]
    core_density = metrics["core_density"]
    strong_core_density = metrics["strong_core_density"]
    strong_adjacent_density = metrics["strong_adjacent_density"]
    strong_topical_score = metrics["strong_core_score"] + metrics["strong_adjacent_score"]

    # A channel that only has one incidental mention should not rise above
    # "periodic".  Density and field importance are part of the score.
    evidence_score = topical_score
    relevance_float = 0.0
    if evidence_score > 0:
        relevance_float = 100.0 * (1.0 - math.exp(-evidence_score / 30.0))
        relevance_float += min(8.0, topic_density * 12.0)
        relevance_float += min(6.0, core_density * 10.0)
    offtopic_penalty = 0.0
    if offtopic_score > 0:
        # Only penalise when the channel also lacks a strong topical signal.
        offtopic_penalty = min(24.0, offtopic_score * (0.45 if topical_score > 28 else 1.15))
        relevance_float -= offtopic_penalty
    relevance = max(0, min(100, int(round(relevance_float))))

    offtopic_dominance = (
        offtopic_score / (topical_score + offtopic_score)
        if (topical_score + offtopic_score) > 0
        else 0.0
    )

    category = CATEGORY_IRRELEVANT
    reason_parts: list[str] = []

    posts_analyzed = metrics["posts_analyzed"]
    required_core_posts = max(3, math.ceil(posts_analyzed * 0.20))
    required_adjacent_posts = max(3, math.ceil(posts_analyzed * 0.15))
    strong_core_posts = round(strong_core_density * posts_analyzed)
    strong_adjacent_posts = round(strong_adjacent_density * posts_analyzed)
    enough_recent_posts = posts_analyzed >= 8

    if (
        relevance >= 58
        and core_score >= 20
        and core_score >= adjacent_score * 0.75
        # A title or description alone is not proof of specialization. Require
        # repeated, specific evidence in the recent post sample.
        and enough_recent_posts
        and strong_core_posts >= required_core_posts
        and strong_core_density >= 0.20
        and offtopic_dominance < 0.40
    ):
        category = CATEGORY_MAIN
        reason_parts.append("регулярные публикации по YouTube-автоматизации, AI-видео или трафику")
    elif (
        relevance >= 35
        and adjacent_score >= 10
        and enough_recent_posts
        and strong_adjacent_posts >= required_adjacent_posts
        and strong_adjacent_density >= 0.15
        and offtopic_dominance < 0.55
    ):
        category = CATEGORY_ADJACENT
        reason_parts.append("регулярные практические инструменты для YouTube или AI-видео")
    elif (
        relevance >= 40
        and strong_topical_score >= 6
        and (
            strong_core_density >= 0.15
            or strong_adjacent_density >= 0.30
            or strong_title_core
            or strong_about_core
            or strong_title_adjacent
            or strong_about_adjacent
        )
        and offtopic_dominance < 0.60
    ):
        category = CATEGORY_PERIODIC
        reason_parts.append("основная тема другая, но есть регулярные тематические публикации")
    else:
        category = CATEGORY_IRRELEVANT
        if offtopic_dominance >= 0.82 and offtopic_score > 0:
            reason_parts.append("преобладает другая тематика")
        elif not enough_recent_posts:
            reason_parts.append("недостаточно последних публикаций для проверки специализации")
        elif strong_topical_score < 6:
            reason_parts.append("тематические признаки слабые или разовые")
        elif topical_score < 7:
            reason_parts.append("недостаточно тематических признаков")
        else:
            reason_parts.append("тематические публикации слишком редкие для этой базы")

    details = {
        "group_scores": {key: round(value, 2) for key, value in group_scores.items()},
        "core_score": round(core_score, 2),
        "adjacent_score": round(adjacent_score, 2),
        "offtopic_score": round(offtopic_score, 2),
        "offtopic_penalty": round(offtopic_penalty, 2),
        "offtopic_dominance": round(offtopic_dominance, 3),
        **metrics,
        "matched": {
            group: {
                "title": _top_terms(evidence[group].title_matches),
                "about": _top_terms(evidence[group].about_matches),
                "posts": _top_terms(evidence[group].post_matches),
            }
            for group in GROUP_TERMS
            if any(
                (
                    evidence[group].title_matches,
                    evidence[group].about_matches,
                    evidence[group].post_matches,
                )
            )
        },
    }

    # Human-readable explanation.  Keep it compact but specific.
    matched_title_terms: list[str] = []
    matched_about_terms: list[str] = []
    for group in CORE_GROUPS + ADJACENT_GROUPS + ("offtopic",):
        matched_title_terms.extend(_top_terms(evidence[group].title_matches, 3))
        matched_about_terms.extend(_top_terms(evidence[group].about_matches, 3))
    if matched_title_terms:
        reason_parts.append("в названии: " + _fmt_terms(dict.fromkeys(matched_title_terms)))
    if matched_about_terms:
        reason_parts.append("в описании: " + _fmt_terms(dict.fromkeys(matched_about_terms)))
    if metrics["posts_analyzed"]:
        reason_parts.append(
            f"тематических постов: {metrics['topical_posts']}/{metrics['posts_analyzed']} "
            f"({metrics['topic_density']:.0%})"
        )
    if offtopic_score:
        reason_parts.append(f"признаки другой тематики: {offtopic_score:.1f}")

    reason = "; ".join(reason_parts) if reason_parts else "нет данных для классификации"
    if len(reason) > 900:
        reason = reason[:897] + "..."

    # Confidence is intentionally conservative for borderline cases.
    if category == CATEGORY_IRRELEVANT:
        confidence = 0.78 if topical_score < 5 or offtopic_dominance > 0.75 else 0.55
    else:
        confidence = min(
            0.95,
            0.42
            + min(0.35, evidence_score / 120.0)
            + min(0.15, topic_density * 0.3)
            + (0.08 if title_core or title_adjacent else 0.0),
        )

    return ClassificationResult(
        category=category,
        relevance=relevance,
        reason=reason,
        details=details,
        confidence=confidence,
    )


def should_consult_llm(result: ClassificationResult, classify_all: bool = False) -> bool:
    if classify_all:
        return True
    if result.confidence >= 0.72:
        return False
    details = result.details
    topical = details.get("core_score", 0) + details.get("adjacent_score", 0)
    return (
        topical >= 5
        or details.get("topic_density", 0) >= 0.03
        or details.get("offtopic_score", 0) > 0
    )


class ChannelClassifier:
    """Rule-based classifier with optional LLM refinement."""

    def __init__(self, llm: Any | None = None, classify_all: bool = False):
        self.llm = llm
        self.classify_all = classify_all

    async def classify(
        self,
        title: str,
        about: str = "",
        posts: Iterable[str] | None = None,
        language: str | None = None,
    ) -> ClassificationResult:
        posts = [p for p in (posts or []) if p]
        result = classify_channel(title, about, posts)
        # The LLM may explain borderline evidence, but it must not promote a
        # channel that failed the specialization gate above.
        if result.category in {CATEGORY_IRRELEVANT, CATEGORY_PERIODIC}:
            return result
        if self.llm is None or not should_consult_llm(result, self.classify_all):
            return result
        try:
            llm_result = await self.llm.classify(title, about, posts, language=language)
        except Exception:
            return result
        if not llm_result:
            return result
        return ClassificationResult(
            category=llm_result.category,
            relevance=llm_result.relevance,
            reason=f"LLM: {llm_result.reason} | правила: {result.reason}",
            details={**result.details, "rules_category": result.category, "rules_relevance": result.relevance},
            confidence=max(result.confidence, llm_result.confidence),
            used_llm=True,
            provider=llm_result.provider,
        )
