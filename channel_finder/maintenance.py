"""One-time and on-demand maintenance of existing database rows."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from .classifier import CATEGORY_IRRELEVANT, CATEGORY_PERIODIC, classify_channel
from .database import Store
from .language import detect_language

log = logging.getLogger("channel_finder.maintenance")


@dataclass
class ReclassifyReport:
    checked: int = 0
    changed_language: int = 0
    changed_category: int = 0
    archived: int = 0
    restored: int = 0
    unchanged: int = 0

    def text(self) -> str:
        return (
            f"Проверено каналов: {self.checked}\n"
            f"Исправлен язык: {self.changed_language}\n"
            f"Исправлена категория: {self.changed_category}\n"
            f"Перенесено в нерелевантные: {self.archived}\n"
            f"Возвращено в базу: {self.restored}\n"
            f"Без изменений: {self.unchanged}"
        )


async def reclassify_existing(store: Store) -> ReclassifyReport:
    """Re-evaluate stored rows using their title/description/content.

    No network calls are made.  Original values are copied to ``legacy_*``
    columns before being overwritten, so nothing is lost.
    """
    report = ReclassifyReport()
    rows = await store.all_rows(include_archived=True)
    for row in rows:
        report.checked += 1
        title = row["title"] or ""
        about = row["description"] or ""
        content = row["content"] or ""
        posts = [part.strip() for part in content.split("\n\n") if part.strip()]
        language = detect_language(title=title, about=about, posts=posts)
        result = classify_channel(title=title, about=about, posts=posts)

        category = result.category
        relevance = result.relevance
        reason = result.reason
        if language.code == "OTHER":
            category = CATEGORY_IRRELEVANT
            relevance = min(relevance, 10)
            reason = (
                "язык канала определён как OTHER; целевые языки — RU/EN/MULTI. "
                + reason
            )[:900]

        old_language = row["language"] or "UNKNOWN"
        old_category = row["category"] or ""
        old_status = row["status"] or "active"
        new_status = (
            "rejected"
            if category in {CATEGORY_IRRELEVANT, CATEGORY_PERIODIC}
            else "active"
        )

        if language.code != old_language:
            report.changed_language += 1
        if category != old_category:
            report.changed_category += 1
        if new_status == "rejected" and old_status != "rejected":
            report.archived += 1
        if new_status == "active" and old_status == "rejected":
            report.restored += 1
        if (
            language.code == old_language
            and category == old_category
            and int(row["relevance_score"] or 0) == relevance
        ):
            report.unchanged += 1

        payload = {
            "category": category,
            "relevance": relevance,
            "reason": reason,
            "provider": "reclassify",
            "details": result.details,
            "language": language.as_dict(),
        }
        await store.reclassify_row(
            int(row["channel_id"]),
            language=language.code,
            category=category,
            relevance=relevance,
            reason=reason,
            classification_json=json.dumps(payload, ensure_ascii=False),
            status=new_status,
        )
    log.info("Reclassification finished: %s", report.text().replace("\n", "; "))
    return report
