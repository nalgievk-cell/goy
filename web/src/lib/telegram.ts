export interface TelegramThemeParams {
  bg_color?: string;
  secondary_bg_color?: string;
  section_bg_color?: string;
  text_color?: string;
  hint_color?: string;
  link_color?: string;
  button_color?: string;
  button_text_color?: string;
  destructive_text_color?: string;
}

export interface TelegramWebApp {
  initData: string;
  initDataUnsafe?: {
    start_param?: string;
    user?: {
      id: number;
      first_name?: string;
      username?: string;
    };
  };
  colorScheme?: 'light' | 'dark';
  themeParams?: TelegramThemeParams;
  isExpanded?: boolean;
  ready: () => void;
  expand: () => void;
  openTelegramLink?: (url: string) => void;
  openLink?: (url: string) => void;
  onEvent?: (eventType: string, cb: () => void) => void;
  offEvent?: (eventType: string, cb: () => void) => void;
  HapticFeedback?: {
    impactOccurred: (style: 'light' | 'medium' | 'heavy' | 'rigid' | 'soft') => void;
    notificationOccurred: (type: 'error' | 'success' | 'warning') => void;
    selectionChanged: () => void;
  };
  BackButton?: {
    isVisible: boolean;
    show: () => void;
    hide: () => void;
    onClick: (cb: () => void) => void;
    offClick: (cb: () => void) => void;
  };
  MainButton?: {
    text: string;
    isVisible: boolean;
    show: () => void;
    hide: () => void;
    setText: (text: string) => void;
    onClick: (cb: () => void) => void;
    offClick: (cb: () => void) => void;
  };
}

declare global {
  interface Window {
    Telegram?: {
      WebApp?: TelegramWebApp;
    };
  }
}

export function getTelegramWebApp(): TelegramWebApp | null {
  if (typeof window === 'undefined') return null;
  const tg = window.Telegram?.WebApp;
  if (!tg || !tg.initData) {
    // Even if Telegram script is loaded, initData is empty outside Telegram client
    return window.Telegram?.WebApp ?? null;
  }
  return tg;
}

export function isInsideTelegram(): boolean {
  if (typeof window === 'undefined') return false;
  return Boolean(window.Telegram?.WebApp?.initData);
}

export function getInitialStartChannel(): string | null {
  if (typeof window === 'undefined') return null;
  const tgStart = window.Telegram?.WebApp?.initDataUnsafe?.start_param;
  if (tgStart && tgStart.startsWith('channel_')) {
    return tgStart.replace(/^channel_/, '');
  }
  const params = new URLSearchParams(window.location.search);
  const startapp = params.get('startapp');
  if (startapp && startapp.startsWith('channel_')) {
    return startapp.replace(/^channel_/, '');
  }
  const directChannel = params.get('channel');
  return directChannel ? directChannel.replace(/^@/, '') : null;
}

export function applyTelegramThemeToRoot(isDark: boolean): void {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;
  if (isDark) {
    root.classList.add('dark');
  } else {
    root.classList.remove('dark');
  }

  const tg = window.Telegram?.WebApp;
  const tp = tg?.themeParams;
  if (tp && isInsideTelegram()) {
    if (tp.bg_color) root.style.setProperty('--tg-bg', tp.bg_color);
    if (tp.secondary_bg_color) root.style.setProperty('--tg-secondary-bg', tp.secondary_bg_color);
    if (tp.section_bg_color) root.style.setProperty('--tg-section-bg', tp.section_bg_color);
    if (tp.text_color) root.style.setProperty('--tg-text', tp.text_color);
    if (tp.hint_color) root.style.setProperty('--tg-hint', tp.hint_color);
    if (tp.link_color) root.style.setProperty('--tg-link', tp.link_color);
    if (tp.button_color) root.style.setProperty('--tg-button', tp.button_color);
    if (tp.button_text_color) root.style.setProperty('--tg-button-text', tp.button_text_color);
    if (tp.destructive_text_color) root.style.setProperty('--tg-destructive', tp.destructive_text_color);
  } else {
    // Clear inline overrides so CSS :root / .dark defaults cleanly govern preview mode
    const vars = [
      '--tg-bg',
      '--tg-secondary-bg',
      '--tg-section-bg',
      '--tg-text',
      '--tg-hint',
      '--tg-link',
      '--tg-button',
      '--tg-button-text',
      '--tg-destructive',
    ];
    for (const v of vars) {
      root.style.removeProperty(v);
    }
  }
}

export function hapticImpact(style: 'light' | 'medium' | 'heavy' = 'light'): void {
  try {
    window.Telegram?.WebApp?.HapticFeedback?.impactOccurred(style);
  } catch {
    // Ignore outside Telegram
  }
}

export function hapticSelection(): void {
  try {
    window.Telegram?.WebApp?.HapticFeedback?.selectionChanged();
  } catch {
    // Ignore outside Telegram
  }
}

export function hapticNotification(type: 'success' | 'warning' | 'error'): void {
  try {
    window.Telegram?.WebApp?.HapticFeedback?.notificationOccurred(type);
  } catch {
    // Ignore outside Telegram
  }
}

export function openTelegramChannel(username: string): void {
  const clean = username.replace(/^@/, '');
  const url = `https://t.me/${clean}`;
  const tg = window.Telegram?.WebApp;
  hapticImpact('light');
  if (tg?.openTelegramLink && isInsideTelegram()) {
    tg.openTelegramLink(url);
    return;
  }
  const link = document.createElement('a');
  link.href = url;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  link.click();
}
