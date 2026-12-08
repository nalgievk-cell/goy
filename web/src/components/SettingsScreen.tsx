import { ChevronDown, ChevronUp, Download, Moon, ShieldCheck, Sun } from 'lucide-react';
import { useEffect, useState } from 'react';
import { downloadCsv, fetchSettings } from '../lib/api';
import { hapticImpact, isInsideTelegram } from '../lib/telegram';
import type { SettingsState } from '../types';

interface SettingsScreenProps {
  isDark: boolean;
  onToggleTheme: () => void;
}

export function SettingsScreen({ isDark, onToggleTheme }: SettingsScreenProps) {
  const [settings, setSettings] = useState<SettingsState | null>(null);
  const [loading, setLoading] = useState(true);
  const [techExpanded, setTechExpanded] = useState(false);

  useEffect(() => {
    fetchSettings()
      .then((data) => setSettings(data))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="pb-24">
      <header className="sticky top-0 z-30 bg-[var(--tg-bg)]/90 backdrop-blur-md border-b border-[var(--tg-border)]">
        <div className="max-w-4xl mx-auto px-4 h-14 flex items-center justify-between">
          <h1 className="text-[18px] font-bold text-[var(--tg-text)]">Настройки</h1>
        </div>
      </header>

      <div className="max-w-4xl mx-auto px-4 pt-4 space-y-4">
        {loading && !settings && (
          <div className="space-y-3 animate-pulse">
            <div className="h-32 rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)]" />
            <div className="h-44 rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)]" />
          </div>
        )}

        {settings && (
          <>
            {/* Connection & Owner Status */}
            <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] divide-y divide-[var(--tg-border)]">
              <div className="p-4 flex items-center justify-between gap-3">
                <div>
                  <h2 className="text-[15px] font-semibold text-[var(--tg-text)]">Аккаунт Telethon</h2>
                  <p className="text-[13px] text-[var(--tg-hint)] mt-0.5">
                    {settings.telethonAccount} · {settings.telethonPhoneMasked}
                  </p>
                </div>
                <span className="text-[13px] font-medium text-emerald-600 dark:text-emerald-400">
                  {settings.telethonConnected ? 'Подключён' : 'Отключён'}
                </span>
              </div>

              <div className="p-4 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <ShieldCheck className="w-5 h-5 text-[var(--tg-link)] shrink-0" />
                  <div>
                    <p className="text-[14.5px] font-medium text-[var(--tg-text)]">Доступ владельца</p>
                    <p className="text-[12.5px] text-[var(--tg-hint)] tabular-nums">
                      OWNER_ID: {settings.ownerId} ·{' '}
                      {isInsideTelegram() ? 'Telegram initData проверен' : 'Браузерный режим'}
                    </p>
                  </div>
                </div>
              </div>
            </section>

            <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] divide-y divide-[var(--tg-border)]">
              <div className="p-4 flex items-center justify-between gap-4">
                <div>
                  <p className="text-[15px] font-medium text-[var(--tg-text)]">Классификатор каналов</p>
                  <p className="text-[13px] text-[var(--tg-hint)]">{settings.llmEnabled ? `Дополнительно: ${settings.llmProvider}` : 'Правила проекта, LLM отключён'}</p>
                </div>
                <span className="text-[13px] font-medium text-[var(--tg-text)]">{settings.llmEnabled ? 'Включён' : 'Выключен'}</span>
              </div>
              <div className="p-4 flex items-center justify-between gap-4">
                <span className="text-[14.5px] font-medium text-[var(--tg-text)]">Лимит поисковых запросов</span>
                <span className="text-[14px] text-[var(--tg-hint)]">{settings.queryLimit || 'Без лимита'}</span>
              </div>
              <div className="p-4 flex items-center justify-between gap-4">
                <span className="text-[14.5px] font-medium text-[var(--tg-text)]">FloodWait Telegram</span>
                <span className="max-w-[55%] text-right text-[13px] text-[var(--tg-hint)]">{settings.floodWaitPolicy}</span>
              </div>
            </section>

            {/* Theme Switcher & CSV Export */}
            <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] divide-y divide-[var(--tg-border)]">
              <button
                type="button"
                onClick={() => {
                  hapticImpact('light');
                  onToggleTheme();
                }}
                className="w-full min-h-[54px] px-4 py-3 flex items-center justify-between gap-3 text-left cursor-pointer"
              >
                <div className="flex items-center gap-2.5">
                  {isDark ? (
                    <Moon className="w-5 h-5 text-[var(--tg-link)]" />
                  ) : (
                    <Sun className="w-5 h-5 text-[var(--tg-link)]" />
                  )}
                  <div>
                    <p className="text-[14.5px] font-medium text-[var(--tg-text)]">Тема интерфейса</p>
                    <p className="text-[12.5px] text-[var(--tg-hint)]">
                      {isDark ? 'Тёмная тема Telegram' : 'Светлая тема Telegram'}
                    </p>
                  </div>
                </div>
                <span className="text-[13.5px] font-medium text-[var(--tg-link)]">Переключить</span>
              </button>

              <button
                type="button"
                onClick={() => {
                  hapticImpact('light');
                  void downloadCsv();
                }}
                className="w-full min-h-[54px] px-4 py-3 flex items-center justify-between gap-3 text-left cursor-pointer"
              >
                <div className="flex items-center gap-2.5">
                  <Download className="w-5 h-5 text-[var(--tg-link)]" />
                  <div>
                    <p className="text-[14.5px] font-medium text-[var(--tg-text)]">Скачать базу (CSV)</p>
                    <p className="text-[12.5px] text-[var(--tg-hint)]">
                      Экспорт активных каналов с оценкой и ссылками
                    </p>
                  </div>
                </div>
                <span className="text-[13.5px] font-medium text-[var(--tg-link)]">Скачать</span>
              </button>
            </section>

            {/* Collapsed Technical Hints */}
            <section className="rounded-2xl bg-[var(--tg-section-bg)] border border-[var(--tg-border)] overflow-hidden">
              <button
                type="button"
                onClick={() => setTechExpanded((v) => !v)}
                className="w-full px-4 py-3.5 flex items-center justify-between text-left cursor-pointer"
              >
                <span className="text-[14px] font-medium text-[var(--tg-hint)]">
                  Технические подсказки (.env, сессия)
                </span>
                {techExpanded ? (
                  <ChevronUp className="w-4 h-4 text-[var(--tg-hint)]" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-[var(--tg-hint)]" />
                )}
              </button>

              {techExpanded && (
                <div className="px-4 pb-4 pt-1 border-t border-[var(--tg-border)] space-y-2 text-[13px] text-[var(--tg-hint)]">
                  <p>
                    Файл сессии: <code className="font-mono text-[var(--tg-text)]">{settings.sessionFile}</code>
                  </p>
                  <p>
                    Политика FloodWait:{' '}
                    <span className="text-[var(--tg-text)]">{settings.floodWaitPolicy}</span>
                  </p>
                  <p>
                    Авторизация Mini App проверяется по HMAC-SHA256 заголовка{' '}
                    <code className="font-mono text-[var(--tg-text)]">X-Telegram-Init-Data</code> с{' '}
                    <code className="font-mono text-[var(--tg-text)]">BOT_TOKEN</code> и фильтрацией по{' '}
                    <code className="font-mono text-[var(--tg-text)]">OWNER_ID</code>.
                  </p>
                  <p>
                    Deep-link на карточку канала: <code className="font-mono text-[var(--tg-text)]">?startapp=channel_&lt;username&gt;</code>
                  </p>
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </div>
  );
}
