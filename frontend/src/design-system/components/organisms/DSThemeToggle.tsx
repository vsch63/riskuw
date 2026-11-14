/**
 * Design System — DSThemeToggle Organism
 * Theme switcher with light/dark/system options, persists to localStorage.
 */

import React from 'react';
import { Tooltip, Dropdown, Menu } from 'antd';
import { SunOutlined, MoonOutlined, LaptopOutlined } from '@ant-design/icons';
import { cn } from '../../utils/cn';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { useTheme } from '../../hooks/useTheme';

export type DSThemeMode = 'light' | 'dark' | 'system';

export interface DSThemeToggleProps {
  /** Current mode (controlled) */
  mode?: DSThemeMode;
  /** Default mode (uncontrolled) */
  defaultMode?: DSThemeMode;
  /** On change callback */
  onChange?: (mode: DSThemeMode) => void;
  /** Show tooltip */
  showTooltip?: boolean;
  /** Tooltip placement */
  tooltipPlacement?: 'top' | 'bottom' | 'left' | 'right';
  /** Size */
  size?: 'small' | 'middle' | 'large';
  /** Show labels in dropdown */
  showLabels?: boolean;
  /** Custom className */
  className?: string;
  /** Custom style */
  style?: React.CSSProperties;
  /** Button variant */
  variant?: 'ghost' | 'outline' | 'filled';
  /** Dropdown width */
  dropdownWidth?: number;
}

const themeOptions: Array<{ value: DSThemeMode; label: string; icon: React.ReactNode; description: string }> = [
  { value: 'light', label: 'Light', icon: <SunOutlined />, description: 'Always use light mode' },
  { value: 'dark', label: 'Dark', icon: <MoonOutlined />, description: 'Always use dark mode' },
  { value: 'system', label: 'System', icon: <LaptopOutlined />, description: 'Match system preference' },
];

export function DSThemeToggle({
  mode: controlledMode,
  defaultMode = 'system',
  onChange,
  showTooltip = true,
  tooltipPlacement = 'bottom',
  size = 'middle',
  showLabels = true,
  className,
  style,
  variant = 'ghost',
  dropdownWidth = 180,
}: DSThemeToggleProps) {
  const { theme: contextTheme, setTheme, resolvedTheme } = useTheme();
  const isControlled = controlledMode !== undefined;

  const currentMode = isControlled ? controlledMode : contextTheme;
  const currentResolvedTheme = isControlled ? (controlledMode === 'system' ? resolvedTheme : controlledMode) : resolvedTheme;

  const handleModeChange = (newMode: DSThemeMode) => {
    if (isControlled) {
      onChange?.(newMode);
    } else {
      setTheme(newMode);
    }
  };

  const getCurrentOption = () => themeOptions.find((o) => o.value === currentMode) || themeOptions[2];

  const currentOption = getCurrentOption();

  const renderButton = () => {
    const buttonStyle: React.CSSProperties = {
      padding: size === 'small' ? '4px 8px' : size === 'large' ? '8px 16px' : '6px 12px',
      borderRadius: 'var(--radius-md)',
      display: 'flex',
      alignItems: 'center',
      gap: '6px',
      minWidth: showLabels ? undefined : '40px',
      ...style,
    };

    const iconColor = currentResolvedTheme === 'dark' ? 'var(--amber-400)' : 'var(--teal-500)';

    switch (variant) {
      case 'filled':
        return (
          <button
            className={cn('ds-theme-toggle-button', className)}
            style={{
              ...buttonStyle,
              background: currentResolvedTheme === 'dark' ? 'var(--slate-800)' : 'var(--slate-100)',
              border: '1px solid var(--alpha-07)',
              color: 'var(--slate-200)',
            }}
            onClick={() => handleModeChange(currentMode === 'dark' ? 'light' : 'dark')}
            aria-label={`Switch to ${currentResolvedTheme === 'dark' ? 'light' : 'dark'} mode`}
            aria-pressed={currentResolvedTheme === 'dark'}
          >
            <DSIcon icon={currentResolvedTheme === 'dark' ? Icons.Moon : Icons.Sun} size={size === 'small' ? 14 : size === 'large' ? 20 : 16} style={{ color: iconColor }} />
            {showLabels && <span style={{ fontSize: size === 'small' ? 12 : size === 'large' ? 16 : 14, fontWeight: 500 }}>{currentResolvedTheme === 'dark' ? 'Dark' : 'Light'}</span>}
          </button>
        );

      case 'outline':
        return (
          <button
            className={cn('ds-theme-toggle-button', className)}
            style={{
              ...buttonStyle,
              background: 'transparent',
              border: '1px solid var(--alpha-07)',
              color: 'var(--slate-300)',
            }}
            onClick={() => handleModeChange(currentMode === 'dark' ? 'light' : 'dark')}
            aria-label={`Switch to ${currentResolvedTheme === 'dark' ? 'light' : 'dark'} mode`}
            aria-pressed={currentResolvedTheme === 'dark'}
          >
            <DSIcon icon={currentResolvedTheme === 'dark' ? Icons.Moon : Icons.Sun} size={size === 'small' ? 14 : size === 'large' ? 20 : 16} style={{ color: iconColor }} />
            {showLabels && <span style={{ fontSize: size === 'small' ? 12 : size === 'large' ? 16 : 14, fontWeight: 500 }}>{currentResolvedTheme === 'dark' ? 'Dark' : 'Light'}</span>}
          </button>
        );

      case 'ghost':
      default:
        return (
          <Dropdown
            menu={{
              items: themeOptions.map((opt) => ({
                key: opt.value,
                label: (
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '4px 0', width: '100%' }}>
                    <div
                      style={{
                        width: '28px',
                        height: '28px',
                        borderRadius: 'var(--radius-md)',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        background: currentResolvedTheme === 'dark' && opt.value === 'dark' ? 'rgba(0,212,170,0.15)' : opt.value === 'light' ? 'rgba(255,255,255,0.08)' : 'transparent',
                        color: opt.value === 'dark' ? 'var(--amber-400)' : opt.value === 'light' ? 'var(--amber-400)' : 'var(--teal-500)',
                      }}
                    >
                      {opt.icon}
                    </div>
                    <div style={{ flex: 1, textAlign: 'left' }}>
                      <div style={{ fontSize: '13px', fontWeight: 500, color: 'var(--slate-200)' }}>{opt.label}</div>
                      <div style={{ fontSize: '11px', color: 'var(--slate-500)' }}>{opt.description}</div>
                    </div>
                    {currentMode === opt.value && <DSIcon icon={Icons.Check} size={14} style={{ color: 'var(--teal-500)' }} />}
                  </div>
                ),
                onClick: () => handleModeChange(opt.value),
              })),
            }}
            placement="bottomRight"
            trigger={['click']}
            overlayClassName="ds-theme-dropdown"
            overlayStyle={{ width: dropdownWidth, boxShadow: 'var(--shadow-modal)', borderRadius: 'var(--radius-lg)', border: '1px solid var(--alpha-07)' }}
          >
            <button
              className={cn('ds-theme-toggle-button', className)}
              style={{
                ...buttonStyle,
                background: 'transparent',
                border: '1px solid var(--alpha-07)',
                color: 'var(--slate-300)',
              }}
              aria-label="Theme options"
              aria-haspopup="menu"
              aria-expanded={false}
            >
              <DSIcon icon={currentResolvedTheme === 'dark' ? Icons.Moon : Icons.Sun} size={size === 'small' ? 14 : size === 'large' ? 20 : 16} style={{ color: iconColor }} />
              {showLabels && (
                <span style={{ fontSize: size === 'small' ? 12 : size === 'large' ? 16 : 14, fontWeight: 500 }}>
                  {currentOption.label}
                </span>
              )}
              {showLabels && <DSIcon icon={Icons.ChevronDown} size={size === 'small' ? 12 : size === 'large' ? 16 : 14} style={{ color: 'var(--slate-500)', marginLeft: '2px' }} />}
            </button>
          </Dropdown>
        );
    }
  };

  const button = renderButton();

  if (showTooltip) {
    return (
      <Tooltip title={`Current: ${currentOption.label} (${currentResolvedTheme})`} placement={tooltipPlacement}>
        {button}
      </Tooltip>
    );
  }

  return button;
}

// Compact version for tight spaces
export function DSThemeToggleCompact({
  mode,
  onChange,
  className,
  style,
}: Pick<DSThemeToggleProps, 'mode' | 'onChange' | 'className' | 'style'>) {
  const { theme: contextTheme, setTheme, resolvedTheme } = useTheme();
  const isControlled = mode !== undefined;
  const currentMode = isControlled ? mode : contextTheme;
  const currentResolvedTheme = isControlled ? (mode === 'system' ? resolvedTheme : mode) : resolvedTheme;

  const handleToggle = () => {
    const newMode = currentResolvedTheme === 'dark' ? 'light' : 'dark';
    if (isControlled) {
      onChange?.(newMode);
    } else {
      setTheme(newMode);
    }
  };

  return (
    <button
      className={cn('ds-theme-toggle-compact', className)}
      style={{
        width: '36px',
        height: '36px',
        borderRadius: 'var(--radius-md)',
        background: 'transparent',
        border: '1px solid var(--alpha-07)',
        color: 'var(--slate-400)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        cursor: 'pointer',
        transition: 'var(--transition)',
        ...style,
      }}
      onClick={handleToggle}
      aria-label={`Switch to ${currentResolvedTheme === 'dark' ? 'light' : 'dark'} mode`}
      onMouseEnter={(e) => {
        e.currentTarget.style.background = 'var(--alpha-05)';
        e.currentTarget.style.borderColor = 'var(--alpha-09)';
        e.currentTarget.style.color = 'var(--slate-200)';
      }}
      onMouseLeave={(e) => {
        e.currentTarget.style.background = 'transparent';
        e.currentTarget.style.borderColor = 'var(--alpha-07)';
        e.currentTarget.style.color = 'var(--slate-400)';
      }}
    >
      <DSIcon icon={currentResolvedTheme === 'dark' ? Icons.Moon : Icons.Sun} size={18} />
    </button>
  );
}

export { DSThemeToggle as default };