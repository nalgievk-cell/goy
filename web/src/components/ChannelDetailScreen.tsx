import {
  Archive,
  ArrowLeft,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  RefreshCw,
  RotateCcw,
} from 'lucide-react';
import { useState } from 'react';
import { refreshChannel, rejectChannel, restoreChannel } from '../lib/api';
import {
  formatDateShort,
  formatSubscribers,
  getCategoryMeta,
  getLanguageMeta,
  getRelevanceMeta,
} from '../lib/format';
import { hapticImpact, hapticNotification, openTelegramChannel } from '../lib/telegram';
import type { Channel } from '../types';
import { RelevanceRing } from './RelevanceRing';

interface ChannelDetailScreenProps {
  channel: Channel;
  onBack: () => void;
  onChannelUpdated: (updated: Channel) => void;
}

export function ChannelDetailScreen({
  channel,
  onBack,
  onChannelUpdated,
}: ChannelDetailScreenProps) {
  const [refreshing, setRefreshing] = useState(false);
  const [archiving, setArchiving] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [whyExpanded, setWhyExpanded] = useState(true);
  const [detailsExpanded, setDetailsExpanded] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  const cat = getCategoryMeta(channel.category);
  const lang = getLanguageMeta(channel.language);
  const rel = getRelevanceMeta(channel.relevance_score);

  async function handleRefresh() {
    if (refreshing) return;
    setRefreshing(true);
    setActionMessage(null);
    hapticImpact('light');
    try {
      const updated = await refreshChannel(channel.username);
      onChannelUpdated(updated);
      hapticNotification('success');
      setActionMessage('Данные канала обновлены');
    } catch (err) {
      hapticNotification('error');
      setActionMessage(err instanceof Error ? err.message : 'Не удалось обновить');
    } finally {
      setRefreshing(false);
    }
  }

  async function handleArchiveConfirm() {
    if (archiving) return;
    setArchiving(true);
    setActionMessage(null);
    hapticImpact('medium');
    try {
      const updated = channel.is_archived
        ? await restoreChannel(channel.username)
        : await rejectChannel(channel.username);
      onChannelUpdated(updated);
      setConfirmArchive(false);
      hapticNotification('success');
      setActionMessage(updated.is_archived ? 'Канал перемещён в архив' : 'Канал восстановлен в базу');
    } catch (err) {
      hapticNotification('error');
      setActionMessage(err instanceof Error ? err.message : 'Ошибка операции');
    } finally {
      setArchiving(false);
    }
  }

  return (
    <div className="pb-28">
      {/* Compact Sticky Top Bar */}
      <header className="sticky top-0 z-30 bg-[var(--tg-bg)]/90 backdrop-blur-md border-b border-[var(--tg-border)] px-4 h-14 flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => {
            hapticImpact('light');
            onBack();
          }}
          className="min-h-[44px] min-w-[44px] -ml-2 px-2 inline-flex items-center gap-1.5 text-[var(--tg-link)] text-[15px] font-medium cursor-pointer"
        >
          <ArrowLeft className="w-5 h-5" />
          <span>Назад</span>
        </button>

        <div className="min-w-0 text-center flex-1">
          <p className="text-[15px] font-semibold text-[var(--tg-text)] truncate">{channel.title}</p>
          <p className="text-[12px] font-mono text-[var(--tg-hint)] truncate">@{channel.username}</p>
        </div>

        <button
          type="button"
          onClick={handleRefresh}
          disabled={refreshing}
          aria-label="Обновить канал"
          className="min-h-[44px] min-w-[44px] -mr-2 inline-flex items-center justify-center text-[var(--tg-link)] disabled:opacity-50 cursor-pointer"
        >
          <RefreshCw className={`w-5 h-5 ${refreshing ? 'animate-spin' : ''}`} />
        </button>
      </header>

      <div className="max-w-4xl mx-auto px-4 pt-4 space-y-4">
        {/* Hero Block + Primary Telegram MainButton CTA */}
        <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-4">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0 flex-1">
              <h1 className="text-[20px] font-bold leading-tight text-[var(--tg-text)] text-balance">
                {channel.title}
              </h1>
              <p className="mt-1 text-[13.5px] font-mono text-[var(--tg-link)]">@{channel.username}</p>
              <p className="mt-2.5 text-[14.5px] leading-relaxed text-[var(--tg-text)]/85">
                {channel.description}
              </p>
            </div>
            <RelevanceRing score={channel.relevance_score} size="md" />
          </div>

          <button
            type="button"
            onClick={() => openTelegramChannel(channel.username)}
            className="mt-4 w-full min-h-[48px] px-4 py-3 rounded-xl bg-[var(--tg-button)] text-[var(--tg-button-text)] font-medium text-[15px] inline-flex items-center justify-center gap-2 hover:opacity-95 active:scale-[0.99] transition-all cursor-pointer"
          >
            <ExternalLink className="w-4 h-4" />
            <span>Открыть канал в Telegram</span>
          </button>

          {actionMessage && (
            <p className="mt-2.5 text-center text-[13px] text-[var(--tg-link)]">{actionMessage}</p>
          )}
        </section>

        {/* 2x3 Metric Tiles Grid */}
        <section aria-label="Ключевые метрики" className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
          <div className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-3.5">
            <p className="text-[12px] text-[var(--tg-hint)]">Релевантность</p>
            <div className="mt-1 flex items-baseline gap-1.5 tabular-nums">
              <span className={`text-[18px] font-bold ${rel.textClass}`}>
                {channel.relevance_score}/100
              </span>
              <span className="text-[12px] text-[var(--tg-hint)]">{rel.label}</span>
            </div>
          </div>

          <div className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-3.5">
            <p className="text-[12px] text-[var(--tg-hint)]">Подписчики</p>
            <p className="mt-1 text-[18px] font-bold text-[var(--tg-text)] tabular-nums">
              {formatSubscribers(channel.subscribers)}
            </p>
          </div>

          <div className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-3.5">
            <p className="text-[12px] text-[var(--tg-hint)]">Категория</p>
            <div className="mt-1 flex items-center gap-2">
              <span className={`w-2 h-2 rounded-full shrink-0 ${cat.dotClass}`} aria-hidden="true" />
              <span className="text-[15px] font-semibold text-[var(--tg-text)] truncate">{cat.label}</span>
            </div>
          </div>

          <div className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-3.5">
            <p className="text-[12px] text-[var(--tg-hint)]">Язык</p>
            <p className="mt-1 text-[16px] font-semibold text-[var(--tg-text)]">
              {lang.flag} {lang.label}
            </p>
          </div>

          <div className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-3.5">
            <p className="text-[12px] text-[var(--tg-hint)]">Изучено постов</p>
            <p className="mt-1 text-[18px] font-bold text-[var(--tg-text)] tabular-nums">
              {channel.posts_analyzed}
            </p>
          </div>

          <div className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-3.5">
            <p className="text-[12px] text-[var(--tg-hint)]">Последний пост</p>
            <p className="mt-1 text-[16px] font-semibold text-[var(--tg-text)] tabular-nums">
              {formatDateShort(channel.last_post_at)}
            </p>
          </div>
        </section>

        {/* Why in database — Relevance & Classification Breakdown */}
        <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] overflow-hidden">
          <button
            type="button"
            onClick={() => setWhyExpanded((v) => !v)}
            className="w-full px-4 py-3.5 flex items-center justify-between gap-2 text-left cursor-pointer"
          >
            <div>
              <h2 className="text-[15px] font-semibold text-[var(--tg-text)]">Почему в базе</h2>
              <p className="text-[12.5px] text-[var(--tg-hint)] tabular-nums">
                {channel.classification_json.topic_post_share}% постов по теме
              </p>
            </div>
            {whyExpanded ? (
              <ChevronUp className="w-5 h-5 text-[var(--tg-hint)]" />
            ) : (
              <ChevronDown className="w-5 h-5 text-[var(--tg-hint)]" />
            )}
          </button>

          {whyExpanded && (
            <div className="px-4 pb-4 pt-1 border-t border-[var(--tg-border)] space-y-4">
              <p className="text-[14px] leading-relaxed text-[var(--tg-text)]/90">
                {channel.relevance_reason}
              </p>

              {/* Topic share visual bar */}
              <div>
                <div className="flex items-center justify-between text-[12.5px] mb-1.5">
                  <span className="text-[var(--tg-hint)]">Доля тематических постов</span>
                  <span className="font-semibold text-[var(--tg-text)] tabular-nums">
                    {channel.classification_json.topic_post_share}% из{' '}
                    {channel.classification_json.total_posts_analyzed}
                  </span>
                </div>
                <div className="h-2 rounded-full bg-[var(--tg-secondary-bg)] overflow-hidden">
                  <div
                    className={`h-full rounded-full ${rel.barClass}`}
                    style={{ width: `${channel.classification_json.topic_post_share}%` }}
                  />
                </div>
              </div>

              {/* Signals breakdown */}
              <div className="space-y-2.5">
                {channel.classification_json.signals.map((sig) => {
                  const pct = Math.round((sig.score / sig.max) * 100);
                  return (
                    <div key={sig.label}>
                      <div className="flex items-center justify-between text-[12.5px] mb-1">
                        <span className="text-[var(--tg-text)]">{sig.label}</span>
                        <span className="text-[var(--tg-hint)] tabular-nums">
                          {sig.score} / {sig.max}
                        </span>
                      </div>
                      <div className="h-1.5 rounded-full bg-[var(--tg-secondary-bg)] overflow-hidden">
                        <div
                          className="h-full rounded-full bg-[var(--tg-button)]"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Matched terms as unboxed clean inline text */}
              <div className="pt-1 border-t border-[var(--tg-border)]">
                <p className="text-[12px] text-[var(--tg-hint)] mb-1">Сработавшие термины</p>
                <p className="text-[13.5px] font-medium text-[var(--tg-text)]">
                  {channel.classification_json.matched_terms.join(' · ')}
                </p>
              </div>

              {channel.classification_json.llm_summary && (
                <div className="pt-1 border-t border-[var(--tg-border)]">
                  <p className="text-[12px] text-[var(--tg-hint)] mb-1">Вывод классификатора</p>
                  <p className="text-[13.5px] leading-relaxed text-[var(--tg-text)]/85">
                    {channel.classification_json.llm_summary}
                  </p>
                </div>
              )}
            </div>
          )}
        </section>

        {/* Recent Posts */}
        <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] overflow-hidden">
          <div className="px-4 py-3.5 border-b border-[var(--tg-border)]">
            <h2 className="text-[15px] font-semibold text-[var(--tg-text)]">Последние посты</h2>
          </div>
          <div className="divide-y divide-[var(--tg-border)]">
            {channel.recent_posts.map((post) => (
              <div key={post.id} className="p-4 space-y-2">
                <p className="text-[14px] leading-relaxed text-[var(--tg-text)]">{post.text}</p>
                <div className="flex items-center text-[12px] text-[var(--tg-hint)] tabular-nums">
                  <div className="flex items-center gap-3">
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Action Buttons Row */}
        <section className="grid grid-cols-2 gap-2.5">
          <button
            type="button"
            onClick={handleRefresh}
            disabled={refreshing}
            className="min-h-[46px] px-4 py-2.5 rounded-xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] text-[var(--tg-text)] font-medium text-[14px] inline-flex items-center justify-center gap-2 hover:opacity-85 disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
            <span>{refreshing ? 'Обновляем...' : 'Обновить'}</span>
          </button>

          {channel.is_archived ? (
            <button
              type="button"
              onClick={handleArchiveConfirm}
              disabled={archiving}
              className="min-h-[46px] px-4 py-2.5 rounded-xl bg-[var(--tg-button)]/12 text-[var(--tg-link)] font-medium text-[14px] inline-flex items-center justify-center gap-2 hover:bg-[var(--tg-button)]/20 disabled:opacity-50 cursor-pointer"
            >
              <RotateCcw className="w-4 h-4" />
              <span>Восстановить</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => {
                hapticImpact('light');
                setConfirmArchive(true);
              }}
              className="min-h-[46px] px-4 py-2.5 rounded-xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] text-[var(--tg-destructive)] font-medium text-[14px] inline-flex items-center justify-center gap-2 hover:opacity-85 cursor-pointer"
            >
              <Archive className="w-4 h-4" />
              <span>В архив</span>
            </button>
          )}
        </section>

        {/* Archive Confirmation Sheet/Card (no window.confirm) */}
        {confirmArchive && !channel.is_archived && (
          <div className="rounded-2xl bg-[var(--tg-section-bg)] border border-red-500/30 p-4 space-y-3">
            <p className="text-[14px] font-medium text-[var(--tg-text)]">
              Убрать канал @{channel.username} в архив? Он пропадёт из основной базы, но останется в разделе «Архив».
            </p>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleArchiveConfirm}
                disabled={archiving}
                className="flex-1 min-h-[44px] px-4 py-2 rounded-xl bg-red-600 text-white text-[14px] font-medium cursor-pointer disabled:opacity-50"
              >
                {archiving ? 'Переносим...' : 'Да, в архив'}
              </button>
              <button
                type="button"
                onClick={() => setConfirmArchive(false)}
                className="flex-1 min-h-[44px] px-4 py-2 rounded-xl bg-[var(--tg-secondary-bg)] text-[var(--tg-text)] text-[14px] font-medium cursor-pointer"
              >
                Отмена
              </button>
            </div>
          </div>
        )}

        {/* Secondary Collapsible Details */}
        <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] overflow-hidden">
          <button
            type="button"
            onClick={() => setDetailsExpanded((v) => !v)}
            className="w-full px-4 py-3 flex items-center justify-between text-left cursor-pointer"
          >
            <span className="text-[14px] font-medium text-[var(--tg-hint)]">Детали записи</span>
            {detailsExpanded ? (
              <ChevronUp className="w-4 h-4 text-[var(--tg-hint)]" />
            ) : (
              <ChevronDown className="w-4 h-4 text-[var(--tg-hint)]" />
            )}
          </button>

          {detailsExpanded && (
            <div className="px-4 pb-3.5 pt-1 border-t border-[var(--tg-border)] space-y-2 text-[13px] tabular-nums">
              <div className="flex items-center justify-between gap-4">
                <span className="text-[var(--tg-hint)]">Источник</span>
                <span className="text-[var(--tg-text)] text-right">{channel.source}</span>
              </div>
              <div className="flex items-center justify-between gap-4">
                <span className="text-[var(--tg-hint)]">Найден</span>
                <span className="text-[var(--tg-text)]">{formatDateShort(channel.discovered_at)}</span>
              </div>
              <div className="flex items-center justify-between gap-4">
                <span className="text-[var(--tg-hint)]">Проверен</span>
                <span className="text-[var(--tg-text)]">{formatDateShort(channel.last_checked)}</span>
              </div>
              <div className="flex items-center justify-between gap-4">
                <span className="text-[var(--tg-hint)]">ID запуска</span>
                <span className="text-[var(--tg-text)]">#{channel.run_id}</span>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
