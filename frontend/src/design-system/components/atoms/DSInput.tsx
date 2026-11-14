/**
 * Design System — DSInput Atom
 * Styled wrapper around AntD Input using design tokens.
 */

import { Input, InputProps, InputNumber, InputNumberProps } from 'antd';
import { cn } from '../../utils/cn';
import { ForwardRefExoticComponent, RefAttributes } from 'react';

export interface DSInputProps extends Omit<InputProps, 'size' | 'bordered' | 'status'> {
  /** Input size */
  size?: 'small' | 'middle' | 'large';
  /** Show error state */
  error?: boolean;
  /** Show warning state */
  warning?: boolean;
  /** Show success state */
  success?: boolean;
  /** Label text (renders as Form.Item label if used in form) */
  label?: string;
  /** Help text */
  help?: string;
  /** Prefix icon/node */
  prefix?: React.ReactNode;
  /** Suffix icon/node */
  suffix?: React.ReactNode;
}

const DSInput = ((
  {
    size = 'middle',
    error = false,
    warning = false,
    success = false,
    label,
    help,
    prefix,
    suffix,
    className,
    style,
    disabled,
    readOnly,
    status: statusProp,
    ...props
  }: DSInputProps,
  ref: React.Ref<HTMLInputElement>,
) => {
  const status = error ? 'error' : warning ? 'warning' : success ? 'success' : statusProp;

  const inputStyle: React.CSSProperties = {
    fontFamily: 'var(--font-body)',
    background: 'var(--alpha-05)',
    borderColor: error
      ? 'var(--red-500)'
      : warning
      ? 'var(--amber-500)'
      : success
      ? 'var(--green-500)'
      : 'var(--alpha-12)',
    color: 'var(--white)',
    borderRadius: 'var(--radius-sm)',
    transition: 'var(--transition)',
    ...style,
  };

  // Input sizes map to padding
  const sizeStyles: Record<string, React.CSSProperties> = {
    small: { padding: '6px 12px', fontSize: '12px', height: '32px' },
    middle: { padding: '8px 12px', fontSize: '14px', height: '40px' },
    large: { padding: '10px 16px', fontSize: '16px', height: '48px' },
  };

  return (
    <Input
      ref={ref}
      size={size}
      status={status}
      disabled={disabled}
      readOnly={readOnly}
      prefix={prefix}
      suffix={suffix}
      className={cn(className)}
      style={{
        ...sizeStyles[size],
        ...inputStyle,
      }}
      {...props}
    />
  );
}) as ForwardRefExoticComponent<DSInputProps & RefAttributes<HTMLInputElement>>;

DSInput.displayName = 'DSInput';

// ── TextArea variant ─────────────────────────────────────────────────────────
import { TextArea, TextAreaProps } from 'antd';

export interface DSTextAreaProps extends Omit<TextAreaProps, 'size' | 'bordered' | 'status'> {
  size?: 'small' | 'middle' | 'large';
  error?: boolean;
  warning?: boolean;
  success?: boolean;
  label?: string;
  help?: string;
}

const DSTextArea = ((
  {
    size = 'middle',
    error = false,
    warning = false,
    success = false,
    label,
    help,
    className,
    style,
    disabled,
    readOnly,
    status: statusProp,
    ...props
  }: DSTextAreaProps,
  ref: React.Ref<HTMLTextAreaElement>,
) => {
  const status = error ? 'error' : warning ? 'warning' : success ? 'success' : statusProp;

  const textareaStyle: React.CSSProperties = {
    fontFamily: 'var(--font-body)',
    background: 'var(--alpha-05)',
    borderColor: error
      ? 'var(--red-500)'
      : warning
      ? 'var(--amber-500)'
      : success
      ? 'var(--green-500)'
      : 'var(--alpha-12)',
    color: 'var(--white)',
    borderRadius: 'var(--radius-sm)',
    transition: 'var(--transition)',
    resize: 'vertical',
    minHeight: '80px',
    ...style,
  };

  return (
    <TextArea
      ref={ref}
      size={size}
      status={status}
      disabled={disabled}
      readOnly={readOnly}
      className={cn(className)}
      style={textareaStyle}
      {...props}
    />
  );
}) as ForwardRefExoticComponent<DSTextAreaProps & RefAttributes<HTMLTextAreaElement>>;

DSTextArea.displayName = 'DSTextArea';

// ── InputNumber variant ──────────────────────────────────────────────────────
export interface DSInputNumberProps extends Omit<InputNumberProps, 'size' | 'bordered' | 'status'> {
  size?: 'small' | 'middle' | 'large';
  error?: boolean;
  warning?: boolean;
  success?: boolean;
  label?: string;
  help?: string;
}

const DSInputNumber = ((
  {
    size = 'middle',
    error = false,
    warning = false,
    success = false,
    label,
    help,
    className,
    style,
    disabled,
    readOnly,
    status: statusProp,
    ...props
  }: DSInputNumberProps,
  ref: React.Ref<HTMLInputElement>,
) => {
  const status = error ? 'error' : warning ? 'warning' : success ? 'success' : statusProp;

  const inputNumberStyle: React.CSSProperties = {
    fontFamily: 'var(--font-body)',
    background: 'var(--alpha-05)',
    borderColor: error
      ? 'var(--red-500)'
      : warning
      ? 'var(--amber-500)'
      : success
      ? 'var(--green-500)'
      : 'var(--alpha-12)',
    color: 'var(--white)',
    borderRadius: 'var(--radius-sm)',
    transition: 'var(--transition)',
    ...style,
  };

  // Hide default handlers, we'll use custom ones if needed
  const handlerStyle: React.CSSProperties = {
    background: 'transparent',
    borderColor: 'var(--alpha-1)',
  };

  return (
    <InputNumber
      ref={ref}
      size={size}
      status={status}
      disabled={disabled}
      readOnly={readOnly}
      className={cn(className)}
      style={inputNumberStyle}
      upHandlerStyle={handlerStyle}
      downHandlerStyle={handlerStyle}
      {...props}
    />
  );
}) as ForwardRefExoticComponent<DSInputNumberProps & RefAttributes<HTMLInputElement>>;

DSInputNumber.displayName = 'DSInputNumber';

export { DSInput, DSTextArea, DSInputNumber };