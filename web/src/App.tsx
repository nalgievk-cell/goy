import { BarChart3, Database, Search, Settings } from 'lucide-react';
import { useEffect, useState } from 'react';
import { ChannelDetailScreen } from './components/ChannelDetailScreen';
import { DatabaseScreen } from './components/DatabaseScreen';
import { SearchRunScreen } from './components/SearchRunScreen';
import { SettingsScreen } from './components/SettingsScreen';
import { StatsScreen } from './components/StatsScreen';
import { fetchChannelDetail } from './lib/api';
import {
  applyTelegramThemeToRoot,
  getInitialStartChannel,
  getTelegramWebApp,
  hapticSelection,
  isInsideTelegram,
} from './lib/telegram';
import type { Channel } from './types';

type TabId = 'base' | 'search' | 'stats' | 'settings';

const TABS: { id: TabId; label: string; icon: typeof Database }[] = [
  { id: 'base', label: 'База', icon: Database },
  { id: 'search', label: 'Поиск', icon: Search },
  { id: 'stats', label: 'Статистика', icon: BarChart3 },
  { id: 'settings', label: 'Настройки', icon: Settings },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>('base');
  const [selectedChannel, setSelectedChannel] = useState<Channel | null>(null);
  const [updatedChannel, setUpdatedChannel] = useState<Channel | null>(null);
  const [runFilterId, setRunFilterId] = useState<number | null>(null);
  const [isDark, setIsDark] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    const tg = window.Telegram?.WebApp;
    if (tg?.colorScheme) return tg.colorScheme === 'dark';
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false;
  });

  // Initialize Telegram WebApp SDK, theme listener, and deep-link
  useEffect(() => {
    const tg = getTelegramWebApp();
    if (tg) {
      try {
        tg.ready();
        tg.expand();
      } catch {
        // Ignore outside Telegram
      }
    }

    applyTelegramThemeToRoot(isDark);

    const handleThemeChanged = () => {
      const nextDark = window.Telegram?.WebApp?.colorScheme === 'dark';
      setIsDark(nextDark);
      applyTelegramThemeToRoot(nextDark);
    };

    if (isInsideTelegram()) {
      tg?.onEvent?.('themeChanged', handleThemeChanged);
    }

    const startChannel = getInitialStartChannel();
    if (startChannel) {
      fetchChannelDetail(startChannel)
        .then((ch) => setSelectedChannel(ch))
        .catch(() => {
          // Ignore unknown start channel
        });
    }

    return () => {
      if (isInsideTelegram()) {
        tg?.offEvent?.('themeChanged', handleThemeChanged);
      }
    };
  }, []);

  useEffect(() => {
    applyTelegramThemeToRoot(isDark);
  }, [isDark]);

  // Sync native Telegram BackButton when ChannelDetailScreen is open
  useEffect(() => {
    const tg = getTelegramWebApp();
    if (!tg?.BackButton || !isInsideTelegram()) return;

    const handleBack = () => setSelectedChannel(null);

    if (selectedChannel) {
      tg.BackButton.show();
      tg.BackButton.onClick(handleBack);
    } else {
      tg.BackButton.hide();
    }

    return () => {
      tg.BackButton?.offClick(handleBack);
    };
  }, [selectedChannel]);

  function handleSelectTab(tab: TabId) {
    hapticSelection();
    setSelectedChannel(null);
    setActiveTab(tab);
  }

  function handleOpenNewChannelsFromRun(runId: number) {
    setRunFilterId(runId);
    setSelectedChannel(null);
    setActiveTab('base');
  }

  function handleChannelUpdated(ch: Channel) {
    setSelectedChannel(ch);
    setUpdatedChannel(ch);
  }

  function handleSelectChannel(ch: Channel) {
    setSelectedChannel(ch);
    if (ch.username) {
      void fetchChannelDetail(ch.username).then(setSelectedChannel).catch(() => undefined);
    }
  }

  return (
    <div className="min-h-screen bg-[var(--tg-secondary-bg)] text-[var(--tg-text)]">
      <main className="min-h-screen">
        {selectedChannel ? (
          <ChannelDetailScreen
            channel={selectedChannel}
            onBack={() => setSelectedChannel(null)}
            onChannelUpdated={handleChannelUpdated}
          />
        ) : activeTab === 'base' ? (
          <DatabaseScreen
            runFilterId={runFilterId}
            onClearRunFilter={() => setRunFilterId(null)}
            onSelectChannel={handleSelectChannel}
            onOpenSearchTab={() => handleSelectTab('search')}
            onOpenSettingsTab={() => handleSelectTab('settings')}
            updatedChannel={updatedChannel}
          />
        ) : activeTab === 'search' ? (
          <SearchRunScreen onOpenNewChannels={handleOpenNewChannelsFromRun} />
        ) : activeTab === 'stats' ? (
          <StatsScreen
            onSelectChannel={handleSelectChannel}
            onFilterByRun={(runId) => {
              setRunFilterId(runId);
              setActiveTab('base');
            }}
          />
        ) : (
          <SettingsScreen isDark={isDark} onToggleTheme={() => setIsDark((d) => !d)} />
        )}
      </main>

      {/* Fixed 4-Tab Bottom Navigation */}
      <nav
        aria-label="Основная навигация"
        className="fixed bottom-0 left-0 right-0 z-40 bg-[var(--tg-bg)]/90 backdrop-blur-md border-t border-[var(--tg-border)] pb-safe"
      >
        <div className="max-w-3xl mx-auto grid grid-cols-4 h-16">
          {TABS.map((tab) => {
            const Icon = tab.icon;
            const active = !selectedChannel && activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => handleSelectTab(tab.id)}
                className={`min-h-[44px] flex flex-col items-center justify-center gap-1 transition-colors cursor-pointer ${
                  active ? 'text-[var(--tg-link)]' : 'text-[var(--tg-hint)] hover:text-[var(--tg-text)]'
                }`}
              >
                <Icon className="w-[21px] h-[21px]" strokeWidth={active ? 2.25 : 1.75} />
                <span className="text-[11px] font-medium tracking-tight leading-none whitespace-nowrap">
                  {tab.label}
                </span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
