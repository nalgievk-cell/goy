import type { ChannelCategory, ChannelLanguage } from '../types';

export function formatSubscribers(count: number): string {
  if (count >= 1_000_000) {
    return `${(count / 1_000_000).toFixed(1).replace(/\.0$/, '')}M`;
  }
  if (count >= 1_000) {
    return `${(count / 1_000).toFixed(1).replace(/\.0$/, '')}K`;
  }
  return String(count);
}

export function formatDateShort(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  const day = String(d.getDate()).padStart(2, '0');
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const year = d.getFullYear();
  return `${day}.${month}.${year}`;
}

export function formatDayMonth(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  const day = String(d.getDate()).padStart(2, '0');
  const month = String(d.getMonth() + 1).padStart(2, '0');
  return `${day}.${month}`;
}

export function formatTimeHM(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
}

export function getRelevanceMeta(score: number): {
  strokeClass: string;
  textClass: string;
  barClass: string;
  label: string;
} {
  if (score >= 80) {
    return {
      strokeClass: 'stroke-emerald-600 dark:stroke-emerald-400',
      textClass: 'text-emerald-700 dark:text-emerald-400',
      barClass: 'bg-emerald-600 dark:bg-emerald-500',
      label: 'Высокая',
    };
  }
  if (score >= 50) {
    return {
      strokeClass: 'stroke-[#2481cc] dark:stroke-[#6ab2f2]',
      textClass: 'text-[#2481cc] dark:text-[#6ab2f2]',
      barClass: 'bg-[#2481cc] dark:bg-[#6ab2f2]',
      label: 'Средняя',
    };
  }
  return {
    strokeClass: 'stroke-amber-600 dark:stroke-amber-400',
    textClass: 'text-amber-700 dark:text-amber-400',
    barClass: 'bg-amber-500 dark:bg-amber-400',
    label: 'Базовая',
  };
}

export function getCategoryMeta(category: ChannelCategory): {
  label: string;
  shortLabel: string;
  dotClass: string;
  textClass: string;
  barClass: string;
} {
  switch (category) {
    case 'primary':
      return {
        label: 'Основной',
        shortLabel: 'Основной',
        dotClass: 'bg-[#2481cc] dark:bg-[#6ab2f2]',
        textClass: 'text-[#2481cc] dark:text-[#6ab2f2]',
        barClass: 'bg-[#2481cc] dark:bg-[#6ab2f2]',
      };
    case 'adjacent':
      return {
        label: 'Смежный',
        shortLabel: 'Смежный',
        dotClass: 'bg-sky-500 dark:bg-sky-400',
        textClass: 'text-sky-700 dark:text-sky-400',
        barClass: 'bg-sky-500 dark:bg-sky-400',
      };
    case 'periodic':
      return {
        label: 'Периодический',
        shortLabel: 'Периодич.',
        dotClass: 'bg-amber-500 dark:bg-amber-400',
        textClass: 'text-amber-700 dark:text-amber-400',
        barClass: 'bg-amber-500 dark:bg-amber-400',
      };
    case 'rejected':
    default:
      return {
        label: 'Архив',
        shortLabel: 'Архив',
        dotClass: 'bg-zinc-400 dark:bg-zinc-500',
        textClass: 'text-zinc-500 dark:text-zinc-400',
        barClass: 'bg-zinc-400 dark:bg-zinc-500',
      };
  }
}

export function getLanguageMeta(lang: ChannelLanguage): {
  code: string;
  flag: string;
  label: string;
} {
  switch (lang) {
    case 'RU':
      return { code: 'RU', flag: '🇷🇺', label: 'RU' };
    case 'EN':
      return { code: 'EN', flag: '🇬🇧', label: 'EN' };
    case 'MULTI':
      return { code: 'MULTI', flag: '🌐', label: 'MULTI' };
    case 'OTHER':
    default:
      return { code: 'OTHER', flag: '🏳️', label: 'OTHER' };
  }
}
