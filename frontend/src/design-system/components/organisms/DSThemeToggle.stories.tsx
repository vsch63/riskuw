/**
 * DSThemeToggle Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';
import { DSThemeToggle, DSThemeToggleCompact } from './DSThemeToggle';
import { ThemeProvider } from '../../ThemeProvider';
import { DSButton } from '../atoms/DSButton';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { DSCard } from '../molecules/DSCard';

const meta: Meta<typeof DSThemeToggle> = {
  title: 'Organisms/DSThemeToggle',
  component: DSThemeToggle,
  parameters: {
    layout: 'padded',
  },
  tags: ['autodocs'],
  decorators: [
    (Story) => (
      <ThemeProvider>
        <Story />
      </ThemeProvider>
    ),
  ],
  argTypes: {
    variant: {
      control: 'select',
      options: ['ghost', 'outline', 'filled'],
      description: 'Button variant',
    },
    size: {
      control: 'select',
      options: ['small', 'middle', 'large'],
      description: 'Button size',
    },
    showLabels: {
      control: 'boolean',
      description: 'Show text labels',
    },
    showTooltip: {
      control: 'boolean',
      description: 'Show tooltip on hover',
    },
  },
};

export default meta;
type Story = StoryObj<typeof DSThemeToggle>;

export const Default: Story = {
  args: {
    showLabels: true,
    variant: 'ghost',
    size: 'middle',
  },
};

export const Compact: Story = {
  args: {
    showLabels: false,
    variant: 'ghost',
    size: 'middle',
  },
};

export const Outline: Story = {
  args: {
    variant: 'outline',
    showLabels: true,
    size: 'middle',
  },
};

export const Filled: Story = {
  args: {
    variant: 'filled',
    showLabels: true,
    size: 'middle',
  },
};

export const SmallSize: Story = {
  args: {
    size: 'small',
    variant: 'ghost',
    showLabels: true,
  },
};

export const LargeSize: Story = {
  args: {
    size: 'large',
    variant: 'ghost',
    showLabels: true,
  },
};

export const AllVariants: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', alignItems: 'center', flexWrap: 'wrap' }}>
      <DSThemeToggle variant="ghost" showLabels={true} size="middle" />
      <DSThemeToggle variant="outline" showLabels={true} size="middle" />
      <DSThemeToggle variant="filled" showLabels={true} size="middle" />
    </div>
  ),
};

export const AllSizes: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', alignItems: 'center', flexWrap: 'wrap' }}>
      <DSThemeToggle size="small" variant="ghost" showLabels={true} />
      <DSThemeToggle size="middle" variant="ghost" showLabels={true} />
      <DSThemeToggle size="large" variant="ghost" showLabels={true} />
    </div>
  ),
};

export const ControlledMode: Story = {
  render: () => {
    const [mode, setMode] = useState<'light' | 'dark' | 'system'>('system');

    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '16px', maxWidth: '400px' }}>
        <DSThemeToggle mode={mode} onChange={setMode} variant="ghost" showLabels={true} />
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <DSButton size="small" variant={mode === 'light' ? 'primary' : 'ghost'} onClick={() => setMode('light')}>
            Light
          </DSButton>
          <DSButton size="small" variant={mode === 'dark' ? 'primary' : 'ghost'} onClick={() => setMode('dark')}>
            Dark
          </DSButton>
          <DSButton size="small" variant={mode === 'system' ? 'primary' : 'ghost'} onClick={() => setMode('system')}>
            System
          </DSButton>
        </div>
        <p style={{ fontSize: '12px', color: 'var(--slate-500)' }}>Current mode: <strong>{mode}</strong></p>
      </div>
    );
  },
};

export const CompactVersion: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '12px', alignItems: 'center', flexWrap: 'wrap' }}>
      <DSThemeToggleCompact />
      <DSThemeToggleCompact />
    </div>
  ),
};

export const InCard: Story = {
  render: () => (
    <DSCard title="Settings" subtitle="Appearance preferences" style={{ width: '320px' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '12px 0' }}>
        <div>
          <div style={{ fontSize: '14px', fontWeight: 500, color: 'var(--slate-200)' }}>Theme</div>
          <div style={{ fontSize: '12px', color: 'var(--slate-400)', marginTop: '2px' }}>Choose your preferred color scheme</div>
        </div>
        <DSThemeToggle variant="outline" showLabels={true} />
      </div>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '12px 0', borderTop: '1px solid var(--alpha-07)' }}>
        <div>
          <div style={{ fontSize: '14px', fontWeight: 500, color: 'var(--slate-200)' }}>Compact Mode</div>
          <div style={{ fontSize: '12px', color: 'var(--slate-400)', marginTop: '2px' }}>Use smaller spacing</div>
        </div>
        <DSButton size="small" variant="ghost">Off</DSButton>
      </div>
    </DSCard>
  ),
};

export const WithTooltip: Story = {
  args: {
    showTooltip: true,
    tooltipPlacement: 'bottom',
    variant: 'ghost',
    showLabels: true,
  },
};

export const InHeader: Story = {
  render: () => (
    <div style={{ background: 'var(--alpha-02)', border: '1px solid var(--alpha-07)', borderRadius: 'var(--radius-md)', padding: '16px 24px' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
          <div style={{ width: '32px', height: '32px', borderRadius: 'var(--radius-md)', background: 'rgba(0,212,170,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <DSIcon icon={Icons.Shield} size={18} style={{ color: 'var(--teal-500)' }} />
          </div>
          <div>
            <div style={{ fontSize: '16px', fontWeight: 600, color: 'var(--slate-200)' }}>RiskUW</div>
            <div style={{ fontSize: '12px', color: 'var(--slate-400)' }}>Underwriting Platform</div>
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
          <DSButton size="small" variant="ghost" icon={<DSIcon icon={Icons.Bell} size={18} />}>Notifications</DSButton>
          <DSThemeToggle variant="ghost" showLabels={true} />
          <div style={{ width: '1px', height: '24px', background: 'var(--alpha-07)' }} />
          <DSButton size="small" variant="ghost">
            <DSIcon icon={Icons.User} size={16} />
            <span style={{ marginLeft: '6px' }}>Profile</span>
          </DSButton>
        </div>
      </div>
    </div>
  ),
};