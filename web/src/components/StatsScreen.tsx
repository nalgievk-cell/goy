import { ChevronRight, Download, RefreshCw } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { downloadCsv, fetchStats } from '../lib/api';
import {
  formatDayMonth,
  formatSubscribers,
  getCategoryMeta,
  getLanguageMeta,
} from '../lib/format';
import { hapticImpact } from '../lib/telegram';
import type { Channel, StatsResponse } from '../types';
import { RelevanceRing } from './RelevanceRing';

interface StatsScreenProps {
  onSelectChannel: (channel: Channel) => void;
  onFilterByRun: (runId: number) => void;
}

export function StatsScreen({ onSelectChannel, onFilterByRun }: StatsScreenProps) {
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadStats = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchStats();
      setStats(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось загрузить статистику');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadStats();
  }, [loadStats]);

  function handleExportCsv() {
    hapticImpact('light');
    void downloadCsv();
  }

  return (
    <div className="pb-24">
      <header className="sticky top-0 z-30 bg-[var(--tg-bg)]/90 backdrop-blur-md border-b border-[var(--tg-border)]">
        <div className="max-w-5xl mx-auto px-4 h-14 flex items-center justify-between">
          <h1 className="text-[18px] font-bold text-[var(--tg-text)]">Статистика</h1>
          <button
            type="button"
            onClick={loadStats}
            aria-label="Обновить статистику"
            className="min-h-[44px] min-w-[44px] -mr-2 inline-flex items-center justify-center text-[var(--tg-hint)] hover:text-[var(--tg-text)] cursor-pointer"
          >
            <RefreshCw className={`w-5 h-5 ${loading ? 'animate-spin text-[var(--tg-link)]' : ''}`} />
          </button>
        </div>
      </header>

      <div className="max-w-5xl mx-auto px-4 pt-4 space-y-4">
        {loading && !stats && (
          <div className="space-y-3 animate-pulse">
            <div className="h-24 rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)]" />
            <div className="h-44 rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)]" />
            <div className="h-40 rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)]" />
          </div>
        )}

        {!loading && error && (
          <div className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-6 text-center space-y-3">
            <p className="text-[15px] text-[var(--tg-text)]">{error}</p>
            <button
              type="button"
              onClick={loadStats}
              className="min-h-[44px] px-5 py-2 rounded-xl bg-[var(--tg-button)] text-[var(--tg-button-text)] text-[14px] font-medium cursor-pointer"
            >
              Повторить
            </button>
          </div>
        )}

        {stats && (
          <>
            {/* Overview Summary */}
            <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-4 flex flex-wrap items-center justify-between gap-4">
              <div className="tabular-nums">
                <p className="text-[13px] text-[var(--tg-hint)]">Активная база</p>
                <p className="mt-0.5 text-[24px] font-bold text-[var(--tg-text)]">
                  {stats.activeCount} каналов
                </p>
                <p className="mt-1 text-[13px] text-[var(--tg-hint)]">
                  Всего: {stats.totalCount} · Архив: {stats.archivedCount}
                </p>
              </div>

              <button
                type="button"
                onClick={handleExportCsv}
                className="min-h-[44px] px-4 py-2 rounded-xl bg-[var(--tg-button)]/12 text-[var(--tg-link)] hover:bg-[var(--tg-button)]/18 text-[14px] font-medium inline-flex items-center gap-2 cursor-pointer"
              >
                <Download className="w-4 h-4" />
                <span>Экспорт CSV</span>
              </button>
            </section>

            {/* Categories + Languages 2-column grid on desktop */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {/* Categories Breakdown */}
              <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-4 space-y-3.5">
                <h2 className="text-[15px] font-semibold text-[var(--tg-text)]">Категории</h2>
                <div className="space-y-3">
                  {stats.categoryStats.map((item) => {
                    const meta = getCategoryMeta(item.category);
                    const pct = stats.activeCount > 0 ? Math.round((item.count / stats.activeCount) * 100) : 0;
                    return (
                      <div key={item.category} className="space-y-1">
                        <div className="flex items-center justify-between text-[13.5px]">
                          <span className="inline-flex items-center gap-2 text-[var(--tg-text)]">
                            <span className={`w-2 h-2 rounded-full ${meta.dotClass}`} aria-hidden="true" />
                            <span>{meta.label}</span>
                          </span>
                          <span className="font-semibold text-[var(--tg-text)] tabular-nums">
                            {item.count} <span className="text-[var(--tg-hint)] font-normal">({pct}%)</span>
                          </span>
                        </div>
                        <div className="h-2 rounded-full bg-[var(--tg-secondary-bg)] overflow-hidden">
                          <div
                            className={`h-full rounded-full ${meta.barClass}`}
                            style={{ width: `${Math.max(pct, item.count > 0 ? 4 : 0)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>

              {/* Languages Breakdown */}
              <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-4 space-y-3.5">
                <h2 className="text-[15px] font-semibold text-[var(--tg-text)]">Языки</h2>
                <div className="space-y-3">
                  {stats.languageStats.map((item) => {
                    const langMeta = getLanguageMeta(item.language);
                    const pct = stats.activeCount > 0 ? Math.round((item.count / stats.activeCount) * 100) : 0;
                    return (
                      <div key={item.language} className="space-y-1">
                        <div className="flex items-center justify-between text-[13.5px]">
                          <span className="text-[var(--tg-text)]">
                            {langMeta.flag} {langMeta.label}
                          </span>
                          <span className="font-semibold text-[var(--tg-text)] tabular-nums">
                            {item.count} <span className="text-[var(--tg-hint)] font-normal">({pct}%)</span>
                          </span>
                        </div>
                        <div className="h-2 rounded-full bg-[var(--tg-secondary-bg)] overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[var(--tg-button)]"
                            style={{ width: `${Math.max(pct, item.count > 0 ? 4 : 0)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>
            </div>

            {/* Top 5 by Relevance */}
            <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] overflow-hidden">
              <div className="px-4 py-3.5 border-b border-[var(--tg-border)]">
                <h2 className="text-[15px] font-semibold text-[var(--tg-text)]">Топ по релевантности</h2>
              </div>
              <div className="divide-y divide-[var(--tg-border)]">
                {stats.topChannels.map((ch) => (
                  <button
                    key={ch.username}
                    type="button"
                    onClick={() => {
                      hapticImpact('light');
                      onSelectChannel(ch);
                    }}
                    className="w-full min-h-[60px] px-4 py-3 flex items-center justify-between gap-3 text-left hover:bg-[var(--tg-secondary-bg)]/50 transition-colors cursor-pointer"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="text-[14.5px] font-semibold text-[var(--tg-text)] truncate">
                        {ch.title}
                      </p>
                      <p className="text-[12.5px] text-[var(--tg-hint)] tabular-nums truncate">
                        @{ch.username} · {formatSubscribers(ch.subscribers)} подп.
                      </p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <RelevanceRing score={ch.relevance_score} size="sm" />
                      <ChevronRight className="w-4 h-4 text-[var(--tg-hint)]" />
                    </div>
                  </button>
                ))}
              </div>
            </section>

            {/* Recent Search Runs */}
            <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] overflow-hidden">
              <div className="px-4 py-3.5 border-b border-[var(--tg-border)]">
                <h2 className="text-[15px] font-semibold text-[var(--tg-text)]">Последние запуски</h2>
              </div>
              <div className="divide-y divide-[var(--tg-border)]">
                {stats.recentRuns.map((run) => (
                  <button
                    key={run.id}
                    type="button"
                    onClick={() => {
                      hapticImpact('light');
                      onFilterByRun(run.id);
                    }}
                    className="w-full min-h-[56px] px-4 py-3 flex items-center justify-between gap-3 text-left hover:bg-[var(--tg-secondary-bg)]/50 transition-colors cursor-pointer"
                  >
                    <div className="min-w-0">
                      <p className="text-[14px] font-medium text-[var(--tg-text)] tabular-nums truncate">
                        {formatDayMonth(run.started_at)} ·{' '}
                        {run.mode === 'quick_test'
                          ? 'Быстрый тест'
                          : run.mode === 'seed'
                          ? `Seed ${run.seed_channel}`
                          : `Группа ${run.query_group}`}
                      </p>
                      <p className="text-[12.5px] text-[var(--tg-hint)] tabular-nums">
                        {run.processed_queries} запросов · +{run.new_channels} новых
                      </p>
                    </div>
                    <ChevronRight className="w-4 h-4 text-[var(--tg-hint)] shrink-0" />
                  </button>
                ))}
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
