/**
 * Design System — DSDivider Atom
 * Styled wrapper around AntD Divider using design tokens.
 */

import { Divider, DividerProps } from 'antd';
import { cn } from '../../utils/cn';
import { ForwardRefExoticComponent, RefAttributes } from 'react';

export interface DSDividerProps extends Omit<DividerProps, 'type' | 'orientation' | 'dashed' | 'plain'> {
  /** Divider type */
  type?: 'horizontal' | 'vertical';
  /** Dashed line */
  dashed?: boolean;
  /** Plain (no margins) */
  plain?: boolean;
  /** Label in the middle */
  label?: React.ReactNode;
  /** Label position */
  labelPosition?: 'left' | 'right' | 'center';
  /** Custom color */
  color?: string;
  /** Thickness */
  thickness?: number;
}

const DSDivider = ((
  {
    type = 'horizontal',
    dashed = false,
    plain = false,
    label,
    labelPosition = 'center',
    color,
    thickness = 1,
    className,
    style,
    children,
    ...props
  }: DSDividerProps,
  ref: React.Ref<HTMLDivElement>,
) => {
  const dividerStyle: React.CSSProperties = {
    borderColor: color || 'var(--alpha-08)',
    borderWidth: thickness,
    borderStyle: dashed ? 'dashed' : 'solid',
    margin: plain ? 0 : type === 'horizontal' ? '16px 0' : '0 16px',
    ...style,
  };

  return (
    <Divider
      ref={ref}
      type={type}
      dashed={dashed}
      plain={plain}
      orientation={labelPosition}
      className={cn('ds-divider', className)}
      style={dividerStyle}
      {...props}
    >
      {label || children}
    </Divider>
  );
}) as ForwardRefExoticComponent<DSDividerProps & RefAttributes<HTMLDivElement>>;

DSDivider.displayName = 'DSDivider';

// ── Section Divider with label ──────────────────────────────────────────────
export interface DSSectionDividerProps {
  /** Section title */
  title: string;
  /** Subtitle/description */
  subtitle?: string;
  /** Action button */
  action?: React.ReactNode;
  /** Divider color */
  color?: string;
  /** ClassName */
  className?: string;
  /** Style */
  style?: React.CSSProperties;
}

export function DSSectionDivider({
  title,
  subtitle,
  action,
  color,
  className,
  style,
}: DSSectionDividerProps) {
  return (
    <div
      className={cn('ds-section-divider', className)}
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        marginBottom: '16px',
        gap: '16px',
        ...style,
      }}
    >
      <div style={{ flex: 1, minWidth: 0 }}>
        <div
          style={{
            fontSize: '11px',
            fontWeight: 600,
            color: '#6b7280',
            textTransform: 'uppercase',
            letterSpacing: '0.08em',
            marginBottom: subtitle ? '4px' : 0,
            fontFamily: 'var(--font-body)',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
          }}
        >
          {title}
        </div>
        {subtitle && (
          <div
            style={{
              fontSize: '12px',
              color: 'var(--slate-400)',
              fontFamily: 'var(--font-body)',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {subtitle}
          </div>
        )}
      </div>
      <div
        style={{
          flex: '0 0 1px',
          height: '1px',
          background: color || 'var(--alpha-08)',
          minWidth: '40px',
          marginLeft: '16px',
        }}
      />
      {action && (
        <div style={{ flexShrink: 0, marginLeft: '16px' }}>{action}</div>
      )}
    </div>
  );
}

export { DSDivider };