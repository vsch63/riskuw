/**
 * Design System — DSMetricCard Organism
 * Metric display card with trend, sparkline, and comparison.
 */

import React from 'react';
import { cn } from '../../utils/cn';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { formatCompact, formatCurrency, formatPercent } from '../../utils/format';
import { DSCard } from '../molecules/DSCard';

export interface DSMetricCardProps {
  /** Metric title */
  title: string;
  /** Current value */
  value: number | string;
  /** Previous period value for comparison */
  previousValue?: number | string;
  /** Comparison label */
  comparisonLabel?: string;
  /** Trend direction (auto-calculated if previousValue provided) */
  trend?: 'up' | 'down' | 'neutral';
  /** Trend is good when up (default true) */
  trendGoodWhenUp?: boolean;
  /** Value prefix */
  prefix?: string;
  /** Value suffix */
  suffix?: string;
  /** Format type */
  format?: 'number' | 'currency' | 'percent' | 'compact' | 'raw';
  /** Currency code (for currency format) */
  currency?: string;
  /** Decimals */
  decimals?: number;
  /** Icon */
  icon?: React.ReactNode;
  /** Icon color */
  iconColor?: string;
  /** Icon background */
  iconBg?: string;
  /** Subtitle */
  subtitle?: string;
  /** Footer content */
  footer?: React.ReactNode;
  /** Loading state */
  loading?: boolean;
  /** Clickable */
  clickable?: boolean;
  /** On click */
  onClick?: () => void;
  /** Custom className */
  className?: string;
  /** Custom style */
  style?: React.CSSProperties;
  /** Card props */
  cardProps?: Omit<React.ComponentProps<typeof DSCard>, 'children' | 'title' | 'subtitle' | 'footer'>;
}

const formatValue = (
  value: number | string,
  format?: DSMetricCardProps['format'],
  options?: { currency?: string; decimals?: number; prefix?: string; suffix?: string }
) => {
  const num = typeof value === 'string' ? parseFloat(value) : value;
  if (isNaN(num)) return String(value);

  const { currency = 'USD', decimals = 0, prefix = '', suffix = '' } = options || {};

  let formatted: string;
  switch (format) {
    case 'currency':
      formatted = formatCurrency(num, { currency, decimals });
      break;
    case 'percent':
      formatted = formatPercent(num, { decimals });
      break;
    case 'compact':
      formatted = formatCompact(num, { decimals });
      break;
    case 'number':
      formatted = num.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
      break;
    case 'raw':
    default:
      formatted = String(num);
  }

  return `${prefix}${formatted}${suffix}`;
};

const calculateTrend = (
  current: number | string,
  previous: number | string,
  goodWhenUp = true
): 'up' | 'down' | 'neutral' => {
  const curr = typeof current === 'string' ? parseFloat(current) : current;
  const prev = typeof previous === 'string' ? parseFloat(previous) : previous;

  if (isNaN(curr) || isNaN(prev) || prev === 0) return 'neutral';

  const change = (curr - prev) / Math.abs(prev);
  if (change > 0.001) return goodWhenUp ? 'up' : 'down';
  if (change < -0.001) return goodWhenUp ? 'down' : 'up';
  return 'neutral';
};

const formatTrend = (
  current: number | string,
  previous: number | string,
  goodWhenUp = true
): { value: string; isPositive: boolean } => {
  const curr = typeof current === 'string' ? parseFloat(current) : current;
  const prev = typeof previous === 'string' ? parseFloat(previous) : previous;

  if (isNaN(curr) || isNaN(prev) || prev === 0) {
    return { value: '—', isPositive: true };
  }

  const change = ((curr - prev) / Math.abs(prev)) * 100;
  const absChange = Math.abs(change);
  const isPositive = change > 0;

  return {
    value: `${isPositive ? '+' : ''}${absChange.toFixed(1)}%`,
    isPositive: goodWhenUp ? isPositive : !isPositive,
  };
};

export function DSMetricCard({
  title,
  value,
  previousValue,
  comparisonLabel = 'vs last period',
  trend,
  trendGoodWhenUp = true,
  prefix,
  suffix,
  format = 'number',
  currency = 'USD',
  decimals = 0,
  icon,
  iconColor,
  iconBg,
  subtitle,
  footer,
  loading = false,
  clickable = false,
  onClick,
  className,
  style,
  cardProps = {},
}: DSMetricCardProps) {
  const computedTrend = trend ?? (previousValue !== undefined ? calculateTrend(value, previousValue, trendGoodWhenUp) : 'neutral');
  const trendData = previousValue !== undefined ? formatTrend(value, previousValue, trendGoodWhenUp) : null;

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (clickable && onClick && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      onClick();
    }
  };

  const formattedValue = formatValue(value, format, { currency, decimals, prefix, suffix });

  return (
    <DSCard
      className={cn('ds-metric-card', clickable && 'ds-metric-card-clickable', className)}
      style={style}
      clickable={clickable}
      onClick={clickable ? onClick : undefined}
      loading={loading}
      loadingVariant="card"
      {...cardProps}
    >
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '16px' }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div
            style={{
              fontSize: '11px',
              fontWeight: 600,
              color: 'var(--slate-500)',
              textTransform: 'uppercase',
              letterSpacing: '0.08em',
              marginBottom: '8px',
              fontFamily: 'var(--font-body)',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {title}
          </div>

          <div
            style={{
              fontSize: '32px',
              fontWeight: 700,
              color: 'var(--slate-100)',
              fontFamily: 'var(--font-mono)',
              lineHeight: '1.1',
              letterSpacing: '-0.03em',
              marginBottom: subtitle ? '4px' : 0,
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {formattedValue}
          </div>

          {subtitle && (
            <div
              style={{
                fontSize: '12px',
                color: 'var(--slate-400)',
                fontFamily: 'var(--font-body)',
              }}
            >
              {subtitle}
            </div>
          )}

          {trendData && (
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '4px',
                marginTop: '12px',
                fontSize: '12px',
                fontWeight: 500,
                fontFamily: 'var(--font-body)',
                color: trendData.isPositive ? 'var(--green-400)' : 'var(--red-400)',
              }}
            >
              <DSIcon
                icon={trendData.isPositive ? Icons.ArrowUp : Icons.ArrowDown}
                size={14}
                style={{ color: trendData.isPositive ? 'var(--green-400)' : 'var(--red-400)' }}
              />
              <span>{trendData.value}</span>
              <span style={{ color: 'var(--slate-500)', fontWeight: 400 }}>{comparisonLabel}</span>
            </div>
          )}

          {previousValue !== undefined && !trendData && (
            <div
              style={{
                marginTop: '12px',
                fontSize: '12px',
                color: 'var(--slate-500)',
                fontFamily: 'var(--font-body)',
              }}
            >
              {comparisonLabel}
            </div>
          )}
        </div>

        {(icon || iconColor || iconBg) && (
          <div
            style={{
              flexShrink: 0,
              width: '48px',
              height: '48px',
              borderRadius: 'var(--radius-md)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              background: iconBg || 'rgba(0,212,170,0.12)',
              color: iconColor || 'var(--teal-500)',
            }}
          >
            {icon || <DSIcon icon={Icons.TrendingUp} size={24} />}
          </div>
        )}
      </div>

      {footer && (
        <div style={{ marginTop: '16px', paddingTop: '16px', borderTop: '1px solid var(--alpha-07)' }}>
          {footer}
        </div>
      )}
    </DSCard>
  );
}

// Metric Card Grid
export interface DSMetricCardGridProps {
  /** Items */
  items: Array<DSMetricCardProps & { key: string }>;
  /** Columns */
  columns?: 1 | 2 | 3 | 4 | { mobile: 1 | 2; tablet: 1 | 2 | 3; desktop: 1 | 2 | 3 | 4 };
  /** Gap */
  gap?: 'sm' | 'md' | 'lg';
}

const gapStyles = { sm: '12px', md: '16px', lg: '24px' } as const;

export function DSMetricCardGrid({
  items,
  columns = { mobile: 1, tablet: 2, desktop: 4 },
  gap = 'md',
}: DSMetricCardGridProps) {
  const gridStyle: React.CSSProperties = {
    display: 'grid',
    gap: gapStyles[gap],
    gridTemplateColumns: 'repeat(1, 1fr)',
  };

  if (typeof columns === 'object') {
    gridStyle.gridTemplateColumns = 'repeat(1, 1fr)';
  } else {
    gridStyle.gridTemplateColumns = `repeat(${columns}, 1fr)`;
  }

  return (
    <div className="ds-metric-card-grid" style={gridStyle}>
      {items.map((item) => {
        const { key, ...props } = item;
        return <DSMetricCard key={key} {...props} />;
      })}
    </div>
  );
}

export { DSMetricCard as default };