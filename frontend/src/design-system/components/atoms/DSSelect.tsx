/**
 * Design System — DSSelect Atom
 * Styled wrapper around AntD Select using design tokens.
 */

import { Select, SelectProps } from 'antd';
import { cn } from '../../utils/cn';
import { ForwardRefExoticComponent, RefAttributes } from 'react';

export interface DSSelectProps extends Omit<SelectProps, 'size' | 'bordered' | 'status' | 'mode'> {
  /** Select size */
  size?: 'small' | 'middle' | 'large';
  /** Show error state */
  error?: boolean;
  /** Show warning state */
  warning?: boolean;
  /** Show success state */
  success?: boolean;
  /** Label text */
  label?: string;
  /** Help text */
  help?: string;
  /** Placeholder */
  placeholder?: string;
  /** Options */
  options?: Array<{ value: string | number; label: React.ReactNode; disabled?: boolean }>;
  /** Allow clear */
  allowClear?: boolean;
  /** Show search */
  showSearch?: boolean;
  /** Mode (multiple, tags) */
  mode?: 'multiple' | 'tags';
  /** Max tag count for multiple */
  maxTagCount?: number;
}

const { Option } = Select;

const DSSelect = ((
  {
    size = 'middle',
    error = false,
    warning = false,
    success = false,
    label,
    help,
    placeholder,
    options,
    allowClear = false,
    showSearch = false,
    mode,
    maxTagCount,
    className,
    style,
    disabled,
    status: statusProp,
    children,
    ...props
  }: DSSelectProps,
  ref: React.Ref<any>,
) => {
  const status = error ? 'error' : warning ? 'warning' : success ? 'success' : statusProp;

  const selectStyle: React.CSSProperties = {
    fontFamily: 'var(--font-body)',
    width: '100%',
    ...style,
  };

  // Override AntD Select styles via className
  const selectorClassName = cn(className);

  const renderOptions = options?.map((opt) => (
    <Option key={String(opt.value)} value={opt.value} disabled={opt.disabled}>
      {opt.label}
    </Option>
  ));

  return (
    <Select
      ref={ref}
      size={size}
      status={status}
      disabled={disabled}
      allowClear={allowClear}
      showSearch={showSearch}
      mode={mode}
      maxTagCount={maxTagCount}
      placeholder={placeholder}
      className={selectorClassName}
      style={selectStyle}
      dropdownMatchSelectWidth={false}
      dropdownStyle={{
        background: 'var(--navy-800)',
        border: '1px solid var(--alpha-12)',
        borderRadius: 'var(--radius-md)',
        boxShadow: 'var(--shadow-dropdown)',
      }}
      {...props}
    >
      {children}
      {renderOptions}
    </Select>
  );
}) as ForwardRefExoticComponent<DSSelectProps & RefAttributes<any>>;

DSSelect.displayName = 'DSSelect';

export { DSSelect, Option };