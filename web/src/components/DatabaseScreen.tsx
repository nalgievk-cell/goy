import { ArrowUpDown, RefreshCw, Search, Settings, X } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { fetchChannels, searchLocalChannels } from '../lib/api';
import { hapticImpact, hapticSelection } from '../lib/telegram';
import type { Channel, SortOption } from '../types';
import { ChannelCard } from './ChannelCard';

interface DatabaseScreenProps {
  runFilterId: number | null;
  onClearRunFilter: () => void;
  onSelectChannel: (channel: Channel) => void;
  onOpenSearchTab: () => void;
  onOpenSettingsTab: () => void;
  updatedChannel: Channel | null;
}

type CategoryFilter = 'all' | 'primary' | 'adjacent' | 'periodic' | 'archived';
type LanguageFilter = 'ALL' | 'RU' | 'EN' | 'MULTI';

const CATEGORY_OPTIONS: { id: CategoryFilter; label: string }[] = [
  { id: 'all', label: 'Все' },
  { id: 'primary', label: '🎯 Основной' },
  { id: 'adjacent', label: '🔗 Смежный' },
  { id: 'periodic', label: '🕒 Периодич.' },
  { id: 'archived', label: '🗄 Архив' },
];

const LANGUAGE_OPTIONS: { id: LanguageFilter; label: string }[] = [
  { id: 'ALL', label: 'Все языки' },
  { id: 'RU', label: '🇷🇺 RU' },
  { id: 'EN', label: '🇬🇧 EN' },
  { id: 'MULTI', label: '🌐 MULTI' },
];

const SORT_OPTIONS: { id: SortOption; label: string }[] = [
  { id: 'relevance', label: 'По релевантности' },
  { id: 'subscribers', label: 'По подписчикам' },
  { id: 'last_post', label: 'По дате поста' },
  { id: 'discovered', label: 'Сначала новые' },
];

export function DatabaseScreen({
  runFilterId,
  onClearRunFilter,
  onSelectChannel,
  onOpenSearchTab,
  onOpenSettingsTab,
  updatedChannel,
}: DatabaseScreenProps) {
  const [searchInput, setSearchInput] = useState('');
  const [debouncedQuery, setDebouncedQuery] = useState('');
  const [category, setCategory] = useState<CategoryFilter>('all');
  const [language, setLanguage] = useState<LanguageFilter>('ALL');
  const [sort, setSort] = useState<SortOption>('relevance');

  const [channels, setChannels] = useState<Channel[]>([]);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadMoreRef = useRef<HTMLDivElement | null>(null);

  // 300ms search debounce
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(searchInput.trim());
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  // Sync updated channel from ChannelDetailScreen without full refetch
  useEffect(() => {
    if (!updatedChannel) return;
    setChannels((prev) => {
      const showingArchive = category === 'archived';
      if (showingArchive !== updatedChannel.is_archived) {
        return prev.filter((c) => c.username !== updatedChannel.username);
      }
      return prev.map((c) => (c.username === updatedChannel.username ? updatedChannel : c));
    });
  }, [updatedChannel, category]);

  const loadInitial = useCallback(
    async (isRefresh = false) => {
      if (isRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      setError(null);

      try {
        if (debouncedQuery) {
          const res = await searchLocalChannels(debouncedQuery, category === 'archived');
          setChannels(res.items);
          setTotal(res.total);
          setHasMore(false);
        } else {
          const res = await fetchChannels({
            category: category === 'archived' ? 'all' : category,
            archived: category === 'archived',
            language,
            sort,
            run_id: runFilterId,
            offset: 0,
            limit: 20,
          });
          setChannels(res.items);
          setTotal(res.total);
          setHasMore(res.hasMore);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Не удалось загрузить базу каналов');
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [debouncedQuery, category, language, sort, runFilterId]
  );

  useEffect(() => {
    loadInitial(false);
  }, [loadInitial]);

  const loadMore = useCallback(async () => {
    if (loadingMore || !hasMore || debouncedQuery) return;
    setLoadingMore(true);
    try {
      const res = await fetchChannels({
        category: category === 'archived' ? 'all' : category,
        archived: category === 'archived',
        language,
        sort,
        run_id: runFilterId,
        offset: channels.length,
        limit: 20,
      });
      setChannels((prev) => [...prev, ...res.items]);
      setTotal(res.total);
      setHasMore(res.hasMore);
    } catch {
      // Keep existing items on pagination error
    } finally {
      setLoadingMore(false);
    }
  }, [loadingMore, hasMore, debouncedQuery, category, language, sort, runFilterId, channels.length]);

  useEffect(() => {
    const el = loadMoreRef.current;
    if (!el || !hasMore) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) {
          loadMore();
        }
      },
      { rootMargin: '200px' }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [hasMore, loadMore]);

  return (
    <div className="pb-24">
      {/* Compact Sticky Top Bar */}
      <header className="sticky top-0 z-30 bg-[var(--tg-bg)]/90 backdrop-blur-md border-b border-[var(--tg-border)]">
        <div className="max-w-6xl mx-auto px-4 h-14 flex items-center justify-between gap-4">
          <h1 className="text-[18px] font-bold tracking-tight text-[var(--tg-text)] whitespace-nowrap shrink-0">
            Channel Finder
          </h1>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => {
                hapticImpact('light');
                loadInitial(true);
              }}
              aria-label="Обновить список"
              className="min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-xl text-[var(--tg-hint)] hover:text-[var(--tg-text)] cursor-pointer"
            >
              <RefreshCw className={`w-5 h-5 ${refreshing ? 'animate-spin text-[var(--tg-link)]' : ''}`} />
            </button>
            <button
              type="button"
              onClick={() => {
                hapticImpact('light');
                onOpenSettingsTab();
              }}
              aria-label="Настройки"
              className="min-h-[44px] min-w-[44px] -mr-2 inline-flex items-center justify-center rounded-xl text-[var(--tg-hint)] hover:text-[var(--tg-text)] cursor-pointer"
            >
              <Settings className="w-5 h-5" />
            </button>
          </div>
        </div>
      </header>

      <div className="max-w-6xl mx-auto px-4 pt-3 space-y-3">
        {/* Search Input (300ms debounce) */}
        <div className="relative">
          <Search className="w-4 h-4 text-[var(--tg-hint)] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Поиск по базе (название, @username, темы)..."
            aria-label="Поиск по базе каналов"
            className="w-full h-11 pl-10 pr-10 rounded-xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] text-[14.5px] text-[var(--tg-text)] placeholder:text-[var(--tg-hint)] focus:outline-none focus:ring-2 focus:ring-[var(--tg-link)]"
          />
          {searchInput && (
            <button
              type="button"
              onClick={() => setSearchInput('')}
              aria-label="Очистить поиск"
              className="absolute right-1 top-1/2 -translate-y-1/2 min-h-[40px] min-w-[40px] inline-flex items-center justify-center text-[var(--tg-hint)] hover:text-[var(--tg-text)] cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Category Interactive Filter Row */}
        <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-0.5">
          {CATEGORY_OPTIONS.map((opt) => {
            const active = category === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => {
                  hapticSelection();
                  setCategory(opt.id);
                }}
                className={`min-h-[40px] px-3.5 py-2 rounded-xl text-[13.5px] font-medium whitespace-nowrap shrink-0 transition-colors cursor-pointer ${
                  active
                    ? 'bg-[var(--tg-button)] text-[var(--tg-button-text)]'
                    : 'bg-[var(--tg-section-bg)] border border-[var(--tg-border)] text-[var(--tg-text)] hover:opacity-85'
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>

        {/* Language Interactive Chips + Sort Control */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
            {LANGUAGE_OPTIONS.map((opt) => {
              const active = language === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => {
                    hapticSelection();
                    setLanguage(opt.id);
                  }}
                  className={`min-h-[38px] px-3 py-1.5 rounded-lg text-[13px] font-medium whitespace-nowrap shrink-0 transition-colors cursor-pointer ${
                    active
                      ? 'bg-[var(--tg-button)]/15 text-[var(--tg-link)]'
                      : 'text-[var(--tg-hint)] hover:text-[var(--tg-text)]'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-1.5 ml-auto">
            <ArrowUpDown className="w-3.5 h-3.5 text-[var(--tg-hint)] shrink-0" />
            <select
              value={sort}
              onChange={(e) => {
                hapticSelection();
                setSort(e.target.value as SortOption);
              }}
              aria-label="Сортировка каналов"
              className="min-h-[38px] bg-transparent text-[13px] font-medium text-[var(--tg-link)] focus:outline-none cursor-pointer pr-1"
            >
              {SORT_OPTIONS.map((opt) => (
                <option key={opt.id} value={opt.id} className="bg-[var(--tg-bg)] text-[var(--tg-text)]">
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Active Run Filter Banner */}
        {runFilterId !== null && (
          <div className="rounded-xl bg-[var(--tg-button)]/10 border border-[var(--tg-button)]/20 px-3.5 py-2.5 flex items-center justify-between gap-3">
            <p className="text-[13.5px] font-medium text-[var(--tg-link)] tabular-nums">
              Фильтр по запуску #{runFilterId}
            </p>
            <button
              type="button"
              onClick={onClearRunFilter}
              className="text-[13px] font-medium text-[var(--tg-link)] underline cursor-pointer"
            >
              Показать всю базу
            </button>
          </div>
        )}

        {/* Result Count Line */}
        {!loading && !error && (
          <div className="flex items-center justify-between text-[12.5px] text-[var(--tg-hint)] tabular-nums px-0.5">
            <span>
              {debouncedQuery
                ? `Найдено по запросу «${debouncedQuery}»: ${total}`
                : category === 'archived'
                ? `В архиве: ${total}`
                : `В базе: ${total}`}
            </span>
          </div>
        )}

        {/* Loading Skeleton State */}
        {loading && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3" aria-busy="true" aria-label="Загрузка каналов">
            {Array.from({ length: 4 }).map((_, idx) => (
              <div
                key={idx}
                className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-4 space-y-3 animate-pulse"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-2 flex-1">
                    <div className="h-4 w-44 rounded bg-zinc-200 dark:bg-zinc-700/70" />
                    <div className="h-3 w-56 rounded bg-zinc-200 dark:bg-zinc-700/60" />
                    <div className="h-3 w-36 rounded bg-zinc-200 dark:bg-zinc-700/60" />
                  </div>
                  <div className="w-9 h-9 rounded-full bg-zinc-200 dark:bg-zinc-700/70" />
                </div>
                <div className="h-8 rounded bg-zinc-200 dark:bg-zinc-700/60" />
                <div className="grid grid-cols-2 gap-2">
                  <div className="h-11 rounded-xl bg-zinc-200 dark:bg-zinc-700/60" />
                  <div className="h-11 rounded-xl bg-zinc-200 dark:bg-zinc-700/60" />
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Error State */}
        {!loading && error && (
          <div className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-6 text-center space-y-3">
            <p className="text-[15px] font-medium text-[var(--tg-text)]">{error}</p>
            <button
              type="button"
              onClick={() => loadInitial(false)}
              className="min-h-[44px] px-5 py-2 rounded-xl bg-[var(--tg-button)] text-[var(--tg-button-text)] text-[14px] font-medium cursor-pointer"
            >
              Повторить
            </button>
          </div>
        )}

        {/* Friendly Empty State */}
        {!loading && !error && channels.length === 0 && (
          <div className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] p-6 text-center space-y-3">
            <p className="text-[16px] font-semibold text-[var(--tg-text)]">Каналы не найдены</p>
            <p className="text-[14px] text-[var(--tg-hint)] max-w-sm mx-auto">
              {debouncedQuery
                ? 'Попробуйте изменить поисковый запрос или сбросить фильтры категорий и языка.'
                : 'По текущим фильтрам пока нет записей. Запустите новый поиск по публичным каналам.'}
            </p>
            <div className="pt-1 flex flex-wrap items-center justify-center gap-2">
              {(debouncedQuery || category !== 'all' || language !== 'ALL' || runFilterId !== null) && (
                <button
                  type="button"
                  onClick={() => {
                    setSearchInput('');
                    setCategory('all');
                    setLanguage('ALL');
                    onClearRunFilter();
                  }}
                  className="min-h-[44px] px-4 py-2 rounded-xl bg-[var(--tg-secondary-bg)] text-[var(--tg-text)] text-[14px] font-medium cursor-pointer"
                >
                  Сбросить фильтры
                </button>
              )}
              <button
                type="button"
                onClick={onOpenSearchTab}
                className="min-h-[44px] px-5 py-2 rounded-xl bg-[var(--tg-button)] text-[var(--tg-button-text)] text-[14px] font-medium cursor-pointer"
              >
                Запустить поиск
              </button>
            </div>
          </div>
        )}

        {/* Channels Grid */}
        {!loading && !error && channels.length > 0 && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {channels.map((ch) => (
              <ChannelCard key={ch.username} channel={ch} onSelect={onSelectChannel} />
            ))}
          </div>
        )}

        {/* Infinite Scroll Sentinel */}
        {hasMore && (
          <div ref={loadMoreRef} className="py-4 text-center">
            {loadingMore ? (
              <span className="text-[13px] text-[var(--tg-hint)]">Загружаем ещё...</span>
            ) : (
              <button
                type="button"
                onClick={loadMore}
                className="min-h-[44px] px-4 py-2 rounded-xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] text-[13.5px] font-medium text-[var(--tg-link)] cursor-pointer"
              >
                Показать ещё
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
