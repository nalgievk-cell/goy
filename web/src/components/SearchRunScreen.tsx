import {
  AlertTriangle,
  CheckCircle2,
  Compass,
  FolderSearch,
  Play,
  RotateCcw,
  Zap,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import {
  fetchQueryGroups,
  fetchRuns,
  fetchRunStatus,
  resumeSearchRun,
  startSearchRun,
} from '../lib/api';
import { hapticImpact, hapticNotification, hapticSelection } from '../lib/telegram';
import type { QueryGroup, SearchRun } from '../types';

interface SearchRunScreenProps {
  onOpenNewChannels: (runId: number) => void;
}

export function SearchRunScreen({ onOpenNewChannels }: SearchRunScreenProps) {
  const [groups, setGroups] = useState<QueryGroup[]>([]);
  const [mode, setMode] = useState<SearchRun['mode']>('quick_test');
  const [selectedGroup, setSelectedGroup] = useState<string>('ai');
  const [languageFilter, setLanguageFilter] = useState<SearchRun['language_filter']>('ALL');
  const [seedChannel, setSeedChannel] = useState<string>('');

  const [activeRun, setActiveRun] = useState<SearchRun | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load query groups & check if a run is currently in progress
  useEffect(() => {
    let mounted = true;
    Promise.all([fetchQueryGroups(), fetchRuns()])
      .then(([gList, rList]) => {
        if (!mounted) return;
        setGroups(gList);
        const ongoing = rList.find(
          (r) => r.status === 'running' || r.status === 'paused' || r.status === 'interrupted'
        );
        if (ongoing) {
          setActiveRun(ongoing);
        }
      })
      .catch(() => {
        // Non-fatal
      });
    return () => {
      mounted = false;
    };
  }, []);

  // Poll every 2 seconds while run is active
  useEffect(() => {
    if (!activeRun || !['running', 'paused', 'interrupted'].includes(activeRun.status)) return;
    const interval = setInterval(async () => {
      try {
        const updated = await fetchRunStatus(activeRun.id);
        setActiveRun(updated);
        if (updated.status === 'completed') {
          hapticNotification('success');
        }
      } catch {
        // Retry next tick
      }
    }, 2000);
    return () => clearInterval(interval);
  }, [activeRun]);

  async function handleStart() {
    if (starting) return;
    if (mode === 'seed' && !seedChannel.trim()) {
      setError('Укажите @username канала-образца');
      return;
    }
    setError(null);
    setStarting(true);
    hapticImpact('medium');
    try {
      const run = await startSearchRun({
        mode,
        query_group: mode === 'group' ? selectedGroup : null,
        language_filter: languageFilter,
        seed_channel: mode === 'seed' ? seedChannel.trim() : null,
      });
      setActiveRun(run);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось запустить поиск');
    } finally {
      setStarting(false);
    }
  }

  async function handleResume() {
    if (!activeRun) return;
    hapticImpact('light');
    const updated = await resumeSearchRun(activeRun.id);
    setActiveRun(updated);
  }

  // State B: Active / Paused / FloodWait / Completed progress screen
  if (activeRun) {
    const progressPct =
      activeRun.total_queries > 0
        ? Math.min(100, Math.round((activeRun.processed_queries / activeRun.total_queries) * 100))
        : 0;

    const ringDim = 124;
    const strokeWidth = 8;
    const radius = (ringDim - strokeWidth) / 2;
    const circumference = 2 * Math.PI * radius;
    const strokeOffset = circumference - (progressPct / 100) * circumference;

    return (
      <div className="pb-24">
        <header className="sticky top-0 z-30 bg-[var(--tg-bg)]/90 backdrop-blur-md border-b border-[var(--tg-border)]">
          <div className="max-w-4xl mx-auto px-4 h-14 flex items-center justify-between">
            <h1 className="text-[18px] font-bold text-[var(--tg-text)]">Поиск каналов</h1>
            <span className="text-[13px] font-medium text-[var(--tg-hint)] tabular-nums">
              Запуск #{activeRun.id}
            </span>
          </div>
        </header>

        <div className="max-w-4xl mx-auto px-4 pt-4 space-y-4">
          {/* Circular Progress Hero */}
          <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-5 flex flex-col items-center text-center">
            <div className="relative inline-flex items-center justify-center">
              <svg width={ringDim} height={ringDim} className="-rotate-90" aria-hidden="true">
                <circle
                  cx={ringDim / 2}
                  cy={ringDim / 2}
                  r={radius}
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={strokeWidth}
                  className="text-zinc-200 dark:text-zinc-700/70"
                />
                <circle
                  cx={ringDim / 2}
                  cy={ringDim / 2}
                  r={radius}
                  fill="none"
                  strokeWidth={strokeWidth}
                  strokeLinecap="round"
                  strokeDasharray={circumference}
                  strokeDashoffset={strokeOffset}
                  className={`transition-[stroke-dashoffset] duration-500 ${
                    activeRun.status === 'completed'
                      ? 'stroke-emerald-600 dark:stroke-emerald-400'
                      : activeRun.status === 'paused'
                      ? 'stroke-amber-500'
                      : 'stroke-[var(--tg-button)]'
                  }`}
                />
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center tabular-nums">
                <span className="text-[22px] font-bold text-[var(--tg-text)]">
                  {activeRun.processed_queries}/{activeRun.total_queries}
                </span>
                <span className="text-[12px] text-[var(--tg-hint)]">{progressPct}%</span>
              </div>
            </div>

            <p className="mt-3 text-[14px] font-medium text-[var(--tg-text)]">
              {activeRun.status === 'completed'
                ? 'Поиск завершён'
                : activeRun.status === 'paused'
                ? 'Поиск на паузе'
                : activeRun.status === 'failed'
                ? 'Поиск завершился с ошибкой'
                : activeRun.status === 'interrupted'
                ? 'Запуск прервался при остановке бота'
                : 'Запросов обработано'}
            </p>

            {/* Current Query + Linear Bar */}
            <div className="mt-3 w-full max-w-md space-y-2">
              <p className="text-[13px] text-[var(--tg-hint)] truncate">
                {activeRun.status === 'completed'
                  ? `Обработано запросов: ${activeRun.processed_queries}`
                  : `Сейчас: «${activeRun.current_query}»`}
              </p>
              <div className="h-2 rounded-full bg-[var(--tg-secondary-bg)] overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${
                    activeRun.status === 'completed'
                      ? 'bg-emerald-600 dark:bg-emerald-500'
                      : activeRun.status === 'paused'
                      ? 'bg-amber-500'
                      : 'bg-[var(--tg-button)]'
                  }`}
                  style={{ width: `${progressPct}%` }}
                />
              </div>
            </div>
          </section>

          {/* Human-readable FloodWait Banner */}
          {(activeRun.status === 'paused' || activeRun.status === 'interrupted') && (
            <section className="rounded-2xl bg-amber-500/10 border border-amber-500/30 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
                <div>
                  <p className="text-[14.5px] font-semibold text-[var(--tg-text)]">
                    {activeRun.status === 'paused' ? 'Telegram приостановил поиск из-за FloodWait' : 'Этот запуск прервался при остановке бота'}
                  </p>
                  <p className="text-[13px] text-[var(--tg-hint)] mt-0.5">
                    {activeRun.status === 'paused' ? 'После окончания ожидания поиск можно продолжить.' : 'Продолжи запуск, чтобы обработать оставшиеся запросы.'}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={handleResume}
                className="min-h-[44px] px-4 py-2 rounded-xl bg-[var(--tg-button)] text-[var(--tg-button-text)] text-[14px] font-medium shrink-0 cursor-pointer"
              >
                Продолжить
              </button>
            </section>
          )}

          {/* Live RunStats Counters Grid */}
          <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] divide-y divide-[var(--tg-border)]">
            {[
              { label: 'Найдено результатов', value: activeRun.results_found },
              { label: 'Уникальных каналов', value: activeRun.unique_channels },
              { label: 'Новых добавлено', value: activeRun.new_channels, highlight: true },
              { label: 'Обновлено', value: activeRun.updated_channels },
              { label: 'Дубликаты', value: activeRun.duplicates },
              { label: 'Отклонено фильтром', value: activeRun.rejected },
            ].map((row) => (
              <div key={row.label} className="px-4 py-3 flex items-center justify-between">
                <span className="text-[14px] text-[var(--tg-text)]">{row.label}</span>
                <span
                  className={`text-[15px] font-semibold tabular-nums ${
                    row.highlight ? 'text-emerald-600 dark:text-emerald-400' : 'text-[var(--tg-text)]'
                  }`}
                >
                  {row.value}
                </span>
              </div>
            ))}
          </section>

          {/* Controls */}
          {activeRun.status === 'completed' || activeRun.status === 'failed' ? (
            <section className="space-y-2.5">
              <div className={`rounded-2xl p-4 flex items-center gap-3 ${activeRun.status === 'completed' ? 'bg-emerald-500/10 border border-emerald-500/25' : 'bg-amber-500/10 border border-amber-500/25'}`}>
                <CheckCircle2 className={`w-5 h-5 shrink-0 ${activeRun.status === 'completed' ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600'}`} />
                <p className="text-[14px] text-[var(--tg-text)]">
                  {activeRun.status === 'completed' ? 'Готово! В базу добавлено ' : 'Поиск остановился из-за ошибки. Уже сохранено новых каналов: '}{' '}
                  <strong className="tabular-nums">{activeRun.new_channels}</strong> новых каналов и
                  обновлено <strong className="tabular-nums">{activeRun.updated_channels}</strong>.
                </p>
              </div>

              {activeRun.status === 'completed' && (
                <button
                  type="button"
                  onClick={() => {
                    hapticImpact('light');
                    onOpenNewChannels(activeRun.id);
                  }}
                  className="w-full min-h-[48px] px-4 py-3 rounded-xl bg-[var(--tg-button)] text-[var(--tg-button-text)] font-medium text-[15px] cursor-pointer"
                >
                  Открыть каналы запуска
                </button>
              )}

              <button
                type="button"
                onClick={() => setActiveRun(null)}
                className="w-full min-h-[44px] px-4 py-2.5 rounded-xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] text-[var(--tg-text)] font-medium text-[14px] inline-flex items-center justify-center gap-2 cursor-pointer"
              >
                <RotateCcw className="w-4 h-4" />
                <span>Настроить новый запуск</span>
              </button>
            </section>
          ) : (
            <section className="flex flex-col sm:flex-row gap-2.5">
              {activeRun.status !== 'running' && (
                <button
                  type="button"
                  onClick={handleResume}
                  className="flex-1 min-h-[48px] px-4 py-3 rounded-xl bg-[var(--tg-button)] text-[var(--tg-button-text)] font-medium text-[15px] inline-flex items-center justify-center gap-2 cursor-pointer"
                >
                  <Play className="w-4 h-4" />
                  <span>Продолжить</span>
                </button>
              )}
            </section>
          )}
        </div>
      </div>
    );
  }

  // State A: Pre-launch Preset Selector
  return (
    <div className="pb-24">
      <header className="sticky top-0 z-30 bg-[var(--tg-bg)]/90 backdrop-blur-md border-b border-[var(--tg-border)]">
        <div className="max-w-4xl mx-auto px-4 h-14 flex items-center justify-between">
          <h1 className="text-[18px] font-bold text-[var(--tg-text)]">Запуск поиска</h1>
        </div>
      </header>

      <div className="max-w-4xl mx-auto px-4 pt-4 space-y-4">
        {/* Mode Preset Cards */}
        <section className="space-y-2.5">
          <h2 className="text-[13px] font-medium text-[var(--tg-hint)] px-1">Режим поиска</h2>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
            <button
              type="button"
              onClick={() => {
                hapticSelection();
                setMode('quick_test');
              }}
              className={`rounded-2xl p-4 text-left border transition-colors cursor-pointer ${
                mode === 'quick_test'
                  ? 'bg-[var(--tg-button)]/10 border-[var(--tg-button)]'
                  : 'bg-[var(--tg-section-bg)] border-[var(--tg-border)] hover:opacity-90'
              }`}
            >
              <div className="flex items-center gap-2 text-[15px] font-semibold text-[var(--tg-text)]">
                <Zap className="w-4 h-4 text-[var(--tg-link)]" />
                <span>Быстрый тест</span>
              </div>
              <p className="mt-1.5 text-[13px] text-[var(--tg-hint)] tabular-nums">
                Первые 20 запросов из каталога по выбранному языку
              </p>
            </button>

            <button
              type="button"
              onClick={() => {
                hapticSelection();
                setMode('group');
              }}
              className={`rounded-2xl p-4 text-left border transition-colors cursor-pointer ${
                mode === 'group'
                  ? 'bg-[var(--tg-button)]/10 border-[var(--tg-button)]'
                  : 'bg-[var(--tg-section-bg)] border-[var(--tg-border)] hover:opacity-90'
              }`}
            >
              <div className="flex items-center gap-2 text-[15px] font-semibold text-[var(--tg-text)]">
                <FolderSearch className="w-4 h-4 text-[var(--tg-link)]" />
                <span>По группе</span>
              </div>
              <p className="mt-1.5 text-[13px] text-[var(--tg-hint)]">
                Выбор тематической ветки из query_groups()
              </p>
            </button>

            <button
              type="button"
              onClick={() => {
                hapticSelection();
                setMode('seed');
              }}
              className={`rounded-2xl p-4 text-left border transition-colors cursor-pointer ${
                mode === 'seed'
                  ? 'bg-[var(--tg-button)]/10 border-[var(--tg-button)]'
                  : 'bg-[var(--tg-section-bg)] border-[var(--tg-border)] hover:opacity-90'
              }`}
            >
              <div className="flex items-center gap-2 text-[15px] font-semibold text-[var(--tg-text)]">
                <Compass className="w-4 h-4 text-[var(--tg-link)]" />
                <span>От канала-образца</span>
              </div>
              <p className="mt-1.5 text-[13px] text-[var(--tg-hint)]">
                Похожие каналы по @channel (аналог /seed)
              </p>
            </button>
          </div>
        </section>

        {/* Query Group Picker */}
        {mode === 'group' && (
          <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-4 space-y-2.5">
            <h3 className="text-[14px] font-semibold text-[var(--tg-text)]">Выберите группу запросов</h3>
            <div className="space-y-2">
              {groups.map((grp) => {
                const active = selectedGroup === grp.id;
                return (
                  <button
                    key={grp.id}
                    type="button"
                    onClick={() => {
                      hapticSelection();
                      setSelectedGroup(grp.id);
                    }}
                    className={`w-full min-h-[48px] px-3.5 py-2.5 rounded-xl border text-left flex items-center justify-between gap-3 transition-colors cursor-pointer ${
                      active
                        ? 'bg-[var(--tg-button)]/10 border-[var(--tg-button)]'
                        : 'bg-[var(--tg-secondary-bg)]/60 border-transparent hover:border-[var(--tg-border)]'
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="text-[14px] font-medium text-[var(--tg-text)]">{grp.label}</p>
                      <p className="text-[12px] text-[var(--tg-hint)] truncate">
                        {grp.sample_queries.join(' · ')}
                      </p>
                    </div>
                    <span className="text-[13px] font-semibold text-[var(--tg-link)] tabular-nums shrink-0">
                      {grp.query_count} запр.
                    </span>
                  </button>
                );
              })}
            </div>
          </section>
        )}

        {/* Seed Channel Input */}
        {mode === 'seed' && (
          <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-4 space-y-2">
            <label htmlFor="seed-input" className="block text-[14px] font-semibold text-[var(--tg-text)]">
              Канал-образец (@username)
            </label>
            <input
              id="seed-input"
              type="text"
              value={seedChannel}
              onChange={(e) => setSeedChannel(e.target.value)}
              placeholder="@channelname"
              className="w-full h-11 px-3.5 rounded-xl bg-[var(--tg-secondary-bg)] border border-[var(--tg-border)] text-[14.5px] font-mono text-[var(--tg-text)] focus:outline-none focus:ring-2 focus:ring-[var(--tg-link)]"
            />
            <p className="text-[12.5px] text-[var(--tg-hint)]">
              Движок соберёт похожие публичные каналы и репосты из указанного источника.
            </p>
          </section>
        )}

        {/* Language Filter */}
        <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-4 space-y-2.5">
          <h3 className="text-[14px] font-semibold text-[var(--tg-text)]">Язык каналов</h3>
          <div className="grid grid-cols-3 gap-2">
            {(
              [
                { id: 'ALL', label: '🌐 Все' },
                { id: 'RU', label: '🇷🇺 Только RU' },
                { id: 'EN', label: '🇬🇧 Только EN' },
              ] as const
            ).map((opt) => {
              const active = languageFilter === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => {
                    hapticSelection();
                    setLanguageFilter(opt.id);
                  }}
                  className={`min-h-[44px] px-3 py-2 rounded-xl text-[13.5px] font-medium transition-colors cursor-pointer ${
                    active
                      ? 'bg-[var(--tg-button)] text-[var(--tg-button-text)]'
                      : 'bg-[var(--tg-secondary-bg)] text-[var(--tg-text)]'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </section>

        {error && (
          <p className="text-[13.5px] text-red-600 dark:text-red-400 px-1">{error}</p>
        )}

        {/* Full-Width Primary CTA */}
        <button
          type="button"
          onClick={handleStart}
          disabled={starting}
          className="w-full min-h-[48px] px-4 py-3 rounded-xl bg-[var(--tg-button)] text-[var(--tg-button-text)] font-semibold text-[15px] hover:opacity-95 active:scale-[0.99] transition-all disabled:opacity-50 cursor-pointer"
        >
          {starting ? 'Запускаем...' : 'Начать поиск'}
        </button>
      </div>
    </div>
  );
}
