/**
 * Design System — DSButton Atom
 * Styled wrapper around AntD Button using design tokens.
 */

import { Button, ButtonProps } from 'antd';
import { cn } from '../../utils/cn';
import { ForwardRefExoticComponent, RefAttributes } from 'react';

export interface DSButtonProps extends Omit<ButtonProps, 'type' | 'htmlType' | 'size' | 'danger'> {
  /** Button variant */
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'outline';
  /** Button size */
  size?: 'small' | 'middle' | 'large';
  /** Show loading spinner */
  loading?: boolean;
  /** Icon to show before label */
  icon?: React.ReactNode;
  /** Icon position */
  iconPosition?: 'start' | 'end';
  /** Full width */
  block?: boolean;
  /** Subtle style (less prominent) */
  subtle?: boolean;
}

const DSButton = ((
  {
    variant = 'primary',
    size = 'middle',
    loading = false,
    icon,
    iconPosition = 'start',
    block = false,
    subtle = false,
    className,
    style,
    children,
    disabled,
    ...props
  }: DSButtonProps,
  ref: React.Ref<HTMLButtonElement>,
) => {
  // Map variants to AntD types and custom styles
  const getButtonProps = () => {
    const baseStyle: React.CSSProperties = {
      fontFamily: 'var(--font-body)',
      fontWeight: 600,
      borderRadius: 'var(--radius-sm)',
      transition: 'var(--transition)',
      ...style,
    };

    switch (variant) {
      case 'primary':
        return {
          type: 'primary' as const,
          size,
          loading,
          disabled,
          block,
          style: {
            ...baseStyle,
            background: subtle ? 'transparent' : 'var(--teal-500)',
            borderColor: subtle ? 'rgba(0,212,170,0.25)' : 'var(--teal-500)',
            color: subtle ? 'var(--teal-500)' : 'var(--navy-950)',
          },
        };

      case 'secondary':
        return {
          type: 'default' as const,
          size,
          loading,
          disabled,
          block,
          style: {
            ...baseStyle,
            background: subtle ? 'transparent' : 'var(--alpha-05)',
            borderColor: subtle ? 'var(--alpha-12)' : 'var(--alpha-25)',
            color: 'var(--white)',
          },
        };

      case 'ghost':
        return {
          type: 'default' as const,
          size,
          loading,
          disabled,
          block,
          style: {
            ...baseStyle,
            background: 'transparent',
            borderColor: 'transparent',
            color: 'var(--slate-300)',
          },
        };

      case 'danger':
        return {
          type: 'default' as const,
          danger: true,
          size,
          loading,
          disabled,
          block,
          style: {
            ...baseStyle,
            background: subtle ? 'transparent' : 'var(--red-500)',
            borderColor: subtle ? 'rgba(239,68,68,0.25)' : 'var(--red-500)',
            color: subtle ? 'var(--red-500)' : 'var(--white)',
          },
        };

      case 'outline':
        return {
          type: 'default' as const,
          size,
          loading,
          disabled,
          block,
          style: {
            ...baseStyle,
            background: 'transparent',
            borderColor: 'var(--teal-500)',
            color: 'var(--teal-500)',
          },
        };

      default:
        return {
          type: 'primary' as const,
          size,
          loading,
          disabled,
          block,
          style: baseStyle,
        };
    }
  };

  const buttonProps = getButtonProps();

  const renderChildren = () => {
    if (!icon) return children;
    if (iconPosition === 'start') {
      return (
        <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          {icon}
          {children}
        </span>
      );
    }
    return (
      <span style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
        {children}
        {icon}
      </span>
    );
  };

  return (
    <Button
      ref={ref}
      {...buttonProps}
      className={cn(className, block && 'w-full')}
      {...props}
    >
      {renderChildren()}
    </Button>
  );
}) as ForwardRefExoticComponent<DSButtonProps & RefAttributes<HTMLButtonElement>>;

DSButton.displayName = 'DSButton';

export { DSButton };