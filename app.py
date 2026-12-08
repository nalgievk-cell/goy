"""Telegram Channel Finder 2.0 — private local bot.

Run with:  python app.py
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import math
import re
import secrets

from telethon import TelegramClient
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, WebAppInfo
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from channel_finder import formatting
from channel_finder.classifier import (
    CATEGORY_ADJACENT,
    CATEGORY_MAIN,
    CATEGORY_PERIODIC,
    ChannelClassifier,
)
from channel_finder.config import Settings, settings
from channel_finder.database import Store
from channel_finder.discovery import DiscoveryEngine, RunStats
from channel_finder.llm import LLMClassifier
from channel_finder.maintenance import reclassify_existing
from channel_finder.queries import (
    build_default_plan,
    group_by_key,
    queries_for_group,
    query_groups,
    query_stats,
)

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=getattr(logging, settings.log_level, logging.INFO),
)
for noisy in ("httpx", "telethon.network", "telethon.client.updates"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("channel_finder")

store: Store
user_client: TelegramClient
classifier: ChannelClassifier
app_settings: Settings = settings

PAGE_SIZE = formatting.PAGE_SIZE

CATEGORY_KEY_TO_VALUE = {
    "all": None,
    "main": CATEGORY_MAIN,
    "adj": CATEGORY_ADJACENT,
    "per": CATEGORY_PERIODIC,
}
CATEGORY_LABELS = {
    "all": "все категории",
    "main": CATEGORY_MAIN,
    "adj": CATEGORY_ADJACENT,
    "per": CATEGORY_PERIODIC,
}
LANGUAGE_KEY_TO_VALUE = {"all": None, "ru": "RU", "en": "EN", "multi": "MULTI"}
LANGUAGE_LABELS = {"all": "любой язык", "ru": "RU", "en": "EN", "multi": "MULTI"}
SORT_KEY_TO_VALUE = {
    "rel": "relevance",
    "new": "new",
    "subs": "subscribers",
    "title": "title",
    "rand": "random",
}

_FIND_CACHE: dict[str, str] = {}


def clean_username(value: str) -> str:
    value = value.strip()
    value = re.sub(r"^https?://t\.me/(?:s/)?", "", value, flags=re.I)
    value = value.lstrip("@").split("/")[0].split("?")[0]
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{3,}", value):
        raise ValueError("Нужен публичный username, например @channelname или https://t.me/channelname")
    return value


def build_plan(args: list[str]) -> list[str]:
    language = "all"
    args = list(args)
    if args and args[0].casefold() in {"ru", "en"}:
        language = args.pop(0).casefold()
    if not args or args[0].casefold() in {"all", "default"}:
        return build_default_plan(
            language=language,
            # Generic channel directories create many link-only candidates.
            # Nearby discovery is performed from accepted channels and /seed.
            include_catalogs=False,
            limit=app_settings.query_limit,
        )
    if len(args) == 1:
        group = group_by_key(args[0])
        if group:
            return list(queries_for_group(group.key, language=language))
    return [" ".join(args).strip()]


def _parse_filters(args: list[str]) -> tuple[str, str, str]:
    """Parse /list-like arguments into (category key, language key, sort key)."""
    category, language, sort = "all", "all", "rel"
    for raw in args:
        value = raw.casefold().strip()
        if value in {"all", "все", "любой", "любые"}:
            category, language = "all", "all"
        elif value in CATEGORY_KEY_TO_VALUE:
            category = value
        elif value in {"основной", "основные"}:
            category = "main"
        elif value in {"смежный", "смежные"}:
            category = "adj"
        elif value in {"периодический", "периодические"}:
            category = "per"
        elif value in LANGUAGE_KEY_TO_VALUE:
            language = value
        elif value in {"русский", "русские"}:
            language = "ru"
        elif value in {"английский", "английские"}:
            language = "en"
        elif value in SORT_KEY_TO_VALUE:
            sort = value
        elif value in {"top", "топ", "relevance", "релевантность"}:
            sort = "rel"
        elif value in {"subscribers", "подписчики"}:
            sort = "subs"
        elif value in {"random", "случайно"}:
            sort = "rand"
    return category, language, sort


def _list_callback(category: str, language: str, sort: str, page: int) -> str:
    return f"lb|{category}|{language}|{sort}|{max(0, int(page))}"


def _list_keyboard(
    rows,
    category: str,
    language: str,
    sort: str,
    page: int,
    pages: int,
) -> InlineKeyboardMarkup:
    keyboard: list[list[InlineKeyboardButton]] = []

    for row in rows:
        username = row["username"] or ""
        if username:
            keyboard.append(
                [
                    InlineKeyboardButton(
                        f"▶ @{username}", url=f"https://t.me/{username}"
                    )
                ]
            )

    navigation = [
        InlineKeyboardButton(
            "◀" if page > 0 else "·",
            callback_data=_list_callback(category, language, sort, page - 1)
            if page > 0
            else "noop",
        ),
        InlineKeyboardButton(f"{page + 1}/{pages}", callback_data="noop"),
        InlineKeyboardButton(
            "▶" if page + 1 < pages else "·",
            callback_data=_list_callback(category, language, sort, page + 1)
            if page + 1 < pages
            else "noop",
        ),
    ]
    keyboard.append(navigation)

    keyboard.append(
        [
            InlineKeyboardButton(
                ("• " if category == "all" else "") + "Все",
                callback_data=_list_callback("all", language, sort, 0),
            ),
            InlineKeyboardButton(
                ("• " if category == "main" else "") + "Основной",
                callback_data=_list_callback("main", language, sort, 0),
            ),
            InlineKeyboardButton(
                ("• " if category == "adj" else "") + "Смежный",
                callback_data=_list_callback("adj", language, sort, 0),
            ),
            InlineKeyboardButton(
                ("• " if category == "per" else "") + "Периодич.",
                callback_data=_list_callback("per", language, sort, 0),
            ),
        ]
    )
    keyboard.append(
        [
            InlineKeyboardButton(
                ("• " if language == "all" else "") + "Любой",
                callback_data=_list_callback(category, "all", sort, 0),
            ),
            InlineKeyboardButton(
                ("• " if language == "ru" else "") + "RU",
                callback_data=_list_callback(category, "ru", sort, 0),
            ),
            InlineKeyboardButton(
                ("• " if language == "en" else "") + "EN",
                callback_data=_list_callback(category, "en", sort, 0),
            ),
            InlineKeyboardButton(
                ("• " if language == "multi" else "") + "MULTI",
                callback_data=_list_callback(category, "multi", sort, 0),
            ),
        ]
    )
    keyboard.append(
        [
            InlineKeyboardButton(
                ("• " if sort == "rel" else "") + "Топ",
                callback_data=_list_callback(category, language, "rel", 0),
            ),
            InlineKeyboardButton(
                ("• " if sort == "new" else "") + "Новые",
                callback_data=_list_callback(category, language, "new", 0),
            ),
            InlineKeyboardButton(
                ("• " if sort == "subs" else "") + "Подписчики",
                callback_data=_list_callback(category, language, "subs", 0),
            ),
            InlineKeyboardButton("🎲", callback_data="rnd"),
        ]
    )
    return InlineKeyboardMarkup(keyboard)


def _channel_keyboard(row, *, with_random: bool = False):
    buttons: list[list[InlineKeyboardButton]] = []
    username = row["username"] or ""
    if username:
        buttons.append(
            [InlineKeyboardButton("▶ Открыть канал", url=f"https://t.me/{username}")]
        )
    if with_random:
        buttons.append(
            [InlineKeyboardButton("🎲 Ещё случайный", callback_data="rnd")]
        )
    if (row["status"] or "active") == "active":
        buttons.append(
            [
                InlineKeyboardButton(
                    "🚫 Скрыть", callback_data=f"ch|hide|{row['channel_id']}"
                )
            ]
        )
    else:
        buttons.append(
            [
                InlineKeyboardButton(
                    "♻️ Вернуть", callback_data=f"ch|restore|{row['channel_id']}"
                )
            ]
        )
    return InlineKeyboardMarkup(buttons) if buttons else None


async def _send_or_edit(message, text: str, keyboard, *, edit: bool) -> None:
    if edit:
        try:
            await message.edit_text(
                text,
                reply_markup=keyboard,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
        except BadRequest as exc:
            if "not modified" not in str(exc).casefold():
                raise
    else:
        await message.reply_text(
            text,
            reply_markup=keyboard,
            parse_mode="HTML",
            disable_web_page_preview=True,
        )


async def _render_list(
    message,
    category: str,
    language: str,
    sort: str,
    page: int,
    *,
    edit: bool = False,
) -> None:
    category_value = CATEGORY_KEY_TO_VALUE.get(category)
    language_value = LANGUAGE_KEY_TO_VALUE.get(language)
    total = await store.count_browse(
        category=category_value, language=language_value
    )
    pages = max(1, math.ceil(total / PAGE_SIZE)) if total else 1
    page = max(0, min(int(page), pages - 1))

    rows = (
        await store.browse(
            category=category_value,
            language=language_value,
            sort=SORT_KEY_TO_VALUE.get(sort, "relevance"),
            limit=PAGE_SIZE,
            offset=page * PAGE_SIZE,
        )
        if total
        else []
    )

    if not rows:
        text = "📭 В активной базе пока нет каналов по этим фильтрам."
    else:
        header = formatting.list_header(
            CATEGORY_LABELS.get(category, category),
            LANGUAGE_LABELS.get(language, language),
            sort,
            page,
            pages,
            total,
        )
        cards = [
            formatting.channel_card(row, page * PAGE_SIZE + index)
            for index, row in enumerate(rows, 1)
        ]
        text = header + "\n\n" + "\n\n".join(cards)

    await _send_or_edit(
        message, text, _list_keyboard(rows, category, language, sort, page, pages), edit=edit
    )


async def _render_find(
    message, query: str, token: str, page: int, *, edit: bool = False
) -> None:
    matches = await store.search_local(query)
    total = len(matches)
    pages = max(1, math.ceil(total / PAGE_SIZE)) if total else 1
    page = max(0, min(int(page), pages - 1))
    rows = matches[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]

    if not rows:
        text = (
            f"🔎 По запросу «{formatting.esc(query)}» ничего не найдено.\n"
            "Попробуй другое слово или /search для живого поиска в Telegram."
        )
        await _send_or_edit(message, text, None, edit=edit)
        return

    header = (
        f"🔎 <b>Поиск: {formatting.esc(query)}</b>\n"
        f"Найдено: {total} · страница {page + 1}/{pages}"
    )
    cards = [
        formatting.channel_card(row, page * PAGE_SIZE + index)
        for index, row in enumerate(rows, 1)
    ]
    text = header + "\n\n" + "\n\n".join(cards)

    keyboard: list[list[InlineKeyboardButton]] = []
    for row in rows:
        username = row["username"] or ""
        if username:
            keyboard.append(
                [
                    InlineKeyboardButton(
                        f"▶ @{username}", url=f"https://t.me/{username}"
                    )
                ]
            )
    navigation = [
        InlineKeyboardButton(
            "◀" if page > 0 else "·",
            callback_data=f"fs|{token}|{page - 1}" if page > 0 else "noop",
        ),
        InlineKeyboardButton(f"{page + 1}/{pages}", callback_data="noop"),
        InlineKeyboardButton(
            "▶" if page + 1 < pages else "·",
            callback_data=f"fs|{token}|{page + 1}" if page + 1 < pages else "noop",
        ),
    ]
    keyboard.append(navigation)
    await _send_or_edit(message, text, InlineKeyboardMarkup(keyboard), edit=edit)


async def _show_channel_row(
    message, row, *, edit: bool = False, with_random: bool = False
) -> None:
    await _send_or_edit(
        message,
        formatting.channel_details(row),
        _channel_keyboard(row, with_random=with_random),
        edit=edit,
    )


async def _resolve_channel(argument: str):
    argument = (argument or "").strip()
    if not argument:
        return None
    if argument.lstrip("@").isdigit():
        return await store.get(int(argument.lstrip("@")))
    try:
        username = clean_username(argument)
    except ValueError:
        return None
    return await store.get_by_username(username)


def owner_only(func):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not update.effective_user or update.effective_user.id != app_settings.owner_id:
            if update.effective_message:
                await update.effective_message.reply_text("Этот бот приватный.")
            return
        return await func(update, context)

    return wrapper


async def _send_report(message, stats: RunStats, paused: bool = False, prefix: str = "") -> None:
    total_active = await store.count_active()
    text = stats.report(total_active, app_settings.max_channels, paused=paused)
    if prefix:
        text = prefix + "\n\n" + text
    await message.reply_text(text)


async def _progress(message, done: int, total: int, stats: RunStats) -> None:
    total_active = await store.count_active()
    await message.reply_text(
        f"Обработано запросов: {done}/{total}. "
        f"Новых: {stats.new_channels}, обновлено: {stats.updated_channels}, "
        f"в базе: {total_active}/{app_settings.max_channels}."
    )


@owner_only
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    qstats = query_stats()
    keyboard = None
    if app_settings.web_app_url:
        keyboard = InlineKeyboardMarkup(
            [[InlineKeyboardButton("Открыть Channel Finder", web_app=WebAppInfo(url=app_settings.web_app_url))]]
        )
    await update.message.reply_text(
        "Telegram Channel Finder 2.0\n\n"
        "Команды:\n"
        "/search — полный поиск по встроенной RU/EN базе\n"
        "/search youtube — поиск по группе запросов\n"
        "/search нейросети для видео — поиск по своей фразе\n"
        "/search ru — только русские встроенные запросы\n"
        "/seed @channel — найти каналы от канала-образца\n"
        "/resume — продолжить приостановленный поиск\n"
        "/stats — статистика базы и последнего запуска\n"
        "/topics — список тематических групп\n"
        "/reclassify — локально перепроверить старые записи\n\n"
        "Работа с собранной базой:\n"
        "/list — каналы с фильтрами и кнопками «Открыть»\n"
        "/list main ru — категория и язык\n"
        "/find нейросети — поиск по уже собранным каналам\n"
        "/channel @name — подробная карточка канала\n"
        "/links — список ссылок (можно с фильтрами)\n"
        "/random — случайный канал из базы\n"
        "/reject @name — убрать в архив\n"
        "/restore @name — вернуть из архива\n"
        "/refresh @name — перечитать канал из Telegram\n"
        "/export — CSV с релевантными каналами\n"
        "/export all — CSV включая архив нерелевантных\n\n"
        f"В словаре {qstats['total']} запросов в {qstats['groups']} группах.\n"
        "Бот ищет только публичные каналы через доступные Telegram-источники.",
        reply_markup=keyboard,
    )


@owner_only
async def list_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    category, language, sort = _parse_filters(list(context.args or []))
    if sort == "rand":
        await random_cmd(update, context)
        return
    await _render_list(update.message, category, language, sort, 0)


@owner_only
async def top_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    category, language, _ = _parse_filters(list(context.args or []))
    await _render_list(update.message, category, language, "rel", 0)


@owner_only
async def find_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = " ".join(context.args or []).strip()
    if len(query) < 2:
        await update.message.reply_text(
            "Использование: /find нейросети\nПоиск идёт по названию, @username и описанию."
        )
        return

    token = secrets.token_hex(3)
    _FIND_CACHE[token] = query
    if len(_FIND_CACHE) > 200:
        _FIND_CACHE.pop(next(iter(_FIND_CACHE)))
    await _render_find(update.message, query, token, 0)


@owner_only
async def channel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Использование: /channel @channelname")
        return
    row = await _resolve_channel(context.args[0])
    if row is None:
        await update.message.reply_text(
            "Канал не найден в базе. Сначала найди его через /search, /seed или /find."
        )
        return
    await _show_channel_row(update.message, row)


@owner_only
async def links_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    category, language, sort = _parse_filters(list(context.args or []))
    rows = await store.browse(
        category=CATEGORY_KEY_TO_VALUE.get(category),
        language=LANGUAGE_KEY_TO_VALUE.get(language),
        sort=SORT_KEY_TO_VALUE.get(sort, "relevance"),
        limit=10000,
        offset=0,
    )
    links = [
        f"https://t.me/{row['username']}"
        for row in rows
        if row["username"]
    ]
    if not links:
        await update.message.reply_text("В активной базе нет каналов по этим фильтрам.")
        return

    label = (
        f"{CATEGORY_LABELS.get(category, category)}, "
        f"{LANGUAGE_LABELS.get(language, language)}"
    )
    text = "\n".join(links)
    if len(links) <= 100 and len(text) <= 3800:
        await update.message.reply_text(
            f"🔗 <b>Ссылки: {len(links)}</b> ({formatting.esc(label)})\n\n"
            + "\n".join(links),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
    else:
        data = io.BytesIO(text.encode("utf-8"))
        data.name = "channels_links.txt"
        await update.message.reply_document(
            document=data,
            caption=f"🔗 {len(links)} ссылок ({label})",
        )


@owner_only
async def random_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = await store.browse(sort="random", limit=1)
    if not rows:
        await update.message.reply_text("В активной базе пока нет каналов.")
        return
    row = await store.get(int(rows[0]["channel_id"]))
    await _show_channel_row(update.message, row, with_random=True)


@owner_only
async def reject_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Использование: /reject @channelname")
        return
    row = await _resolve_channel(context.args[0])
    if row is None:
        await update.message.reply_text("Канал не найден в базе.")
        return
    await store.set_status(int(row["channel_id"]), "rejected")
    name = f"@{row['username']}" if row["username"] else row["title"]
    await update.message.reply_text(
        f"🚫 {name} убран в архив. Вернуть: /restore {row['username'] or row['channel_id']}"
    )


@owner_only
async def restore_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Использование: /restore @channelname")
        return
    row = await _resolve_channel(context.args[0])
    if row is None:
        await update.message.reply_text("Канал не найден в базе.")
        return
    await store.restore_channel(int(row["channel_id"]))
    refreshed = await store.get(int(row["channel_id"]))
    await _show_channel_row(update.message, refreshed)


@owner_only
async def refresh_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Использование: /refresh @channelname")
        return
    try:
        username = clean_username(context.args[0])
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return

    await update.message.reply_text(f"Перечитываю @{username} из Telegram…")
    engine = DiscoveryEngine(user_client, store, app_settings, classifier)
    try:
        item = await engine.refresh(username)
    except Exception as exc:
        log.exception("Refresh failed")
        await update.message.reply_text(f"Не удалось обновить канал: {exc}")
        return
    if not item:
        await update.message.reply_text(
            "Канал не найден, приватный или недоступен для этого аккаунта."
        )
        return
    row = await store.get(int(item["channel_id"]))
    await _show_channel_row(update.message, row)


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query is None:
        return
    if not update.effective_user or update.effective_user.id != app_settings.owner_id:
        await query.answer("Этот бот приватный.", show_alert=True)
        return

    data = query.data or ""
    if data == "noop":
        await query.answer()
        return

    if data == "rnd":
        rows = await store.browse(sort="random", limit=1)
        if not rows:
            await query.answer("База пуста.", show_alert=True)
            return
        row = await store.get(int(rows[0]["channel_id"]))
        await query.answer()
        await _show_channel_row(query.message, row, edit=True, with_random=True)
        return

    parts = data.split("|")
    if parts[0] == "lb" and len(parts) == 5:
        _, category, language, sort, page = parts
        if category not in CATEGORY_KEY_TO_VALUE or language not in LANGUAGE_KEY_TO_VALUE:
            await query.answer("Неизвестный фильтр.", show_alert=True)
            return
        try:
            page_number = int(page)
        except ValueError:
            page_number = 0
        await query.answer()
        await _render_list(
            query.message, category, language, sort, page_number, edit=True
        )
        return

    if parts[0] == "fs" and len(parts) == 3:
        _, token, page = parts
        search = _FIND_CACHE.get(token)
        if not search:
            await query.answer("Поиск устарел. Выполни /find снова.", show_alert=True)
            return
        try:
            page_number = int(page)
        except ValueError:
            page_number = 0
        await query.answer()
        await _render_find(query.message, search, token, page_number, edit=True)
        return

    if parts[0] == "ch" and len(parts) == 3:
        _, action, channel_id = parts
        try:
            channel_id_number = int(channel_id)
        except ValueError:
            await query.answer("Некорректный канал.", show_alert=True)
            return
        row = await store.get(channel_id_number)
        if row is None:
            await query.answer("Канал не найден.", show_alert=True)
            return
        if action == "hide":
            await store.set_status(channel_id_number, "rejected")
            await query.answer("Скрыто")
        elif action == "restore":
            await store.restore_channel(channel_id_number)
            await query.answer("Возвращено")
        else:
            await query.answer()
            return
        refreshed = await store.get(channel_id_number)
        await _show_channel_row(query.message, refreshed, edit=True)
        return

    await query.answer()


@owner_only
async def search_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await store.count_active() >= app_settings.max_channels:
        await update.message.reply_text(
            f"База уже заполнена: {await store.count_active()}/{app_settings.max_channels}. "
            "Увеличь MAX_CHANNELS в .env, если нужно продолжать."
        )
        return

    plan = build_plan(list(context.args or []))
    if not plan:
        await update.message.reply_text("Не удалось собрать план поиска.")
        return

    await update.message.reply_text(
        f"Запускаю поиск по {len(plan)} запрос(ам). Это может занять несколько минут.\n"
        "Можно продолжать пользоваться другими командами."
    )
    engine = DiscoveryEngine(user_client, store, app_settings, classifier)
    progress = lambda done, total, stats: _progress(update.message, done, total, stats)
    stats = await engine.run(plan, progress=progress)
    await _send_report(update.message, stats, paused=bool(stats.paused_seconds))


@owner_only
async def seed_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Использование: /seed @channelname")
        return
    try:
        username = clean_username(context.args[0])
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return

    await update.message.reply_text(
        f"Анализирую @{username}, связанные каналы и дополнительные запросы…"
    )
    engine = DiscoveryEngine(user_client, store, app_settings, classifier)
    try:
        stats, title, queries = await engine.seed(username)
    except Exception as exc:
        log.exception("Seed failed")
        await update.message.reply_text(f"Не удалось обработать канал: {exc}")
        return

    prefix = f"Канал-образец: {title}"
    if queries:
        prefix += "\nДополнительные запросы: " + ", ".join(queries)
    await _send_report(update.message, stats, paused=bool(stats.paused_seconds), prefix=prefix)


@owner_only
async def resume_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    row = await store.latest_resumable_run()
    if not row:
        await update.message.reply_text("Нет приостановленных запусков.")
        return
    try:
        plan = json.loads(row["plan_json"])
        stats = RunStats.from_dict(json.loads(row["stats_json"] or "{}"))
    except (TypeError, ValueError, json.JSONDecodeError):
        await update.message.reply_text("Не удалось прочитать сохранённый запуск.")
        return

    start_index = int(row["last_query_index"] or 0)
    if start_index >= len(plan):
        await store.finish_run(int(row["id"]), stats=stats.to_dict(), status="completed")
        await update.message.reply_text("Этот запуск уже завершён.")
        return

    await update.message.reply_text(
        f"Продолжаю запуск #{row['id']} с запроса {start_index + 1}/{len(plan)}."
    )
    engine = DiscoveryEngine(user_client, store, app_settings, classifier)
    progress = lambda done, total, current: _progress(update.message, done, total, current)
    stats = await engine.run(
        plan,
        run_id=int(row["id"]),
        stats=stats,
        start_index=start_index,
        progress=progress,
    )
    await _send_report(update.message, stats, paused=bool(stats.paused_seconds))


@owner_only
async def stats_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    active = await store.count_active()
    total = await store.count_total()
    archived = await store.count_archived()
    categories = await store.category_stats(active_only=True)
    languages = await store.language_stats(active_only=True)
    qstats = query_stats()

    lines = [
        f"Всего в базе (релевантные): {active}/{app_settings.max_channels}",
        f"Всего записей в SQLite: {total}",
        f"Архив нерелевантных: {archived}",
        "",
        "Категории:",
    ]
    for category in ["Основной", "Смежный", "Периодический"]:
        lines.append(f"  {category}: {categories.get(category, 0)}")
    lines.append("")
    lines.append("Языки:")
    for language in ["RU", "EN", "MULTI", "OTHER", "UNKNOWN"]:
        lines.append(f"  {language}: {languages.get(language, 0)}")
    lines.append("")
    lines.append(
        f"Словарь запросов: {qstats['total']} "
        f"(групп: {qstats['groups']}, каталоги: {qstats['catalogs']})"
    )
    lines.append(
        f"LLM-классификатор: {'включён' if settings.llm_enabled else 'выключен'}"
    )

    runs = await store.recent_runs(1)
    if runs:
        run = runs[0]
        try:
            last = RunStats.from_dict(json.loads(run["stats_json"] or "{}"))
        except (TypeError, ValueError, json.JSONDecodeError):
            last = RunStats()
        lines.append("")
        lines.append(
            f"Последний запуск #{run['id']} ({run['status']}, {run['started_at']}): "
            f"новых {last.new_channels}, обновлено {last.updated_channels}, "
            f"дубликатов {last.duplicates}, отклонено {last.rejected}."
        )
    await update.message.reply_text("\n".join(lines))


@owner_only
async def topics_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = ["Тематические группы:"]
    for group in query_groups():
        lines.append(
            f"/search {group.key} — {group.title_ru} / {group.title_en} "
            f"({len(group.queries('all'))} запросов)"
        )
    await update.message.reply_text("\n".join(lines))


@owner_only
async def reclassify_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Перепроверяю сохранённые записи по названию, описанию и сохранённым публикациям. "
        "Старые значения сохраняются в legacy_* колонках."
    )
    report = await reclassify_existing(store)
    await update.message.reply_text(report.text())


@owner_only
async def export_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    include_archived = bool(context.args and context.args[0].casefold() == "all")
    rows = await store.export_rows(include_archived=include_archived)
    if not rows:
        await update.message.reply_text("База пока пустая. Сначала запусти /search или /seed.")
        return

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "channel_id", "title", "username", "url", "language", "category",
            "relevance_score", "subscribers", "description", "content",
            "posts_count", "last_post_at", "relevance_reason", "source",
            "discovered_at", "last_checked", "status",
        ]
    )
    for row in rows:
        content = row["content"] or ""
        writer.writerow(
            [
                row["channel_id"],
                row["title"],
                row["username"],
                row["url"],
                row["language"],
                row["category"],
                row["relevance_score"],
                row["subscribers"],
                row["description"],
                content[:4000],
                row["posts_count"],
                row["last_post_at"],
                row["relevance_reason"],
                row["source"],
                row["discovered_at"],
                row["last_checked"],
                row["status"],
            ]
        )
    data = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    data.name = "telegram_channels_v2.csv"
    suffix = " (включая архив)" if include_archived else ""
    await update.message.reply_document(
        document=data,
        caption=f"Экспортировано каналов: {len(rows)}{suffix}",
    )


async def post_init(application: Application):
    # Kept for compatibility with python-telegram-bot's lifecycle; storage is
    # initialised before the Telegram clients start in main().
    return None


async def main():
    global store, user_client, classifier, app_settings

    app_settings = settings
    missing = app_settings.missing_required()
    if missing:
        raise SystemExit("Заполни .env. Не хватает: " + ", ".join(missing))

    store = Store(app_settings.database_path)
    await store.init()
    await store.mark_interrupted_runs()

    if store.needs_legacy_reclassify and app_settings.reclassify_on_start:
        print("Обновляю классификацию: перепроверяю сохранённые каналы по новым тематическим правилам…")
        report = await reclassify_existing(store)
        print(report.text())

    llm = LLMClassifier(app_settings)
    classifier = ChannelClassifier(
        llm=llm if llm.enabled else None,
        classify_all=app_settings.llm_classify_all,
    )

    user_client = TelegramClient(app_settings.session_name, app_settings.api_id, app_settings.api_hash)
    print("Подключаю Telegram-аккаунт для поиска. При первом запуске введи телефон и код в этом окне.")
    await user_client.start()
    print("Telegram MTProto подключён. Запускаю приватного бота…")

    app = Application.builder().token(app_settings.bot_token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", start))
    app.add_handler(CommandHandler("search", search_cmd))
    app.add_handler(CommandHandler("seed", seed_cmd))
    app.add_handler(CommandHandler("resume", resume_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("topics", topics_cmd))
    app.add_handler(CommandHandler("list", list_cmd))
    app.add_handler(CommandHandler("top", top_cmd))
    app.add_handler(CommandHandler("find", find_cmd))
    app.add_handler(CommandHandler("channel", channel_cmd))
    app.add_handler(CommandHandler("links", links_cmd))
    app.add_handler(CommandHandler("random", random_cmd))
    app.add_handler(CommandHandler("reject", reject_cmd))
    app.add_handler(CommandHandler("restore", restore_cmd))
    app.add_handler(CommandHandler("refresh", refresh_cmd))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(CommandHandler("reclassify", reclassify_cmd))
    app.add_handler(CommandHandler("export", export_cmd))

    import uvicorn
    from channel_finder.web import create_web_app

    web_app = create_web_app(
        store=store,
        client=user_client,
        settings=app_settings,
        classifier=classifier,
        llm=llm,
    )
    web_server = uvicorn.Server(
        uvicorn.Config(web_app, host=app_settings.web_host, port=app_settings.web_port, log_level="warning")
    )
    web_task = asyncio.create_task(web_server.serve(), name="mini-app-api")

    try:
        await app.initialize()
        await app.start()
        await app.updater.start_polling()
        print("Бот работает. Оставь это окно открытым. Для остановки нажми Ctrl+C.")
        while True:
            await asyncio.sleep(3600)
    finally:
        web_server.should_exit = True
        await web_task
        if app.updater and app.updater.running:
            await app.updater.stop()
        await app.stop()
        await app.shutdown()
        await user_client.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Остановка.")
