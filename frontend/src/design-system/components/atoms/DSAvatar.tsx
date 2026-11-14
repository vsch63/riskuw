/**
 * Design System — DSAvatar Atom
 * Styled wrapper for user avatars with initials fallback.
 */

import { Avatar, AvatarProps } from 'antd';
import { cn } from '../../utils/cn';
import { getInitials } from '../../utils/format';
import { ForwardRefExoticComponent, RefAttributes } from 'react';

export interface DSAvatarProps extends Omit<AvatarProps, 'size' | 'shape' | 'icon'> {
  /** Avatar size */
  size?: 'small' | 'middle' | 'large' | 'xl' | number;
  /** Shape */
  shape?: 'circle' | 'square';
  /** User name for initials fallback */
  name?: string;
  /** Image source */
  src?: string;
  /** Alt text */
  alt?: string;
  /** Status indicator */
  status?: 'online' | 'offline' | 'busy' | 'away';
  /** Status size */
  statusSize?: 'small' | 'middle' | 'large';
}

const sizeMap = {
  small: 32,
  middle: 40,
  large: 56,
  xl: 72,
} as const;

const statusColorMap = {
  online: 'var(--green-500)',
  offline: 'var(--slate-500)',
  busy: 'var(--red-500)',
  away: 'var(--amber-500)',
} as const;

const statusSizeMap = {
  small: 8,
  middle: 10,
  large: 12,
} as const;

const DSAvatar = ((
  {
    size = 'middle',
    shape = 'circle',
    name,
    src,
    alt,
    status,
    statusSize = 'middle',
    className,
    style,
    children,
    ...props
  }: DSAvatarProps,
  ref: React.Ref<HTMLSpanElement>,
) => {
  const pixelSize = typeof size === 'number' ? size : sizeMap[size];
  const statusDotSize = statusSizeMap[statusSize];

  const avatarStyle: React.CSSProperties = {
    width: pixelSize,
    height: pixelSize,
    fontSize: pixelSize * 0.35,
    fontWeight: 600,
    fontFamily: 'var(--font-body)',
    background: 'var(--teal-500)',
    color: 'var(--navy-950)',
    border: '2px solid var(--navy-900)',
    boxShadow: 'var(--shadow-card)',
    ...style,
  };

  // Generate initials from name if no src and no children
  const fallbackContent = children ?? (name ? getInitials(name) : '?');

  const renderStatus = status ? (
    <span
      style={{
        position: 'absolute',
        bottom: 0,
        right: 0,
        width: statusDotSize,
        height: statusDotSize,
        borderRadius: '50%',
        background: statusColorMap[status],
        border: `2px solid var(--navy-900)`,
        boxShadow: '0 0 0 2px var(--navy-950)',
      }}
      title={status}
      aria-label={status}
    />
  ) : null;

  return (
    <span
      ref={ref}
      className={cn('ds-avatar-wrapper', className)}
      style={{
        display: 'inline-flex',
        position: 'relative',
        verticalAlign: 'middle',
      }}
      {...props}
    >
      <Avatar
        size={pixelSize}
        shape={shape}
        src={src}
        alt={alt || name || 'Avatar'}
        style={avatarStyle}
        className={cn('ds-avatar')}
        icon={fallbackContent}
      >
        {fallbackContent}
      </Avatar>
      {renderStatus}
    </span>
  );
}) as ForwardRefExoticComponent<DSAvatarProps & RefAttributes<HTMLSpanElement>>;

DSAvatar.displayName = 'DSAvatar';

export { DSAvatar };