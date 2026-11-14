/**
 * Design System — DSTag / DSBadge Atom
 * Styled wrapper around AntD Tag using design tokens.
 */

import { Tag, TagProps } from 'antd';
import { cn } from '../../utils/cn';
import { ForwardRefExoticComponent, RefAttributes } from 'react';

export type TagColor =
  | 'default'
  | 'primary'
  | 'success'
  | 'warning'
  | 'error'
  | 'info'
  | 'neutral'
  | 'processing';

export interface DSTagProps extends Omit<TagProps, 'color'> {
  /** Semantic color variant */
  color?: TagColor;
  /** Tag size */
  size?: 'small' | 'middle' | 'large';
  /** Show as dot + text (status indicator) */
  dot?: boolean;
  /** Icon before text */
  icon?: React.ReactNode;
  /** Closable */
  closable?: boolean;
  /** On close handler */
  onClose?: (e: React.MouseEvent<HTMLElement>) => void;
}

const colorMap: Record<TagColor, string> = {
  default: 'var(--slate-500)',
  primary: 'var(--teal-500)',
  success: 'var(--green-500)',
  warning: 'var(--amber-500)',
  error: 'var(--red-500)',
  info: 'var(--teal-500)',
  neutral: 'var(--slate-400)',
  processing: 'var(--purple-400)',
};

const colorBgMap: Record<TagColor, string> = {
  default: 'var(--alpha-1)',
  primary: 'rgba(0,212,170,0.15)',
  success: 'rgba(34,197,94,0.15)',
  warning: 'rgba(245,158,11,0.15)',
  error: 'rgba(239,68,68,0.15)',
  info: 'rgba(0,212,170,0.15)',
  neutral: 'var(--alpha-1)',
  processing: 'rgba(192,132,252,0.15)',
};

const colorTextMap: Record<TagColor, string> = {
  default: 'var(--slate-300)',
  primary: 'var(--teal-400)',
  success: 'var(--green-400)',
  warning: 'var(--amber-400)',
  error: 'var(--red-400)',
  info: 'var(--teal-400)',
  neutral: 'var(--slate-400)',
  processing: 'var(--purple-400)',
};

const DSTag = ((
  {
    color = 'default',
    size = 'middle',
    dot = false,
    icon,
    closable = false,
    onClose,
    className,
    style,
    children,
    ...props
  }: DSTagProps,
  ref: React.Ref<HTMLSpanElement>,
) => {
  const bgColor = colorBgMap[color];
  const textColor = colorTextMap[color];
  const borderColor = colorMap[color];

  const tagStyle: React.CSSProperties = {
    fontFamily: 'var(--font-mono)',
    fontSize: size === 'small' ? '10px' : size === 'large' ? '12px' : '11px',
    fontWeight: 600,
    borderRadius: size === 'small' ? '3px' : 'var(--radius-sm)',
    padding: size === 'small' ? '2px 8px' : size === 'large' ? '4px 12px' : '3px 10px',
    background: bgColor,
    border: `1px solid ${borderColor}`,
    color: textColor,
    letterSpacing: '0.04em',
    ...style,
  };

  const renderContent = () => {
    const nodes: React.ReactNode[] = [];
    if (dot) {
      nodes.push(
        <span
          key="dot"
          style={{
            display: 'inline-block',
            width: size === 'small' ? '5px' : size === 'large' ? '7px' : '6px',
            height: size === 'small' ? '5px' : size === 'large' ? '7px' : '6px',
            borderRadius: '50%',
            background: colorMap[color],
            marginRight: '6px',
            flexShrink: 0,
          }}
        />
      );
    }
    if (icon) {
      nodes.push(
        <span
          key="icon"
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            marginRight: '4px',
            color: textColor,
          }}
        >
          {icon}
        </span>
      );
    }
    nodes.push(<span key="text">{children}</span>);
    return nodes;
  };

  return (
    <Tag
      ref={ref}
      closable={closable}
      onClose={onClose}
      className={cn(className)}
      style={tagStyle}
      {...props}
    >
      {renderContent()}
    </Tag>
  );
}) as ForwardRefExoticComponent<DSTagProps & RefAttributes<HTMLSpanElement>>;

DSTag.displayName = 'DSTag';

// ── DSBadge - shorthand for dot tags ──────────────────────────────────────────
export interface DSBadgeProps extends Omit<DSTagProps, 'dot'> {
  /** Badge color */
  color?: TagColor;
  /** Badge size */
  size?: 'small' | 'middle';
  /** Show dot indicator */
  dot?: boolean;
}

const DSBadge = (({
  color = 'default',
  size = 'middle',
  dot = true,
  ...props
}: DSBadgeProps) => {
  return <DSTag color={color} size={size} dot={dot} {...props} />;
});

DSBadge.displayName = 'DSBadge';

export { DSTag, DSBadge };