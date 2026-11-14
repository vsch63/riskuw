/**
 * Design System — DSCard Molecule
 * Elevated surface with consistent padding, border, shadow.
 */

import { cn } from '../../utils/cn';

export interface DSCardProps {
  /** Card title */
  title?: React.ReactNode;
  /** Card subtitle */
  subtitle?: React.ReactNode;
  /** Card content */
  children: React.ReactNode;
  /** Additional header actions */
  actions?: React.ReactNode;
  /** Card elevation level */
  elevation?: 'none' | 'sm' | 'md' | 'lg';
  /** Padding size */
  padding?: 'none' | 'sm' | 'md' | 'lg';
  /** Hoverable */
  hoverable?: boolean;
  /** Clickable (adds cursor pointer) */
  clickable?: boolean;
  /** On click handler */
  onClick?: () => void;
  /** Bordered */
  bordered?: boolean;
  /** Custom className */
  className?: string;
  /** Custom style */
  style?: React.CSSProperties;
  /** Footer content */
  footer?: React.ReactNode;
  /** Loading state */
  loading?: boolean;
  /** Loading variant */
  loadingVariant?: 'card' | 'table' | 'list' | 'detail';
}

const elevationStyles = {
  none: { boxShadow: 'none', border: '1px solid var(--alpha-07)' },
  sm: { boxShadow: 'var(--shadow-card)', border: '1px solid var(--alpha-07)' },
  md: { boxShadow: 'var(--shadow-card)', border: '1px solid var(--alpha-07)' },
  lg: { boxShadow: 'var(--shadow-card-elevated)', border: '1px solid var(--alpha-09)' },
} as const;

const paddingStyles = {
  none: { padding: 0 },
  sm: { padding: '12px 16px' },
  md: { padding: '20px 24px' },
  lg: { padding: '24px 32px' },
} as const;

export function DSCard({
  title,
  subtitle,
  children,
  actions,
  elevation = 'md',
  padding = 'md',
  hoverable = false,
  clickable = false,
  onClick,
  bordered = true,
  className,
  style,
  footer,
  loading = false,
  loadingVariant = 'card',
}: DSCardProps) {
  const cardStyle: React.CSSProperties = {
    background: 'var(--alpha-02)',
    borderRadius: 'var(--radius-md)',
    transition: 'var(--transition)',
    cursor: clickable ? 'pointer' : 'default',
    ...elevationStyles[elevation],
    ...paddingStyles[padding],
    ...style,
  };

  if (!bordered) {
    cardStyle.border = 'none';
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (clickable && onClick && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      onClick();
    }
  };

  if (loading) {
    // Import DSSkeleton dynamically to avoid circular deps
    const { DSSkeleton } = require('./DSSkeleton');
    return (
      <div
        className={cn('ds-card', 'ds-card-loading', className)}
        style={cardStyle}
        onClick={clickable ? onClick : undefined}
        onKeyDown={clickable ? handleKeyDown : undefined}
        tabIndex={clickable ? 0 : undefined}
        role={clickable ? 'button' : undefined}
        aria-busy="true"
      >
        <DSSkeleton variant={loadingVariant} />
      </div>
    );
  }

  return (
    <div
      className={cn('ds-card', hoverable && 'ds-card-hoverable', clickable && 'ds-card-clickable', className)}
      style={cardStyle}
      onClick={clickable ? onClick : undefined}
      onKeyDown={clickable ? handleKeyDown : undefined}
      tabIndex={clickable ? 0 : undefined}
      role={clickable ? 'button' : undefined}
    >
      {(title || actions) && (
        <div
          style={{
            display: 'flex',
            alignItems: 'flex-start',
            justifyContent: 'space-between',
            marginBottom: subtitle ? '8px' : '16px',
            gap: '16px',
          }}
        >
          <div style={{ flex: 1, minWidth: 0 }}>
            {title && (
              <div
                style={{
                  fontSize: '16px',
                  fontWeight: 600,
                  color: 'var(--slate-200)',
                  fontFamily: 'var(--font-display)',
                  letterSpacing: '-0.02em',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                }}
              >
                {title}
              </div>
            )}
            {subtitle && (
              <div
                style={{
                  fontSize: '12px',
                  color: 'var(--slate-400)',
                  fontFamily: 'var(--font-body)',
                  marginTop: '4px',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                }}
              >
                {subtitle}
              </div>
            )}
          </div>
          {actions && (
            <div style={{ flexShrink: 0, marginLeft: '16px' }}>{actions}</div>
          )}
        </div>
      )}

      <div style={{ width: '100%' }}>{children}</div>

      {footer && (
        <div
          style={{
            marginTop: '16px',
            paddingTop: '16px',
            borderTop: '1px solid var(--alpha-07)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'flex-end',
            gap: '12px',
          }}
        >
          {footer}
        </div>
      )}
    </div>
  );
}

// ── DSCardGrid — responsive grid of cards ────────────────────────────────────
export interface DSCardGridProps {
  /** Card items */
  items: Array<{
    title?: React.ReactNode;
    subtitle?: React.ReactNode;
    children: React.ReactNode;
    actions?: React.ReactNode;
    footer?: React.ReactNode;
    key: string;
    className?: string;
  }>;
  /** Number of columns */
  columns?: 1 | 2 | 3 | 4 | { mobile: 1 | 2; tablet: 1 | 2 | 3; desktop: 1 | 2 | 3 | 4 };
  /** Gap between cards */
  gap?: 'sm' | 'md' | 'lg';
  /** Card props applied to all */
  cardProps?: Omit<DSCardProps, 'children' | 'title' | 'subtitle' | 'actions' | 'footer'>;
}

const gapStyles = {
  sm: '12px',
  md: '16px',
  lg: '24px',
} as const;

export function DSCardGrid({
  items,
  columns = { mobile: 1, tablet: 2, desktop: 3 },
  gap = 'md',
  cardProps = {},
}: DSCardGridProps) {
  const gridStyle: React.CSSProperties = {
    display: 'grid',
    gap: gapStyles[gap],
    gridTemplateColumns: 'repeat(1, 1fr)',
  };

  // Responsive grid via CSS (simplified - could use useMediaQuery)
  if (typeof columns === 'object') {
    gridStyle.gridTemplateColumns = 'repeat(1, 1fr)'; // mobile first
  } else {
    gridStyle.gridTemplateColumns = `repeat(${columns}, 1fr)`;
  }

  return (
    <div className="ds-card-grid" style={gridStyle}>
      {items.map((item) => (
        <DSCard key={item.key} title={item.title} subtitle={item.subtitle} actions={item.actions} footer={item.footer} {...cardProps}>
          {item.children}
        </DSCard>
      ))}
    </div>
  );
}