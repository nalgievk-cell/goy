import { getRelevanceMeta } from '../lib/format';

interface RelevanceRingProps {
  score: number;
  size?: 'sm' | 'md';
}

export function RelevanceRing({ score, size = 'sm' }: RelevanceRingProps) {
  const clamped = Math.max(0, Math.min(100, Math.round(score)));
  const meta = getRelevanceMeta(clamped);

  const dim = size === 'sm' ? 38 : 48;
  const strokeWidth = size === 'sm' ? 3 : 3.5;
  const radius = (dim - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;

  return (
    <div
      className="relative inline-flex items-center justify-center shrink-0"
      style={{ width: dim, height: dim }}
      title={`Релевантность ${clamped}/100 (${meta.label})`}
      aria-label={`Релевантность ${clamped} из 100, ${meta.label}`}
    >
      <svg width={dim} height={dim} className="-rotate-90" aria-hidden="true">
        <circle
          cx={dim / 2}
          cy={dim / 2}
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth={strokeWidth}
          className="text-zinc-200 dark:text-zinc-700/70"
        />
        <circle
          cx={dim / 2}
          cy={dim / 2}
          r={radius}
          fill="none"
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className={`${meta.strokeClass} transition-[stroke-dashoffset] duration-300`}
        />
      </svg>
      <span
        className={`absolute font-semibold tabular-nums ${
          size === 'sm' ? 'text-[12px]' : 'text-[14px]'
        } ${meta.textClass}`}
      >
        {clamped}
      </span>
    </div>
  );
}
