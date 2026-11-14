/**
 * Design System — DSDatePicker Atom
 * Styled wrapper around AntD DatePicker using design tokens.
 */

import { DatePicker, DatePickerProps } from 'antd';
import { cn } from '../../utils/cn';
import { ForwardRefExoticComponent, RefAttributes } from 'react';

export interface DSDatePickerProps extends Omit<DatePickerProps, 'size' | 'bordered' | 'status'> {
  /** Picker size */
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
  /** Format */
  format?: string;
  /** Allow clear */
  allowClear?: boolean;
  /** Picker type */
  picker?: 'date' | 'week' | 'month' | 'quarter' | 'year';
  /** Show time picker */
  showTime?: boolean | object;
}

const DSDatePicker = ((
  {
    size = 'middle',
    error = false,
    warning = false,
    success = false,
    label,
    help,
    placeholder,
    format = 'YYYY-MM-DD',
    allowClear = true,
    picker = 'date',
    showTime = false,
    className,
    style,
    disabled,
    status: statusProp,
    ...props
  }: DSDatePickerProps,
  ref: React.Ref<any>,
) => {
  const status = error ? 'error' : warning ? 'warning' : success ? 'success' : statusProp;

  const pickerStyle: React.CSSProperties = {
    fontFamily: 'var(--font-body)',
    width: '100%',
    ...style,
  };

  return (
    <DatePicker
      ref={ref}
      size={size}
      status={status}
      disabled={disabled}
      allowClear={allowClear}
      format={format}
      picker={picker}
      showTime={showTime}
      placeholder={placeholder}
      className={cn(className)}
      style={pickerStyle}
      dropdownClassName="ds-date-picker-dropdown"
      {...props}
    />
  );
}) as ForwardRefExoticComponent<DSDatePickerProps & RefAttributes<any>>;

DSDatePicker.displayName = 'DSDatePicker';

// RangePicker variant
import { DatePicker as AntDatePicker } from 'antd';
const { RangePicker } = AntDatePicker;

export interface DSRangePickerProps extends Omit<DatePickerProps, 'size' | 'bordered' | 'status'> {
  size?: 'small' | 'middle' | 'large';
  error?: boolean;
  warning?: boolean;
  success?: boolean;
  label?: string;
  help?: string;
  placeholder?: [string, string];
  format?: string;
  allowClear?: boolean;
  showTime?: boolean | object;
}

const DSRangePicker = ((
  {
    size = 'middle',
    error = false,
    warning = false,
    success = false,
    label,
    help,
    placeholder = ['Start date', 'End date'],
    format = 'YYYY-MM-DD',
    allowClear = true,
    showTime = false,
    className,
    style,
    disabled,
    status: statusProp,
    ...props
  }: DSRangePickerProps,
  ref: React.Ref<any>,
) => {
  const status = error ? 'error' : warning ? 'warning' : success ? 'success' : statusProp;

  const pickerStyle: React.CSSProperties = {
    fontFamily: 'var(--font-body)',
    width: '100%',
    ...style,
  };

  return (
    <RangePicker
      ref={ref}
      size={size}
      status={status}
      disabled={disabled}
      allowClear={allowClear}
      format={format}
      showTime={showTime}
      placeholder={placeholder}
      className={cn(className)}
      style={pickerStyle}
      dropdownClassName="ds-date-picker-dropdown"
      {...props}
    />
  );
}) as ForwardRefExoticComponent<DSRangePickerProps & RefAttributes<any>>;

DSRangePicker.displayName = 'DSRangePicker';

export { DSDatePicker, DSRangePicker };