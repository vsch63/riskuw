/**
 * Design System — DSNotificationCenter Organism
 * Notification bell with dropdown panel, mark as read, filtering.
 */

import React from 'react';
import { Dropdown, Menu, Button, Badge, Avatar, Spin, Divider, Empty } from 'antd';
import { BellOutlined, CheckOutlined, DeleteOutlined, MailOutlined, WarningOutlined, CheckCircleOutlined } from '@ant-design/icons';
import { cn } from '../../utils/cn';
import { formatRelativeTime } from '../../utils/format';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { DSButton } from '../atoms/DSButton';
import { DSAvatar } from '../atoms/DSAvatar';
import { DSDivider } from '../atoms/DSDivider';
import { useDSToast } from '../molecules/DSToast';

export interface DSNotification {
  id: string;
  type: 'info' | 'success' | 'warning' | 'error' | 'system';
  title: string;
  message?: string;
  timestamp: Date | string | number;
  read: boolean;
  action?: {
    label: string;
    onClick: () => void;
    variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'outline';
  };
  link?: string;
  avatar?: React.ReactNode;
  avatarSrc?: string;
  category?: string;
  data?: Record<string, any>;
}

export interface DSNotificationCenterProps {
  /** Notifications */
  notifications: DSNotification[];
  /** Unread count */
  unreadCount?: number;
  /** On notification click */
  onNotificationClick?: (notification: DSNotification) => void;
  /** On mark all read */
  onMarkAllRead?: () => void;
  /** On mark single read */
  onMarkRead?: (id: string) => void;
  /** On delete */
  onDelete?: (id: string) => void;
  /** On load more */
  onLoadMore?: () => void;
  /** Has more */
  hasMore?: boolean;
  /** Loading */
  loading?: boolean;
  /** Trigger element */
  trigger?: React.ReactNode;
  /** Dropdown width */
  dropdownWidth?: number;
  /** Max height */
  maxHeight?: number;
  /** Show avatar */
  showAvatar?: boolean;
  /** Group by date */
  groupByDate?: boolean;
  /** Empty state */
  emptyContent?: React.ReactNode;
  /** ClassName */
  className?: string;
  /** Style */
  style?: React.CSSProperties;
  /** Bell button props */
  bellButtonProps?: React.ComponentProps<typeof Button>;
  /** Placement */
  placement?: 'bottomLeft' | 'bottomRight' | 'topLeft' | 'topRight';
}

const typeIcons: Record<DSNotification['type'], React.ReactNode> = {
  info: <DSIcon icon={Icons.InfoCircle} size={16} className="ds-notif-icon-info" />,
  success: <DSIcon icon={Icons.CheckCircle} size={16} className="ds-notif-icon-success" />,
  warning: <DSIcon icon={Icons.Warning} size={16} className="ds-notif-icon-warning" />,
  error: <DSIcon icon={Icons.ErrorCircle} size={16} className="ds-notif-icon-error" />,
  system: <DSIcon icon={Icons.Setting} size={16} className="ds-notif-icon-system" />,
};

const typeColors: Record<DSNotification['type'], string> = {
  info: 'var(--blue-500)',
  success: 'var(--green-500)',
  warning: 'var(--amber-500)',
  error: 'var(--red-500)',
  system: 'var(--slate-500)',
};

export function DSNotificationCenter({
  notifications,
  unreadCount,
  onNotificationClick,
  onMarkAllRead,
  onMarkRead,
  onDelete,
  onLoadMore,
  hasMore = false,
  loading = false,
  trigger,
  dropdownWidth = 420,
  maxHeight = 480,
  showAvatar = true,
  groupByDate = true,
  emptyContent,
  className,
  style,
  bellButtonProps,
  placement = 'bottomRight',
}: DSNotificationCenterProps) {
  const computedUnreadCount = unreadCount ?? notifications.filter((n) => !n.read).length;
  const { success: toastSuccess } = useDSToast();

  const handleNotificationClick = (notification: DSNotification) => {
    if (!notification.read && onMarkRead) {
      onMarkRead(notification.id);
    }
    onNotificationClick?.(notification);
    if (notification.link) {
      window.location.href = notification.link;
    }
    if (notification.action?.onClick) {
      notification.action.onClick();
    }
  };

  const handleMarkAllRead = async () => {
    if (onMarkAllRead) {
      await onMarkAllRead();
    }
    toastSuccess('All notifications marked as read');
  };

  const handleDelete = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    if (onDelete) {
      onDelete(id);
    }
  };

  const handleMarkRead = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    if (onMarkRead) {
      onMarkRead(id);
    }
  };

  // Group notifications by date
  const groupedNotifications = React.useMemo(() => {
    if (!groupByDate) return [{ date: null, items: notifications }];

    const groups = new Map<string, DSNotification[]>();

    notifications.forEach((n) => {
      const date = new Date(n.timestamp);
      const key = date.toLocaleDateString(undefined, { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key)!.push(n);
    });

    return Array.from(groups.entries()).map(([date, items]) => ({ date, items }));
  }, [notifications, groupByDate]);

  const renderNotificationItem = (notification: DSNotification) => (
    <div
      key={notification.id}
      className={cn('ds-notification-item', !notification.read && 'ds-notification-unread')}
      style={{
        display: 'flex',
        gap: '12px',
        padding: '12px',
        borderRadius: 'var(--radius-sm)',
        background: !notification.read ? 'rgba(0,212,170,0.04)' : 'transparent',
        border: !notification.read ? '1px solid rgba(0,212,170,0.1)' : 'none',
        transition: 'var(--transition)',
        cursor: onNotificationClick ? 'pointer' : 'default',
      }}
      onClick={() => handleNotificationClick(notification)}
      onMouseEnter={(e) => { e.currentTarget.style.background = 'var(--alpha-03)'; }}
      onMouseLeave={(e) => { e.currentTarget.style.background = !notification.read ? 'rgba(0,212,170,0.04)' : 'transparent'; }}
    >
      {showAvatar && (
        <div style={{ flexShrink: 0, marginTop: '2px' }}>
          {notification.avatar ? (
            <DSAvatar src={notification.avatarSrc} size="sm" shape="circle">
              {notification.avatar}
            </DSAvatar>
          ) : (
            <DSAvatar size="sm" shape="circle" style={{ background: typeColors[notification.type] }}>
              {typeIcons[notification.type]}
            </DSAvatar>
          )}
        </div>
      )}

      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '8px' }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div
              style={{
                fontSize: '13px',
                fontWeight: !notification.read ? 600 : 400,
                color: 'var(--slate-200)',
                fontFamily: 'var(--font-body)',
                lineHeight: '1.4',
                marginBottom: notification.message ? '4px' : 0,
              }}
            >
              {notification.title}
            </div>
            {notification.message && (
              <div
                style={{
                  fontSize: '12px',
                  color: 'var(--slate-400)',
                  fontFamily: 'var(--font-body)',
                  lineHeight: '1.5',
                  display: '-webkit-box',
                  WebkitLineClamp: 2,
                  WebkitBoxOrient: 'vertical',
                  overflow: 'hidden',
                }}
              >
                {notification.message}
              </div>
            )}
            {notification.category && (
              <span
                style={{
                  display: 'inline-block',
                  marginTop: '6px',
                  padding: '2px 8px',
                  fontSize: '10px',
                  fontWeight: 500,
                  color: 'var(--slate-500)',
                  background: 'var(--alpha-05)',
                  borderRadius: 'var(--radius-full)',
                  textTransform: 'uppercase',
                  letterSpacing: '0.04em',
                }}
              >
                {notification.category}
              </span>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '4px', flexShrink: 0 }}>
            <span
              style={{
                fontSize: '11px',
                color: 'var(--slate-500)',
                fontFamily: 'var(--font-mono)',
                whiteSpace: 'nowrap',
              }}
            >
              {formatRelativeTime(notification.timestamp)}
            </span>
            {!notification.read && (
              <button
                onClick={(e) => handleMarkRead(e, notification.id)}
                style={{
                  background: 'transparent',
                  border: 'none',
                  padding: '4px',
                  color: 'var(--slate-500)',
                  cursor: 'pointer',
                  borderRadius: 'var(--radius-sm)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
                aria-label="Mark as read"
              >
                <DSIcon icon={Icons.Check} size={14} />
              </button>
            )}
            <button
              onClick={(e) => handleDelete(e, notification.id)}
              style={{
                background: 'transparent',
                border: 'none',
                padding: '4px',
                color: 'var(--slate-500)',
                cursor: 'pointer',
                borderRadius: 'var(--radius-sm)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
              aria-label="Delete notification"
            >
              <DSIcon icon={Icons.Delete} size={14} />
            </button>
          </div>
        </div>

        {notification.action && (
          <div style={{ marginTop: '8px' }}>
            <DSButton
              size="small"
              variant={notification.action.variant || 'ghost'}
              onClick={(e) => {
                e.stopPropagation();
                notification.action?.onClick();
              }}
            >
              {notification.action.label}
            </DSButton>
          </div>
        )}
      </div>
    </div>
  );

  const renderGroup = ({ date, items }: { date: string | null; items: DSNotification[] }) => (
    <div key={date || 'ungrouped'}>
      {date && (
        <div
          style={{
            fontSize: '11px',
            fontWeight: 600,
            color: 'var(--slate-500)',
            textTransform: 'uppercase',
            letterSpacing: '0.08em',
            padding: '8px 12px 4px',
            fontFamily: 'var(--font-body)',
          }}
        >
          {date}
        </div>
      )}
      {items.map(renderNotificationItem)}
    </div>
  );

  const dropdownContent = (
    <div style={{ width: dropdownWidth, maxHeight, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
      {/* Header */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '16px',
          borderBottom: '1px solid var(--alpha-07)',
          flexShrink: 0,
        }}
      >
        <div
          style={{
            fontSize: '14px',
            fontWeight: 600,
            color: 'var(--slate-200)',
            fontFamily: 'var(--font-display)',
          }}
        >
          Notifications
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          {computedUnreadCount > 0 && (
            <span
              style={{
                fontSize: '11px',
                fontWeight: 600,
                color: 'var(--teal-500)',
                background: 'rgba(0,212,170,0.12)',
                padding: '2px 8px',
                borderRadius: 'var(--radius-full)',
              }}
            >
              {computedUnreadCount} unread
            </span>
          )}
          {computedUnreadCount > 0 && (
            <DSButton size="small" variant="ghost" onClick={handleMarkAllRead}>
              Mark all read
            </DSButton>
          )}
        </div>
      </div>

      {/* List */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '8px 0' }}>
        {loading ? (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '200px' }}>
            <Spin size="small" />
          </div>
        ) : notifications.length === 0 ? (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description={emptyContent || 'No notifications yet'}
            style={{ padding: '48px 16px' }}
          />
        ) : (
          <>
            {groupedNotifications.map(renderGroup)}
            {hasMore && (
              <div style={{ padding: '16px', textAlign: 'center' }}>
                <DSButton size="small" variant="ghost" onClick={onLoadMore}>
                  Load more
                </DSButton>
              </div>
            )}
          </>
        )}
      </div>

      {/* Footer */}
      {notifications.length > 0 && (
        <div
          style={{
            padding: '12px 16px',
            borderTop: '1px solid var(--alpha-07)',
            flexShrink: 0,
          }}
        >
          <DSButton size="small" variant="ghost" block onClick={() => {}}>
            View all notifications
          </DSButton>
        </div>
      )}
    </div>
  );

  const bellTrigger = trigger || (
    <Button
      type="text"
      className={cn('ds-notification-bell', className)}
      style={{
        position: 'relative',
        padding: '8px',
        color: 'var(--slate-400)',
        ...style,
        ...bellButtonProps?.style,
      }}
      {...bellButtonProps}
    >
      <DSIcon icon={Icons.Bell} size={20} />
      {computedUnreadCount > 0 && (
        <Badge
          count={computedUnreadCount > 99 ? 99 : computedUnreadCount}
          showZero={false}
          style={{
            position: 'absolute',
            top: 2,
            right: 2,
            transform: 'translate(50%, -50%)',
            boxShadow: 'var(--shadow-card)',
          }}
        />
      )}
    </Button>
  );

  return (
    <Dropdown
      menu={{
        items: [],
      }}
      placement={placement}
      overlay={dropdownContent}
      trigger={['click']}
      overlayClassName="ds-notification-dropdown"
      overlayStyle={{ boxShadow: 'var(--shadow-modal)', borderRadius: 'var(--radius-lg)', border: '1px solid var(--alpha-07)' }}
    >
      {bellTrigger}
    </Dropdown>
  );
}

// Context for global notification center
export interface DSNotificationCenterContextValue {
  notifications: DSNotification[];
  unreadCount: number;
  addNotification: (notification: Omit<DSNotification, 'id' | 'timestamp' | 'read'>) => string;
  markRead: (id: string) => void;
  markAllRead: () => void;
  deleteNotification: (id: string) => void;
  clearAll: () => void;
}

const DSNotificationCenterContext = React.createContext<DSNotificationCenterContextValue | null>(null);

export function DSNotificationCenterProvider({
  children,
  initialNotifications = [],
  onAddNotification,
}: {
  children: React.ReactNode;
  initialNotifications?: DSNotification[];
  onAddNotification?: (notification: DSNotification) => void;
}) {
  const [notifications, setNotifications] = React.useState<DSNotification[]>(initialNotifications);

  const addNotification = React.useCallback((notification: Omit<DSNotification, 'id' | 'timestamp' | 'read'>) => {
    const id = `notif-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
    const newNotification: DSNotification = {
      ...notification,
      id,
      timestamp: new Date(),
      read: false,
    };
    setNotifications((prev) => [newNotification, ...prev]);
    onAddNotification?.(newNotification);
    return id;
  }, [onAddNotification]);

  const markRead = React.useCallback((id: string) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
  }, []);

  const markAllRead = React.useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, read: true })));
  }, []);

  const deleteNotification = React.useCallback((id: string) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
  }, []);

  const clearAll = React.useCallback(() => {
    setNotifications([]);
  }, []);

  const unreadCount = notifications.filter((n) => !n.read).length;

  const value: DSNotificationCenterContextValue = {
    notifications,
    unreadCount,
    addNotification,
    markRead,
    markAllRead,
    deleteNotification,
    clearAll,
  };

  return (
    <DSNotificationCenterContext.Provider value={value}>
      {children}
    </DSNotificationCenterContext.Provider>
  );
}

export function useDSNotificationCenter() {
  const context = React.useContext(DSNotificationCenterContext);
  if (!context) {
    throw new Error('useDSNotificationCenter must be used within a DSNotificationCenterProvider');
  }
  return context;
}

export { DSNotificationCenter as default };