/**
 * Design System — DSModal Molecule
 * Consistent modal with header/footer, sizes, animations, and accessibility.
 */

import React from 'react';
import { Modal, ModalProps, Button, ButtonProps } from 'antd';
import { cn } from '../../utils/cn';
import { DSButton, DSButtonProps } from '../atoms/DSButton';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { ForwardRefExoticComponent, RefAttributes } from 'react';

export type DSModalSize = 'sm' | 'md' | 'lg' | 'xl' | 'full';

export interface DSModalProps extends Omit<ModalProps, 'footer' | 'width' | 'centered' | 'maskClosable' | 'keyboard' | 'closeIcon' | 'bodyStyle' | 'headerStyle' | 'footerStyle' | 'styles'> {
  /** Modal size */
  size?: DSModalSize;
  /** Custom width (overrides size) */
  width?: number | string;
  /** Show close button in header */
  showClose?: boolean;
  /** Close button aria-label */
  closeIconAriaLabel?: string;
  /** Header content (overrides title) */
  header?: React.ReactNode;
  /** Title (used if header not provided) */
  title?: React.ReactNode;
  /** Subtitle */
  subtitle?: React.ReactNode;
  /** Footer actions */
  actions?: DSModalAction[];
  /** Cancel button props */
  cancelProps?: Partial<DSButtonProps>;
  /** Confirm button props */
  confirmProps?: Partial<DSButtonProps>;
  /** Footer alignment */
  footerAlign?: 'start' | 'center' | 'end';
  /** Custom className */
  className?: string;
  /** Custom style */
  style?: React.CSSProperties;
  /** Body className */
  bodyClassName?: string;
  /** Body style */
  bodyStyle?: React.CSSProperties;
  /** Header className */
  headerClassName?: string;
  /** Header style */
  headerStyle?: React.CSSProperties;
  /** Footer className */
  footerClassName?: string;
  /** Footer style */
  footerStyle?: React.CSSProperties;
  /** Mask closable */
  maskClosable?: boolean;
  /** Keyboard closable */
  keyboard?: boolean;
  /** Centered */
  centered?: boolean;
  /** Destroy on close */
  destroyOnClose?: boolean;
  /** Force render */
  forceRender?: boolean;
  /** Auto focus button */
  autoFocusButton?: 'cancel' | 'confirm' | null;
  /** On close */
  onClose?: () => void;
  /** On cancel */
  onCancel?: () => void | Promise<void>;
  /** On confirm */
  onConfirm?: () => void | Promise<void>;
  /** Confirm loading */
  confirmLoading?: boolean;
  /** After close */
  afterClose?: () => void;
  /** Z-index */
  zIndex?: number;
  /** Modal render target */
  getContainer?: string | HTMLElement | (() => HTMLElement) | false;
  /** Transition name */
  transitionName?: string;
  /** Mask transition name */
  maskTransitionName?: string;
}

export interface DSModalAction {
  /** Action key */
  key: string;
  /** Button label */
  label: React.ReactNode;
  /** Button variant */
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'outline';
  /** Button size */
  size?: 'small' | 'middle' | 'large';
  /** On click handler */
  onClick?: () => void | Promise<void>;
  /** Loading state */
  loading?: boolean;
  /** Disabled state */
  disabled?: boolean;
  /** Button type */
  type?: 'button' | 'submit' | 'reset';
  /** Auto close modal on click */
  autoClose?: boolean;
  /** Icon */
  icon?: React.ReactNode;
  /** ClassName */
  className?: string;
  /** Danger */
  danger?: boolean;
}

const sizeMap: Record<DSModalSize, number | string> = {
  sm: 400,
  md: 560,
  lg: 720,
  xl: 960,
  full: '90vw',
};

const DSModal = ((
  {
    open = false,
    size = 'md',
    width,
    showClose = true,
    closeIconAriaLabel = 'Close',
    header,
    title,
    subtitle,
    actions = [],
    cancelProps = {},
    confirmProps = {},
    footerAlign = 'end',
    className,
    style,
    bodyClassName,
    bodyStyle,
    headerClassName,
    headerStyle,
    footerClassName,
    footerStyle,
    maskClosable = true,
    keyboard = true,
    centered = true,
    destroyOnClose = false,
    forceRender = false,
    autoFocusButton = 'confirm',
    onClose,
    onCancel,
    onConfirm,
    confirmLoading = false,
    afterClose,
    zIndex = 1050,
    getContainer,
    transitionName,
    maskTransitionName,
    children,
    ...restProps
  }: DSModalProps,
  ref: React.Ref<any>,
) => {
  const modalWidth = width ?? sizeMap[size];

  // Default actions if not provided
  const mergedActions = React.useMemo(() => {
    if (actions.length > 0) return actions;

    return [
      {
        key: 'cancel',
        label: 'Cancel',
        variant: 'ghost' as const,
        size: 'middle' as const,
        onClick: onCancel,
        autoClose: true,
        ...cancelProps,
      },
      {
        key: 'confirm',
        label: 'Confirm',
        variant: 'primary' as const,
        size: 'middle' as const,
        onClick: onConfirm,
        loading: confirmLoading,
        autoClose: true,
        ...confirmProps,
      },
    ];
  }, [actions, onCancel, onConfirm, confirmLoading, cancelProps, confirmProps]);

  // Render header
  const renderHeader = () => {
    if (header) return header;

    if (!title && !subtitle && !showClose) return null;

    return (
      <div
        className={cn('ds-modal-header', headerClassName)}
        style={{
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          padding: '0 0 16px',
          marginBottom: '16px',
          borderBottom: '1px solid var(--alpha-07)',
          ...headerStyle,
        }}
      >
        <div style={{ flex: 1, minWidth: 0 }}>
          {title && (
            <div
              style={{
                fontSize: '18px',
                fontWeight: 600,
                color: 'var(--slate-200)',
                fontFamily: 'var(--font-display)',
                letterSpacing: '-0.02em',
                lineHeight: '1.3',
              }}
            >
              {title}
            </div>
          )}
          {subtitle && (
            <div
              style={{
                fontSize: '13px',
                color: 'var(--slate-400)',
                fontFamily: 'var(--font-body)',
                marginTop: '4px',
                lineHeight: '1.5',
              }}
            >
              {subtitle}
            </div>
          )}
        </div>
        {showClose && (
          <Button
            type="text"
            icon={<DSIcon icon={Icons.Close} size={18} />}
            aria-label={closeIconAriaLabel}
            onClick={onClose}
            className="ds-modal-close"
            style={{
              color: 'var(--slate-500)',
              padding: 4,
              margin: -4,
            }}
          />
        )}
      </div>
    );
  };

  // Render footer
  const renderFooter = () => {
    if (mergedActions.length === 0) return null;

    return (
      <div
        className={cn('ds-modal-footer', footerClassName)}
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: footerAlign,
          gap: '12px',
          padding: '16px 0 0',
          marginTop: '16px',
          borderTop: '1px solid var(--alpha-07)',
          ...footerStyle,
        }}
      >
        {mergedActions.map((action, index) => (
          <DSButton
            key={action.key || index}
            variant={action.variant || 'secondary'}
            size={action.size || 'middle'}
            onClick={async () => {
              if (action.onClick) {
                await action.onClick();
              }
              if (action.autoClose !== false && onClose) {
                onClose();
              }
            }}
            loading={action.loading}
            disabled={action.disabled}
            type={action.type}
            danger={action.danger}
            icon={action.icon}
            className={action.className}
          >
            {action.label}
          </DSButton>
        ))}
      </div>
    );
  };

  const handleCancel = () => {
    onCancel?.();
    onClose?.();
  };

  const handleOk = async () => {
    if (onConfirm) {
      await onConfirm();
    }
    onClose?.();
  };

  return (
    <Modal
      ref={ref}
      open={open}
      width={modalWidth}
      centered={centered}
      maskClosable={maskClosable}
      keyboard={keyboard}
      destroyOnClose={destroyOnClose}
      forceRender={forceRender}
      autoFocusButton={autoFocusButton}
      onCancel={handleCancel}
      onOk={handleOk}
      confirmLoading={confirmLoading}
      afterClose={afterClose}
      zIndex={zIndex}
      getContainer={getContainer}
      transitionName={transitionName || 'ds-modal-slide'}
      maskTransitionName={maskTransitionName || 'ds-modal-mask'}
      className={cn('ds-modal', className)}
      style={style}
      bodyStyle={{
        padding: 0,
        ...bodyStyle,
      }}
      headerStyle={{
        padding: 0,
        ...headerStyle,
      }}
      footerStyle={{
        padding: 0,
        ...footerStyle,
      }}
      footer={null}
      {...restProps}
    >
      {renderHeader()}
      <div
        className={cn('ds-modal-body', bodyClassName)}
        style={{
          padding: '0 0 16px',
          ...bodyStyle,
        }}
      >
        {children}
      </div>
      {renderFooter()}
    </Modal>
  );
}) as ForwardRefExoticComponent<DSModalProps & RefAttributes<any>>;

DSModal.displayName = 'DSModal';

// Confirm dialog helper
export interface DSConfirmOptions {
  title?: React.ReactNode;
  content?: React.ReactNode;
  onConfirm?: () => void | Promise<void>;
  onCancel?: () => void;
  confirmText?: string;
  cancelText?: string;
  variant?: 'primary' | 'danger';
  confirmLoading?: boolean;
  centered?: boolean;
  size?: DSModalSize;
  className?: string;
  style?: React.CSSProperties;
}

let confirmModalInstance: { update: (config: Partial<DSConfirmOptions>) => void; destroy: () => void } | null = null;

export function useDSConfirm() {
  const [, forceUpdate] = React.useReducer((x) => x + 1, 0);

  const confirm = React.useCallback((options: DSConfirmOptions) => {
    const { title = 'Confirm', content, onConfirm, onCancel, confirmText = 'Confirm', cancelText = 'Cancel', variant = 'primary', confirmLoading = false, centered = true, size = 'md', className, style } = options;

    // Create a container if needed
    let container = document.getElementById('ds-confirm-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'ds-confirm-container';
      document.body.appendChild(container);
    }

    let destroyed = false;

    const destroy = () => {
      destroyed = true;
      forceUpdate();
    };

    const update = (config: Partial<DSConfirmOptions>) => {
      // Would need to use a stateful approach or portal
      forceUpdate();
    };

    confirmModalInstance = { update, destroy };

    return new Promise<void>((resolve, reject) => {
      React.createElement(DSModal, {
        open: true,
        title,
        size,
        centered,
        className,
        style,
        onClose: () => {
          if (!destroyed) {
            destroyed = true;
            onCancel?.();
            reject(new Error('cancelled'));
            forceUpdate();
          }
        },
        actions: [
          {
            key: 'cancel',
            label: cancelText,
            variant: 'ghost',
            onClick: () => {
              if (!destroyed) {
                destroyed = true;
                onCancel?.();
                reject(new Error('cancelled'));
                forceUpdate();
              }
            },
            autoClose: true,
          },
          {
            key: 'confirm',
            label: confirmText,
            variant,
            onClick: async () => {
              if (!destroyed) {
                try {
                  if (onConfirm) await onConfirm();
                  destroyed = true;
                  resolve();
                  forceUpdate();
                } catch (e) {
                  reject(e);
                }
              }
            },
            loading: confirmLoading,
            autoClose: true,
          },
        ],
      }, content);
    });
  }, []);

  return { confirm };
}

// Export modal API for programmatic use
export const DSModalAPI = {
  confirm: (options: DSConfirmOptions) => {
    // This would need a proper implementation with React portals
    console.warn('DSModalAPI.confirm not fully implemented - use useDSConfirm hook instead');
  },
};

export { DSModal, type DSModalProps, type DSModalAction, type DSConfirmOptions };