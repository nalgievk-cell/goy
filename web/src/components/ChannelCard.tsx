import { ExternalLink } from 'lucide-react';
import { formatDateShort, formatSubscribers, getCategoryMeta, getLanguageMeta } from '../lib/format';
import { openTelegramChannel } from '../lib/telegram';
import type { Channel } from '../types';
import { RelevanceRing } from './RelevanceRing';

interface ChannelCardProps {
  channel: Channel;
  onSelect: (channel: Channel) => void;
}

export function ChannelCard({ channel, onSelect }: ChannelCardProps) {
  const cat = getCategoryMeta(channel.category);
  const lang = getLanguageMeta(channel.language);

  return (
    <article
      className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-4 flex flex-col justify-between gap-3 transition-transform duration-150 active:scale-[0.99]"
    >
      <div>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <button
              type="button"
              onClick={() => onSelect(channel)}
              className="text-left group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--tg-link)] rounded-md"
            >
              <h3 className="text-[16px] font-semibold leading-snug text-[var(--tg-text)] group-hover:text-[var(--tg-link)] transition-colors truncate">
                {channel.title}
              </h3>
            </button>

            <div className="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[12.5px] text-[var(--tg-hint)] tabular-nums">
              <span className="font-mono text-[var(--tg-link)]">@{channel.username}</span>
              <span aria-hidden="true">·</span>
              <span>{lang.label}</span>
              <span aria-hidden="true">·</span>
              <span className="inline-flex items-center gap-1.5">
                <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${cat.dotClass}`} aria-hidden="true" />
                <span className={cat.textClass}>{cat.shortLabel}</span>
              </span>
            </div>

            <div className="mt-1 flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-[12.5px] text-[var(--tg-hint)] tabular-nums">
              <span>{formatSubscribers(channel.subscribers)} подп.</span>
              <span aria-hidden="true">·</span>
              <span>пост {formatDateShort(channel.last_post_at)}</span>
            </div>
          </div>

          <RelevanceRing score={channel.relevance_score} size="sm" />
        </div>

        <p className="mt-2.5 text-[14px] leading-relaxed text-[var(--tg-text)]/85 line-clamp-2">
          {channel.description}
        </p>
      </div>

      <div className="pt-1 flex items-center gap-2">
        <button
          type="button"
          onClick={() => openTelegramChannel(channel.username)}
          className="flex-1 min-h-[44px] px-4 py-2 rounded-xl bg-[var(--tg-button)]/10 text-[var(--tg-link)] hover:bg-[var(--tg-button)]/15 text-[13.5px] font-medium inline-flex items-center justify-center gap-1.5 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
        >
          <ExternalLink className="w-4 h-4 shrink-0" />
          <span>Открыть</span>
        </button>
        <button
          type="button"
          onClick={() => onSelect(channel)}
          className="flex-1 min-h-[44px] px-4 py-2 rounded-xl bg-[var(--tg-secondary-bg)] text-[var(--tg-text)] hover:opacity-85 text-[13.5px] font-medium inline-flex items-center justify-center transition-opacity whitespace-nowrap shrink-0 cursor-pointer"
        >
          Подробнее
        </button>
      </div>
    </article>
  );
}
