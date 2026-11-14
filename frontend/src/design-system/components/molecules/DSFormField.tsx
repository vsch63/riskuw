/**
 * Design System — DSFormField Molecule
 * Label + Input + Help + Error in one component.
 */

import { Form, Input, InputNumber, Select, DatePicker, Switch, Checkbox, Radio, Tooltip } from 'antd';
import { cn } from '../../utils/cn';
import { DSInput, DSInputNumber, DSSelect, DSDatePicker, DSTextArea } from '../atoms';

export interface DSFormFieldProps {
  /** Form item name (for Form.Item) */
  name?: string | (string | number)[];
  /** Label text */
  label?: string;
  /** Help text */
  help?: string;
  /** Error message (overrides form validation) */
  error?: string;
  /** Warning message */
  warning?: string;
  /** Required indicator */
  required?: boolean;
  /** Hide required asterisk */
  hideRequiredMark?: boolean;
  /** Label tooltip */
  labelTooltip?: string;
  /** Input component type */
  type?: 'text' | 'number' | 'select' | 'date' | 'textarea' | 'switch' | 'checkbox' | 'radio';
  /** Input props */
  inputProps?: React.ComponentProps<typeof DSInput> | React.ComponentProps<typeof DSInputNumber> | React.ComponentProps<typeof DSSelect> | React.ComponentProps<typeof DSDatePicker> | React.ComponentProps<typeof DSTextArea>;
  /** Select options (for type='select') */
  options?: Array<{ value: string | number; label: React.ReactNode; disabled?: boolean }>;
  /** Radio options (for type='radio') */
  radioOptions?: Array<{ value: string | number; label: string }>;
  /** Radio button group */
  radioButtonGroup?: boolean;
  /** No Form wrapper (for standalone use) */
  standalone?: boolean;
  /** Custom className */
  className?: string;
  /** Custom style */
  style?: React.CSSProperties;
  /** Layout */
  layout?: 'vertical' | 'horizontal';
  /** Label column span (horizontal) */
  labelCol?: number;
  /** Wrapper column span (horizontal) */
  wrapperCol?: number;
  /** Extra content after input */
  extra?: React.ReactNode;
  /** Colon after label */
  colon?: boolean;
  /** Label align */
  labelAlign?: 'left' | 'right';
  /** Wrapper align */
  wrapperAlign?: 'left' | 'right';
  /** No style (raw) */
  noStyle?: boolean;
  /** Validate trigger */
  validateTrigger?: string | string[];
  /** Rules */
  rules?: Form.Rule[];
  /** Initial value */
  initialValue?: any;
  /** Should update */
  shouldUpdate?: boolean;
  /** Dependencies */
  dependencies?: string[];
  /** Get value from event */
  getValueFromEvent?: (...args: any[]) => any;
  /** Value prop name */
  valuePropName?: string;
  /** Normalize */
  normalize?: (value: any, prevValue: any, allValues: any) => any;
}

const { TextArea } = Input;

export function DSFormField({
  name,
  label,
  help,
  error,
  warning,
  required = false,
  hideRequiredMark = false,
  labelTooltip,
  type = 'text',
  inputProps = {},
  options,
  radioOptions,
  radioButtonGroup = false,
  standalone = false,
  className,
  style,
  layout = 'vertical',
  labelCol = 4,
  wrapperCol = 20,
  extra,
  colon = true,
  labelAlign = 'right',
  wrapperAlign = 'left',
  noStyle = false,
  validateTrigger = 'onChange',
  rules,
  initialValue,
  shouldUpdate,
  dependencies,
  getValueFromEvent,
  valuePropName,
  normalize,
  ...restProps
}: DSFormFieldProps) {
  // Build validation rules
  const fieldRules: Form.Rule[] = [];

  if (required) {
    fieldRules.push({
      required: true,
      message: `${label || 'This field'} is required`,
    });
  }

  if (rules) {
    fieldRules.push(...rules);
  }

  // Determine status for input
  const status = error ? 'error' : warning ? 'warning' : undefined;

  // Render label with tooltip
  const renderLabel = () => {
    if (!label && !labelTooltip) return undefined;

    return (
      <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
        {label}
        {labelTooltip && (
          <Tooltip title={labelTooltip} placement="top">
            <span style={{ color: 'var(--slate-500)', cursor: 'help', fontSize: '12px' }}>ⓘ</span>
          </Tooltip>
        )}
      </span>
    );
  };

  // Render input based on type
  const renderInput = () => {
    const baseInputProps = {
      status,
      ...inputProps,
    };

    switch (type) {
      case 'text':
        return <DSInput {...baseInputProps} />;

      case 'number':
        return <DSInputNumber {...baseInputProps} />;

      case 'textarea':
        return <DSTextArea {...baseInputProps} />;

      case 'select':
        return (
          <DSSelect
            {...baseInputProps}
            options={options}
            mode={inputProps?.mode}
            maxTagCount={inputProps?.maxTagCount}
            showSearch={inputProps?.showSearch}
            allowClear={inputProps?.allowClear}
            placeholder={inputProps?.placeholder}
          />
        );

      case 'date':
        return <DSDatePicker {...baseInputProps} picker={inputProps?.picker || 'date'} showTime={inputProps?.showTime} format={inputProps?.format} />;

      case 'switch':
        return <Switch {...baseInputProps} />;

      case 'checkbox':
        return <Checkbox {...baseInputProps} />;

      case 'radio':
        if (radioButtonGroup) {
          return (
            <Radio.Group {...baseInputProps} buttonStyle="solid">
              {radioOptions?.map((opt) => (
                <Radio.Button key={String(opt.value)} value={opt.value}>
                  {opt.label}
                </Radio.Button>
              ))}
            </Radio.Group>
          );
        }
        return (
          <Radio.Group {...baseInputProps}>
            {radioOptions?.map((opt) => (
              <Radio key={String(opt.value)} value={opt.value}>
                {opt.label}
              </Radio>
            ))}
          </Radio.Group>
        );

      default:
        return <DSInput {...baseInputProps} />;
    }
  };

  // Help/error text
  const renderHelp = () => {
    if (error) {
      return (
        <div style={{ color: 'var(--red-400)', fontSize: '11px', marginTop: '4px', display: 'flex', alignItems: 'center', gap: '4px' }}>
          <span>⚠</span>
          {error}
        </div>
      );
    }
    if (warning) {
      return (
        <div style={{ color: 'var(--amber-400)', fontSize: '11px', marginTop: '4px', display: 'flex', alignItems: 'center', gap: '4px' }}>
          <span>⚠</span>
          {warning}
        </div>
      );
    }
    if (help) {
      return (
        <div style={{ color: 'var(--slate-500)', fontSize: '11px', marginTop: '4px' }}>
          {help}
        </div>
      );
    }
    return null;
  };

  const fieldContent = (
    <>
      {renderInput()}
      {renderHelp()}
      {extra && <div style={{ marginTop: '8px' }}>{extra}</div>}
    </>
  );

  if (standalone) {
    return (
      <div className={cn('ds-form-field', className)} style={style}>
        {label && (
          <label
            style={{
              display: 'block',
              fontSize: '12px',
              fontWeight: 500,
              color: 'var(--slate-300)',
              marginBottom: '6px',
              textTransform: 'uppercase',
              letterSpacing: '0.04em',
              fontFamily: 'var(--font-body)',
            }}
          >
            {renderLabel()}
          </label>
        )}
        {fieldContent}
      </div>
    );
  }

  // Wrap in Form.Item
  return (
    <Form.Item
      name={name}
      label={renderLabel()}
      help={null} // We render help ourselves
      extra={null}
      validateTrigger={validateTrigger}
      rules={fieldRules.length > 0 ? fieldRules : undefined}
      initialValue={initialValue}
      shouldUpdate={shouldUpdate}
      dependencies={dependencies}
      getValueFromEvent={getValueFromEvent}
      valuePropName={valuePropName}
      normalize={normalize}
      className={cn('ds-form-field', className)}
      style={style}
      layout={layout}
      labelCol={{ span: labelCol }}
      wrapperCol={{ span: wrapperCol }}
      colon={colon}
      labelAlign={labelAlign}
      wrapperAlign={wrapperAlign}
      noStyle={noStyle}
      {...restProps}
    >
      {fieldContent}
    </Form.Item>
  );
}

// ── DSFormFieldGroup — grouped fields ────────────────────────────────────────
export interface DSFormFieldGroupProps {
  /** Group label */
  label?: string;
  /** Group help */
  help?: string;
  /** Children fields */
  children: React.ReactNode;
  /** ClassName */
  className?: string;
  /** Style */
  style?: React.CSSProperties;
}

export function DSFormFieldGroup({
  label,
  help,
  children,
  className,
  style,
}: DSFormFieldGroupProps) {
  return (
    <div className={cn('ds-form-field-group', className)} style={style}>
      {(label || help) && (
        <div style={{ marginBottom: '12px' }}>
          {label && (
            <div
              style={{
                fontSize: '11px',
                fontWeight: 600,
                color: '#6b7280',
                textTransform: 'uppercase',
                letterSpacing: '0.08em',
                marginBottom: help ? '4px' : 0,
                fontFamily: 'var(--font-body)',
              }}
            >
              {label}
            </div>
          )}
          {help && (
            <div style={{ fontSize: '12px', color: 'var(--slate-400)' }}>{help}</div>
          )}
        </div>
      )}
      <div>{children}</div>
    </div>
  );
}