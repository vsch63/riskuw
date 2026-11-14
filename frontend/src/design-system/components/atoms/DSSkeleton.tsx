/**
 * Design System — DSSkeleton Atom
 * Loading skeleton components for text, cards, tables, avatars, etc.
 */

import { Skeleton, SkeletonProps } from 'antd';
import { cn } from '../../utils/cn';
import { ForwardRefExoticComponent, RefAttributes } from 'react';

export interface DSSkeletonProps extends Omit<SkeletonProps, 'active' | 'avatar' | 'loading' | 'round' | 'title' | 'paragraph'> {
  /** Skeleton variant */
  variant?: 'text' | 'card' | 'table' | 'avatar' | 'button' | 'input' | 'badge' | 'list' | 'detail';
  /** Number of lines for text variant */
  lines?: number;
  /** Width */
  width?: string | number;
  /** Height */
  height?: string | number;
  /** Show animation */
  active?: boolean;
  /** Rounded corners */
  round?: boolean;
}

const DSSkeleton = ((
  {
    variant = 'text',
    lines = 3,
    width,
    height,
    active = true,
    round = false,
    className,
    style,
    children,
    ...props
  }: DSSkeletonProps,
  ref: React.Ref<HTMLDivElement>,
) => {
  const skeletonStyle: React.CSSProperties = {
    ...style,
  };

  // Base skeleton props
  const baseProps = {
    active,
    loading: true,
    className: cn('ds-skeleton', className),
    style: skeletonStyle,
    ...props,
  };

  switch (variant) {
    case 'text':
      return (
        <Skeleton
          ref={ref}
          {...baseProps}
          avatar={false}
          title={false}
          paragraph={{ rows: lines, width: width || '100%' }}
        />
      );

    case 'button':
      return (
        <Skeleton
          ref={ref}
          {...baseProps}
          avatar={false}
          title={false}
          paragraph={false}
          active={active}
          style={{
            ...skeletonStyle,
            width: width || '120px',
            height: height || '40px',
            borderRadius: round ? 'var(--radius-full)' : 'var(--radius-sm)',
            display: 'inline-block',
          }}
        />
      );

    case 'input':
      return (
        <Skeleton
          ref={ref}
          {...baseProps}
          avatar={false}
          title={false}
          paragraph={false}
          active={active}
          style={{
            ...skeletonStyle,
            width: width || '100%',
            height: height || '40px',
            borderRadius: 'var(--radius-sm)',
          }}
        />
      );

    case 'badge':
      return (
        <Skeleton
          ref={ref}
          {...baseProps}
          avatar={false}
          title={false}
          paragraph={false}
          active={active}
          style={{
            ...skeletonStyle,
            width: width || '80px',
            height: height || '24px',
            borderRadius: 'var(--radius-full)',
            display: 'inline-block',
          }}
        />
      );

    case 'avatar':
      return (
        <Skeleton
          ref={ref}
          {...baseProps}
          avatar={{
            size: width || height || 'middle',
            shape: round ? 'circle' : 'square',
            active,
          }}
          title={false}
          paragraph={false}
        />
      );

    case 'card':
      return (
        <Skeleton
          ref={ref}
          {...baseProps}
          avatar={false}
          title={{ width: '40%', active }}
          paragraph={{ rows: lines, width: '100%', active }}
          active={active}
          style={{
            ...skeletonStyle,
            padding: '20px 24px',
            background: 'var(--alpha-02)',
            border: '1px solid var(--alpha-07)',
            borderRadius: 'var(--radius-md)',
          }}
        />
      );

    case 'table':
      return (
        <div ref={ref} className={cn('ds-skeleton-table', className)} style={skeletonStyle}>
          {/* Header row */}
          <div style={{ display: 'flex', padding: '12px 16px', background: 'var(--alpha-03)', borderBottom: '1px solid var(--alpha-07)' }}>
            {Array.from({ length: 5 }, (_, i) => (
              <div
                key={i}
                style={{
                  flex: 1,
                  height: '16px',
                  background: 'var(--alpha-05)',
                  borderRadius: '4px',
                  marginRight: i < 4 ? '16px' : 0,
                }}
              />
            ))}
          </div>
          {/* Data rows */}
          {Array.from({ length: 5 }, (_, rowIdx) => (
            <div
              key={rowIdx}
              style={{
                display: 'flex',
                padding: '12px 16px',
                borderBottom: rowIdx < 4 ? '1px solid var(--alpha-06)' : 'none',
              }}
            >
              {Array.from({ length: 5 }, (_, colIdx) => (
                <Skeleton
                  key={colIdx}
                  active={active}
                  avatar={false}
                  title={false}
                  paragraph={false}
                  style={{
                    flex: 1,
                    height: '16px',
                    background: 'var(--alpha-05)',
                    borderRadius: '4px',
                    marginRight: colIdx < 4 ? '16px' : 0,
                  }}
                />
              ))}
            </div>
          ))}
        </div>
      );

    case 'list':
      return (
        <div ref={ref} className={cn('ds-skeleton-list', className)} style={skeletonStyle}>
          {Array.from({ length: lines }, (_, i) => (
            <div
              key={i}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '16px',
                padding: '16px 0',
                borderBottom: i < lines - 1 ? '1px solid var(--alpha-06)' : 'none',
              }}
            >
              <Skeleton avatar={{ size: 40, shape: 'circle', active }} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <Skeleton title={{ width: '30%', active }} paragraph={{ rows: 1, width: '60%', active }} />
              </div>
              <Skeleton active={active} style={{ width: '80px', height: '24px', borderRadius: 'var(--radius-full)' }} />
            </div>
          ))}
        </div>
      );

    case 'detail':
      return (
        <div ref={ref} className={cn('ds-skeleton-detail', className)} style={skeletonStyle}>
          <div style={{ display: 'flex', gap: '24px', marginBottom: '24px' }}>
            <Skeleton avatar={{ size: 'large', shape: 'circle', active }} />
            <div style={{ flex: 1 }}>
              <Skeleton title={{ width: '50%', active }} />
              <Skeleton paragraph={{ rows: 1, width: '80%', active }} />
            </div>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '16px' }}>
            {Array.from({ length: 3 }, (_, i) => (
              <div key={i} style={{ padding: '16px', background: 'var(--alpha-02)', borderRadius: 'var(--radius-md)' }}>
                <Skeleton paragraph={{ rows: 1, width: '40%', active }} />
                <Skeleton title={{ width: '60%', active }} />
              </div>
            ))}
          </div>
        </div>
      );

    default:
      return (
        <Skeleton
          ref={ref}
          {...baseProps}
          avatar={false}
          title={false}
          paragraph={{ rows: lines, width: width || '100%' }}
        />
      );
  }
}) as ForwardRefExoticComponent<DSSkeletonProps & RefAttributes<HTMLDivElement>>;

DSSkeleton.displayName = 'DSSkeleton';

export { DSSkeleton };