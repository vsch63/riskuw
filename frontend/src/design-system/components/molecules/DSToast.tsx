/**
 * Design System — DSToast / DSNotification Molecule
 * Positioned, animated, actionable toast notifications with portal rendering.
 */

import React from 'react';
import { message, notification, NotificationPlacement, NotificationInstance, MessageInstance } from 'antd';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { cn } from '../../utils/cn';
import { useAnimation } from '../../hooks/useAnimation';

export type DSToastType = 'success' | 'error' | 'warning' | 'info' | 'loading';
export type DSToastPlacement = 'topLeft' | 'topRight' | 'bottomLeft' | 'bottomRight' | 'top' | 'bottom';

export interface DSToastOptions {
  /** Toast content */
  content: React.ReactNode;
  /** Toast type */
  type?: DSToastType;
  /** Title */
  title?: React.ReactNode;
  /** Duration in ms (0 = persistent) */
  duration?: number;
  /** Show close button */
  closable?: boolean;
  /** On close callback */
  onClose?: () => void;
  /** On click callback */
  onClick?: () => void;
  /** Custom className */
  className?: string;
  /** Custom style */
  style?: React.CSSProperties;
  /** Icon */
  icon?: React.ReactNode;
  /** Key (for updates) */
  key?: string | number;
  /** Action button */
  action?: {
    label: React.ReactNode;
    onClick: () => void;
    variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'outline';
  };
  /** Placement */
  placement?: DSToastPlacement;
  /** Show progress bar */
  showProgress?: boolean;
  /** Pause on hover */
  pauseOnHover?: boolean;
  /** Max count */
  maxCount?: number;
  /** RTL */
  rtl?: boolean;
}

export interface DSNotificationOptions extends DSToastOptions {
  /** Notification description (for notification API) */
  description?: React.ReactNode;
  /** Bottom spacing */
  bottom?: number;
  /** Top spacing */
  top?: number;
}

const typeIcons: Record<DSToastType, React.ReactNode> = {
  success: <DSIcon icon={Icons.CheckCircle} size={20} className="ds-toast-icon-success" />,
  error: <DSIcon icon={Icons.CloseCircle} size={20} className="ds-toast-icon-error" />,
  warning: <DSIcon icon={Icons.ExclamationCircle} size={20} className="ds-toast-icon-warning" />,
  info: <DSIcon icon={Icons.InfoCircle} size={20} className="ds-toast-icon-info" />,
  loading: <DSIcon icon={Icons.Loading} size={20} spin className="ds-toast-icon-loading" />,
};

const typeStyles: Record<DSToastType, React.CSSProperties> = {
  success: { borderLeft: '4px solid var(--green-500)' },
  error: { borderLeft: '4px solid var(--red-500)' },
  warning: { borderLeft: '4px solid var(--amber-500)' },
  info: { borderLeft: '4px solid var(--blue-500)' },
  loading: { borderLeft: '4px solid var(--teal-500)' },
};

// Portal-based Toast Component
interface DSToastComponentProps extends DSToastOptions {
  /** Unique ID */
  id: string;
  /** On close */
  onClose: (id: string) => void;
  /** Enter animation done */
  onEnter?: () => void;
  /** Leave animation done */
  onLeave?: () => void;
}

const DSToastComponent: React.FC<DSToastComponentProps> = ({
  id,
  content,
  type = 'info',
  title,
  duration = 4500,
  closable = true,
  onClose,
  onClick,
  className,
  style,
  icon,
  action,
  showProgress = true,
  pauseOnHover = true,
  onEnter,
  onLeave,
  ...props
}) => {
  const { fadeIn, slideInRight, slideOutRight } = useAnimation();
  const [visible, setVisible] = React.useState(true);
  const [progress, setProgress] = React.useState(100);
  const progressRef = React.useRef<ReturnType<typeof setInterval>>();

  // Progress bar animation
  React.useEffect(() => {
    if (!showProgress || duration <= 0) return;

    const startTime = Date.now();
    progressRef.current = setInterval(() => {
      const elapsed = Date.now() - startTime;
      const pct = Math.max(0, 100 - (elapsed / duration) * 100);
      setProgress(pct);
      if (pct <= 0) {
        clearInterval(progressRef.current!);
      }
    }, 50);

    return () => {
      if (progressRef.current) clearInterval(progressRef.current);
    };
  }, [duration, showProgress]);

  // Auto close
  React.useEffect(() => {
    if (duration <= 0) return;

    const timer = setTimeout(() => {
      close();
    }, duration);

    return () => clearTimeout(timer);
  }, [duration]);

  // Animations
  React.useEffect(() => {
    const timer = setTimeout(() => onEnter?.(), 0);
    return () => clearTimeout(timer);
  }, [onEnter]);

  const close = () => {
    if (!visible) return;
    setVisible(false);
    const timer = setTimeout(() => {
      onClose(id);
      onLeave?.();
    }, 200);
    return () => clearTimeout(timer);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape' || e.key === 'Enter') {
      close();
    }
  };

  if (!visible) return null;

  const Icon = icon ?? typeIcons[type];

  return (
    <div
      {...props}
      id={id}
      className={cn('ds-toast', `ds-toast-${type}`, className)}
      style={{
        ...style,
        background: 'var(--alpha-02)',
        border: '1px solid var(--alpha-07)',
        borderRadius: 'var(--radius-md)',
        boxShadow: 'var(--shadow-card-elevated)',
        padding: '12px 16px',
        display: 'flex',
        gap: '12px',
        minWidth: '300px',
        maxWidth: '480px',
        animation: 'ds-toast-enter 0.2s ease-out',
        ...typeStyles[type],
        opacity: visible ? 1 : 0,
        transform: visible ? 'translateX(0)' : 'translateX(100%)',
        transition: 'opacity 0.2s ease-out, transform 0.2s ease-out',
      }}
      role="alert"
      aria-live="polite"
      onClick={onClick}
      onMouseEnter={() => {
        if (progressRef.current) clearInterval(progressRef.current);
      }}
      onMouseLeave={() => {
        // Could restart progress if needed
      }}
      onKeyDown={handleKeyDown}
      tabIndex={0}
    >
      <div style={{ flexShrink: 0, marginTop: '2px' }}>{Icon}</div>

      <div style={{ flex: 1, minWidth: 0 }}>
        {title && (
          <div
            style={{
              fontSize: '14px',
              fontWeight: 600,
              color: 'var(--slate-200)',
              fontFamily: 'var(--font-display)',
              marginBottom: '2px',
              lineHeight: '1.4',
            }}
          >
            {title}
          </div>
        )}
        <div
          style={{
            fontSize: '13px',
            color: 'var(--slate-300)',
            fontFamily: 'var(--font-body)',
            lineHeight: '1.5',
            wordBreak: 'break-word',
          }}
        >
          {content}
        </div>
        {action && (
          <div style={{ marginTop: '8px' }}>
            <button
              onClick={(e) => {
                e.stopPropagation();
                action.onClick();
                if (action.onClick) close();
              }}
              style={{
                background: 'transparent',
                border: '1px solid var(--alpha-07)',
                borderRadius: 'var(--radius-sm)',
                padding: '4px 12px',
                fontSize: '12px',
                fontWeight: 500,
                color: 'var(--teal-500)',
                cursor: 'pointer',
                fontFamily: 'var(--font-body)',
                transition: 'var(--transition)',
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.background = 'rgba(0,212,170,0.1)';
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = 'transparent';
              }}
            >
              {action.label}
            </button>
          </div>
        )}
      </div>

      {closable && (
        <button
          onClick={(e) => {
            e.stopPropagation();
            close();
          }}
          style={{
            flexShrink: 0,
            background: 'transparent',
            border: 'none',
            padding: '4px',
            margin: '-4px -8px -4px 0',
            color: 'var(--slate-500)',
            cursor: 'pointer',
            borderRadius: 'var(--radius-sm)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            transition: 'var(--transition)',
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.color = 'var(--slate-300)';
            e.currentTarget.style.background = 'var(--alpha-05)';
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.color = 'var(--slate-500)';
            e.currentTarget.style.background = 'transparent';
          }}
          aria-label="Close notification"
        >
          <DSIcon icon={Icons.Close} size={16} />
        </button>
      )}

      {showProgress && duration > 0 && (
        <div
          style={{
            position: 'absolute',
            bottom: 0,
            left: 0,
            height: '3px',
            background: 'currentColor',
            borderRadius: '0 0 var(--radius-md) var(--radius-md)',
            transformOrigin: 'left center',
            transform: `scaleX(${progress / 100})`,
            transition: 'transform 0.05s linear',
            opacity: 0.6,
          }}
          aria-hidden="true"
        />
      )}
    </div>
  );
};

// Toast Container / Manager
interface DSToastContainerProps {
  /** Placement */
  placement?: DSToastPlacement;
  /** Max toasts */
  maxCount?: number;
  /** Gap */
  gap?: number;
  /** ClassName */
  className?: string;
  /** Style */
  style?: React.CSSProperties;
  /** RTL */
  rtl?: boolean;
}

const placementStyles: Record<DSToastPlacement, React.CSSProperties> = {
  topLeft: { top: '24px', left: '24px', right: 'auto', bottom: 'auto' },
  topRight: { top: '24px', right: '24px', left: 'auto', bottom: 'auto' },
  bottomLeft: { bottom: '24px', left: '24px', right: 'auto', top: 'auto' },
  bottomRight: { bottom: '24px', right: '24px', left: 'auto', top: 'auto' },
  top: { top: '24px', left: '50%', transform: 'translateX(-50%)', right: 'auto', bottom: 'auto' },
  bottom: { bottom: '24px', left: '50%', transform: 'translateX(-50%)', right: 'auto', top: 'auto' },
};

export const DSToastContainer: React.FC<DSToastContainerProps> = ({
  placement = 'topRight',
  maxCount = 5,
  gap = 8,
  className,
  style,
  rtl = false,
}) => {
  const [toasts, setToasts] = React.useState<Array<DSToastOptions & { id: string }>>([]);

  const addToast = React.useCallback((options: DSToastOptions) => {
    const id = options.key?.toString() || `toast-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;

    setToasts((prev) => {
      const next = [...prev, { ...options, id }];
      if (next.length > maxCount) {
        return next.slice(-maxCount);
      }
      return next;
    });

    return id;
  }, [maxCount]);

  const removeToast = React.useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const updateToast = React.useCallback((id: string, options: Partial<DSToastOptions>) => {
    setToasts((prev) =>
      prev.map((t) => (t.id === id ? { ...t, ...options } : t))
    );
  }, []);

  const clearAll = React.useCallback(() => {
    setToasts([]);
  }, []);

  // Expose API via context or global
  React.useEffect(() => {
    // @ts-ignore
    window.__DS_TOAST_API__ = { addToast, removeToast, updateToast, clearAll };
    return () => {
      // @ts-ignore
      delete window.__DS_TOAST_API__;
    };
  }, [addToast, removeToast, updateToast, clearAll]);

  const containerStyle: React.CSSProperties = {
    position: 'fixed',
    zIndex: 9999,
    pointerEvents: 'none',
    display: 'flex',
    flexDirection: 'column',
    gap: `${gap}px`,
    maxHeight: 'calc(100vh - 48px)',
    overflow: 'hidden',
    ...placementStyles[placement],
    ...style,
  };

  if (rtl) {
    containerStyle.direction = 'rtl';
  }

  return (
    <div className={cn('ds-toast-container', className)} style={containerStyle} aria-live="polite" aria-atomic="true">
      {toasts.map((toast) => (
        <div key={toast.id} style={{ pointerEvents: 'auto' }}>
          <DSToastComponent
            id={toast.id}
            {...toast}
            onClose={removeToast}
          />
        </div>
      ))}
    </div>
  );
};

// Hook for using toasts
export function useDSToast() {
  const addToast = React.useCallback((options: DSToastOptions) => {
    // @ts-ignore
    return window.__DS_TOAST_API__?.addToast?.(options);
  }, []);

  const removeToast = React.useCallback((id: string) => {
    // @ts-ignore
    window.__DS_TOAST_API__?.removeToast?.(id);
  }, []);

  const updateToast = React.useCallback((id: string, options: Partial<DSToastOptions>) => {
    // @ts-ignore
    window.__DS_TOAST_API__?.updateToast?.(id, options);
  }, []);

  const clearAll = React.useCallback(() => {
    // @ts-ignore
    window.__DS_TOAST_API__?.clearAll?.();
  }, []);

  // Convenience methods
  const success = React.useCallback((content: React.ReactNode, options?: Omit<DSToastOptions, 'content' | 'type'>) => {
    return addToast({ ...options, content, type: 'success' });
  }, [addToast]);

  const error = React.useCallback((content: React.ReactNode, options?: Omit<DSToastOptions, 'content' | 'type'>) => {
    return addToast({ ...options, content, type: 'error', duration: 0 }); // persistent by default
  }, [addToast]);

  const warning = React.useCallback((content: React.ReactNode, options?: Omit<DSToastOptions, 'content' | 'type'>) => {
    return addToast({ ...options, content, type: 'warning' });
  }, [addToast]);

  const info = React.useCallback((content: React.ReactNode, options?: Omit<DSToastOptions, 'content' | 'type'>) => {
    return addToast({ ...options, content, type: 'info' });
  }, [addToast]);

  const loading = React.useCallback((content: React.ReactNode, options?: Omit<DSToastOptions, 'content' | 'type'>) => {
    return addToast({ ...options, content, type: 'loading', duration: 0, closable: false });
  }, [addToast]);

  return { addToast, removeToast, updateToast, clearAll, success, error, warning, info, loading };
}

// AntD message/notification integration
let messageApi: MessageInstance | null = null;
let notificationApi: NotificationInstance | null = null;

export function useDSMessage() {
  const [api, contextHolder] = message.useMessage();
  messageApi = api;

  return {
    message: api,
    contextHolder,
    success: (content: React.ReactNode, duration?: number) => api.success(content, duration),
    error: (content: React.ReactNode, duration?: number) => api.error(content, duration),
    warning: (content: React.ReactNode, duration?: number) => api.warning(content, duration),
    info: (content: React.ReactNode, duration?: number) => api.info(content, duration),
    loading: (content: React.ReactNode, duration?: number) => api.loading(content, duration),
    destroy: () => api.destroy(),
  };
}

export function useDSNotification() {
  const [api, contextHolder] = notification.useNotification();
  notificationApi = api;

  const open = React.useCallback((options: DSNotificationOptions) => {
    const { type = 'info', title, description = options.content, placement = 'topRight', ...rest } = options;

    return api.open({
      type,
      message: title,
      description,
      placement,
      duration: options.duration ?? 4500,
      closable: options.closable ?? true,
      onClose: options.onClose,
      onClick: options.onClick,
      className: cn('ds-notification', options.className),
      style: options.style,
      icon: typeIcons[type],
      ...rest,
    });
  }, [api]);

  return {
    notification: api,
    contextHolder,
    open,
    success: (options: Omit<DSNotificationOptions, 'type'>) => open({ ...options, type: 'success' }),
    error: (options: Omit<DSNotificationOptions, 'type'>) => open({ ...options, type: 'error' }),
    warning: (options: Omit<DSNotificationOptions, 'type'>) => open({ ...options, type: 'warning' }),
    info: (options: Omit<DSNotificationOptions, 'type'>) => open({ ...options, type: 'info' }),
    destroy: (key: string) => api.close(key),
    destroyAll: () => api.destroy(),
  };
}

// Global API (for non-React contexts)
export const DSToast = {
  success: (content: React.ReactNode, options?: Omit<DSToastOptions, 'content' | 'type'>) => {
    // @ts-ignore
    return window.__DS_TOAST_API__?.addToast?.({ ...options, content, type: 'success' });
  },
  error: (content: React.ReactNode, options?: Omit<DSToastOptions, 'content' | 'type'>) => {
    // @ts-ignore
    return window.__DS_TOAST_API__?.addToast?.({ ...options, content, type: 'error', duration: 0 });
  },
  warning: (content: React.ReactNode, options?: Omit<DSToastOptions, 'content' | 'type'>) => {
    // @ts-ignore
    return window.__DS_TOAST_API__?.addToast?.({ ...options, content, type: 'warning' });
  },
  info: (content: React.ReactNode, options?: Omit<DSToastOptions, 'content' | 'type'>) => {
    // @ts-ignore
    return window.__DS_TOAST_API__?.addToast?.({ ...options, content, type: 'info' });
  },
  loading: (content: React.ReactNode, options?: Omit<DSToastOptions, 'content' | 'type'>) => {
    // @ts-ignore
    return window.__DS_TOAST_API__?.addToast?.({ ...options, content, type: 'loading', duration: 0, closable: false });
  },
  close: (id: string) => {
    // @ts-ignore
    window.__DS_TOAST_API__?.removeToast?.(id);
  },
  closeAll: () => {
    // @ts-ignore
    window.__DS_TOAST_API__?.clearAll?.();
  },
};

export type { DSToastComponentProps, DSToastContainerProps };
export { DSToastComponent, DSToastContainer };