/**
 * Design System — PageLayout Layout
 * Standard page container with header, breadcrumbs, content area, and footer.
 */

import React from 'react';
import { Breadcrumb, BreadcrumbProps } from 'antd';
import { cn } from '../../utils/cn';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { DSButton } from '../atoms/DSButton';
import { DSThemeToggleCompact } from '../organisms/DSThemeToggle';
import { DSNotificationCenter } from '../organisms/DSNotificationCenter';

export interface PageLayoutProps {
  /** Page title */
  title: string;
  /** Page subtitle */
  subtitle?: string;
  /** Page content */
  children: React.ReactNode;
  /** Breadcrumbs */
  breadcrumbs?: BreadcrumbProps['items'];
  /** Header actions */
  headerActions?: React.ReactNode;
  /** Show theme toggle */
  showThemeToggle?: boolean;
  /** Show notification center */
  showNotifications?: boolean;
  /** Notification props */
  notificationProps?: React.ComponentProps<typeof DSNotificationCenter>;
  /** Custom className */
  className?: string;
  /** Custom style */
  style?: React.CSSProperties;
  /** Header className */
  headerClassName?: string;
  /** Header style */
  headerStyle?: React.CSSProperties;
  /** Content className */
  contentClassName?: string;
  /** Content style */
  contentStyle?: React.CSSProperties;
  /** Footer */
  footer?: React.ReactNode;
  /** Footer className */
  footerClassName?: string;
  /** Footer style */
  footerStyle?: React.CSSProperties;
  /** Max content width */
  maxWidth?: number | string;
  /** Padding */
  padding?: 'none' | 'sm' | 'md' | 'lg';
  /** Background */
  background?: 'default' | 'secondary' | 'transparent';
}

const paddingStyles = {
  none: { padding: 0 },
  sm: { padding: '16px 20px' },
  md: { padding: '24px 32px' },
  lg: { padding: '32px 40px' },
} as const;

const backgroundStyles = {
  default: { background: 'var(--slate-950)', minHeight: '100vh' },
  secondary: { background: 'var(--slate-900)', minHeight: '100vh' },
  transparent: { background: 'transparent', minHeight: 'auto' },
} as const;

export function PageLayout({
  title,
  subtitle,
  children,
  breadcrumbs,
  headerActions,
  showThemeToggle = true,
  showNotifications = true,
  notificationProps = {},
  className,
  style,
  headerClassName,
  headerStyle,
  contentClassName,
  contentStyle,
  footer,
  footerClassName,
  footerStyle,
  maxWidth = '1440px',
  padding = 'md',
  background = 'default',
}: PageLayoutProps) {
  const pageStyle: React.CSSProperties = {
    ...backgroundStyles[background],
    ...style,
  };

  const contentWrapperStyle: React.CSSProperties = {
    maxWidth,
    margin: '0 auto',
    width: '100%',
    ...paddingStyles[padding],
    ...contentStyle,
  };

  const headerContent = (
    <div
      className={cn('ds-page-header', headerClassName)}
      style={{
        display: 'flex',
        alignItems: 'flex-start',
        justifyContent: 'space-between',
        gap: '24px',
        flexWrap: 'wrap',
        marginBottom: '24px',
        paddingBottom: '16px',
        borderBottom: '1px solid var(--alpha-07)',
        ...headerStyle,
      }}
    >
      <div style={{ flex: 1, minWidth: 0 }}>
        {breadcrumbs && breadcrumbs.length > 0 && (
          <Breadcrumb
            items={breadcrumbs}
            separator={<DSIcon icon={Icons.ChevronRight} size={14} style={{ color: 'var(--slate-500)' }} />}
            style={{ marginBottom: '12px', fontSize: '13px' }}
            itemRender={(route, params, routes, paths) => (
              route.path ? (
                <a href={route.path} style={{ color: 'var(--slate-400)', transition: 'var(--transition)' }} onMouseEnter={(e) => e.currentTarget.style.color = 'var(--teal-500)'} onMouseLeave={(e) => e.currentTarget.style.color = 'var(--slate-400)'}>
                  {route.label}
                </a>
              ) : (
                <span style={{ color: 'var(--slate-200)', fontWeight: 500 }}>{route.label}</span>
              )
            )}
          />
        )}
        <div style={{ display: 'flex', alignItems: 'baseline', gap: '12px', flexWrap: 'wrap' }}>
          <h1
            style={{
              fontSize: '28px',
              fontWeight: 700,
              color: 'var(--slate-100)',
              fontFamily: 'var(--font-display)',
              letterSpacing: '-0.02em',
              lineHeight: '1.2',
              margin: 0,
            }}
          >
            {title}
          </h1>
          {subtitle && (
            <span
              style={{
                fontSize: '14px',
                color: 'var(--slate-400)',
                fontFamily: 'var(--font-body)',
                lineHeight: '1.5',
                paddingTop: '4px',
              }}
            >
              {subtitle}
            </span>
          )}
        </div>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexShrink: 0 }}>
        {headerActions}
        {showThemeToggle && <DSThemeToggleCompact />}
        {showNotifications && <DSNotificationCenter {...notificationProps} />}
      </div>
    </div>
  );

  return (
    <div className={cn('ds-page-layout', className)} style={pageStyle}>
      <header style={{ padding: '0 32px' }}>{headerContent}</header>

      <main className={cn('ds-page-content', contentClassName)} style={contentWrapperStyle}>
        {children}
      </main>

      {footer && (
        <footer
          className={cn('ds-page-footer', footerClassName)}
          style={{
            padding: '24px 32px',
            borderTop: '1px solid var(--alpha-07)',
            marginTop: 'auto',
            ...footerStyle,
          }}
        >
          <div style={{ maxWidth, margin: '0 auto', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '16px' }}>
            {footer}
          </div>
        </footer>
      )}
    </div>
  );
}

// Section layout for content areas
export interface SectionLayoutProps {
  /** Section title */
  title?: string;
  /** Section subtitle */
  subtitle?: string;
  /** Children */
  children: React.ReactNode;
  /** Actions */
  actions?: React.ReactNode;
  /** ClassName */
  className?: string;
  /** Style */
  style?: React.CSSProperties;
  /** Title className */
  titleClassName?: string;
  /** Content className */
  contentClassName?: string;
  /** Divider */
  divider?: boolean;
  /** Margin bottom */
  marginBottom?: string | number;
}

export function SectionLayout({
  title,
  subtitle,
  children,
  actions,
  className,
  style,
  titleClassName,
  contentClassName,
  divider = true,
  marginBottom = '24px',
}: SectionLayoutProps) {
  return (
    <section className={cn('ds-section', className)} style={{ marginBottom, ...style }}>
      {(title || actions) && (
        <div
          className={cn('ds-section-header', titleClassName)}
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '16px',
            marginBottom: '16px',
            flexWrap: 'wrap',
          }}
        >
          <div>
            {title && (
              <h2
                style={{
                  fontSize: '18px',
                  fontWeight: 600,
                  color: 'var(--slate-200)',
                  fontFamily: 'var(--font-display)',
                  letterSpacing: '-0.02em',
                  margin: 0,
                  lineHeight: '1.3',
                }}
              >
                {title}
              </h2>
            )}
            {subtitle && (
              <p
                style={{
                  fontSize: '13px',
                  color: 'var(--slate-400)',
                  fontFamily: 'var(--font-body)',
                  margin: '4px 0 0',
                  lineHeight: '1.5',
                }}
              >
                {subtitle}
              </p>
            )}
          </div>
          {actions && <div style={{ flexShrink: 0 }}>{actions}</div>}
        </div>
      )}
      {divider && title && (
        <div style={{ height: '1px', background: 'var(--alpha-07)', marginBottom: '16px' }} />
      )}
      <div className={cn('ds-section-content', contentClassName)}>{children}</div>
    </section>
  );
}

// Grid layout
export interface GridLayoutProps {
  /** Children */
  children: React.ReactNode;
  /** Columns */
  columns?: 1 | 2 | 3 | 4 | 5 | 6 | 12 | { mobile: number; tablet: number; desktop: number };
  /** Gap */
  gap?: 'sm' | 'md' | 'lg' | 'xl';
  /** ClassName */
  className?: string;
  /** Style */
  style?: React.CSSProperties;
}

const gridGapStyles = { sm: '12px', md: '16px', lg: '24px', xl: '32px' } as const;

export function GridLayout({
  children,
  columns = { mobile: 1, tablet: 2, desktop: 3 },
  gap = 'md',
  className,
  style,
}: GridLayoutProps) {
  const gridStyle: React.CSSProperties = {
    display: 'grid',
    gap: gridGapStyles[gap],
    gridTemplateColumns: 'repeat(1, 1fr)',
    ...style,
  };

  if (typeof columns === 'object') {
    gridStyle.gridTemplateColumns = 'repeat(1, 1fr)';
  } else {
    gridStyle.gridTemplateColumns = `repeat(${columns}, 1fr)`;
  }

  return <div className={cn('ds-grid-layout', className)} style={gridStyle}>{children}</div>;
}

// Stack layout
export interface StackLayoutProps {
  /** Children */
  children: React.ReactNode;
  /** Direction */
  direction?: 'vertical' | 'horizontal';
  /** Gap */
  gap?: 'sm' | 'md' | 'lg' | 'xl';
  /** Align */
  align?: 'start' | 'center' | 'end' | 'stretch';
  /** Justify */
  justify?: 'start' | 'center' | 'end' | 'between' | 'around';
  /** Wrap */
  wrap?: boolean;
  /** ClassName */
  className?: string;
  /** Style */
  style?: React.CSSProperties;
}

const stackGapStyles = { sm: '8px', md: '16px', lg: '24px', xl: '32px' } as const;

export function StackLayout({
  children,
  direction = 'vertical',
  gap = 'md',
  align = 'stretch',
  justify = 'start',
  wrap = false,
  className,
  style,
}: StackLayoutProps) {
  const stackStyle: React.CSSProperties = {
    display: 'flex',
    flexDirection: direction,
    gap: stackGapStyles[gap],
    alignItems: align,
    justifyContent: justify,
    flexWrap: wrap ? 'wrap' : 'nowrap',
    ...style,
  };

  return <div className={cn('ds-stack-layout', className)} style={stackStyle}>{children}</div>;
}

export { PageLayout as default };