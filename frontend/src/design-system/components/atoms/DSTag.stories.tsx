/**
 * DSTag & DSBadge Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { DSTag, DSBadge } from './DSTag';

const meta: Meta<typeof DSTag> = {
  title: 'Atoms/DSTag',
  component: DSTag,
  parameters: {
    layout: 'centered',
  },
  tags: ['autodocs'],
  argTypes: {
    color: {
      control: 'select',
      options: ['default', 'primary', 'success', 'warning', 'error', 'info'],
      description: 'Tag color',
    },
    variant: {
      control: 'select',
      options: ['solid', 'outline', 'soft'],
      description: 'Tag visual style',
    },
    icon: {
      control: false,
      description: 'Icon element',
    },
    closable: {
      control: 'boolean',
      description: 'Show close button',
    },
  },
};

export default meta;
type Story = StoryObj<typeof DSTag>;

export const Default: Story = {
  args: {
    children: 'Tag',
  },
};

export const Primary: Story = {
  args: {
    color: 'primary',
    children: 'Primary',
  },
};

export const Success: Story = {
  args: {
    color: 'success',
    children: 'Success',
  },
};

export const Warning: Story = {
  args: {
    color: 'warning',
    children: 'Warning',
  },
};

export const Error: Story = {
  args: {
    color: 'error',
    children: 'Error',
  },
};

export const Info: Story = {
  args: {
    color: 'info',
    children: 'Info',
  },
};

export const Outline: Story = {
  args: {
    variant: 'outline',
    color: 'primary',
    children: 'Outline',
  },
};

export const Soft: Story = {
  args: {
    variant: 'soft',
    color: 'success',
    children: 'Soft',
  },
};

export const WithIcon: Story = {
  args: {
    color: 'success',
    icon: '✓',
    children: 'Completed',
  },
};

export const Closable: Story = {
  args: {
    closable: true,
    children: 'Closable',
  },
};

export const AllColors: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', maxWidth: '400px' }}>
      <DSTag color="default">Default</DSTag>
      <DSTag color="primary">Primary</DSTag>
      <DSTag color="success">Success</DSTag>
      <DSTag color="warning">Warning</DSTag>
      <DSTag color="error">Error</DSTag>
      <DSTag color="info">Info</DSTag>
    </div>
  ),
};

export const AllVariants: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <div style={{ display: 'flex', gap: '8px' }}>
        <DSTag color="primary" variant="solid">Solid</DSTag>
        <DSTag color="primary" variant="outline">Outline</DSTag>
        <DSTag color="primary" variant="soft">Soft</DSTag>
      </div>
      <div style={{ display: 'flex', gap: '8px' }}>
        <DSTag color="success" variant="solid">Solid</DSTag>
        <DSTag color="success" variant="outline">Outline</DSTag>
        <DSTag color="success" variant="soft">Soft</DSTag>
      </div>
    </div>
  ),
};

// DSBadge Stories
export const BadgeDefault: Story = {
  render: () => (
    <DSBadge count={5}>
      <div style={{ width: '40px', height: '40px', background: 'var(--alpha-05)', borderRadius: '8px' }} />
    </DSBadge>
  ),
};

export const BadgeDot: Story = {
  render: () => (
    <DSBadge dot status="success">
      <div style={{ width: '40px', height: '40px', background: 'var(--alpha-05)', borderRadius: '8px' }} />
    </DSBadge>
  ),
};

export const BadgeColor: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px' }}>
      <DSBadge count={9} color="var(--teal-500)">
        <div style={{ width: '40px', height: '40px', background: 'var(--alpha-05)', borderRadius: '8px' }} />
      </DSBadge>
      <DSBadge count={99} color="var(--amber-500)">
        <div style={{ width: '40px', height: '40px', background: 'var(--alpha-05)', borderRadius: '8px' }} />
      </DSBadge>
      <DSBadge count={999} color="var(--red-500)">
        <div style={{ width: '40px', height: '40px', background: 'var(--alpha-05)', borderRadius: '8px' }} />
      </DSBadge>
    </div>
  ),
};

export const BadgeStatus: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
      <DSBadge dot status="success" text="Online" />
      <DSBadge dot status="warning" text="Away" />
      <DSBadge dot status="error" text="Offline" />
      <DSBadge dot status="default" text="Unknown" />
    </div>
  ),
};