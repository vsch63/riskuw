/**
 * DSAvatar Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { DSAvatar } from './DSAvatar';

const meta: Meta<typeof DSAvatar> = {
  title: 'Atoms/DSAvatar',
  component: DSAvatar,
  parameters: {
    layout: 'centered',
  },
  tags: ['autodocs'],
  argTypes: {
    size: {
      control: 'select',
      options: ['xs', 'sm', 'md', 'lg', 'xl', 24, 32, 40, 48, 56, 64],
      description: 'Avatar size',
    },
    shape: {
      control: 'select',
      options: ['circle', 'square'],
      description: 'Avatar shape',
    },
    status: {
      control: 'select',
      options: [undefined, 'online', 'offline', 'busy', 'away'],
      description: 'Presence status indicator',
    },
    src: {
      control: 'text',
      description: 'Image source URL',
    },
  },
};

export default meta;
type Story = StoryObj<typeof DSAvatar>;

export const Default: Story = {
  args: {
    children: 'JD',
  },
};

export const WithInitials: Story = {
  args: {
    children: 'John Doe',
  },
};

export const WithImage: Story = {
  args: {
    src: 'https://api.dicebear.com/7.x/avataaars/svg?seed=John',
    alt: 'John Doe',
  },
};

export const WithStatus: Story = {
  args: {
    children: 'JD',
    status: 'online',
  },
};

export const Sizes: Story = {
  render: () => (
    <div style={{ display: 'flex', alignItems: 'center', gap: '16px', flexWrap: 'wrap' }}>
      <DSAvatar size="xs" children="XS" />
      <DSAvatar size="sm" children="SM" />
      <DSAvatar size="md" children="MD" />
      <DSAvatar size="lg" children="LG" />
      <DSAvatar size="xl" children="XL" />
    </div>
  ),
};

export const AllStatuses: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap' }}>
      <DSAvatar size="md" children="ON" status="online" />
      <DSAvatar size="md" children="OF" status="offline" />
      <DSAvatar size="md" children="BU" status="busy" />
      <DSAvatar size="md" children="AW" status="away" />
    </div>
  ),
};

export const SquareShape: Story = {
  args: {
    shape: 'square',
    children: 'SQ',
  },
};

export const Group: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '-8px' }}>
      <DSAvatar size="md" children="A" />
      <DSAvatar size="md" children="B" />
      <DSAvatar size="md" children="C" />
      <DSAvatar size="md" children="D" />
      <DSAvatar size="md" children="+5" style={{ background: 'var(--alpha-05)', color: 'var(--slate-400)' }} />
    </div>
  ),
};

export const WithImageFallback: Story = {
  render: () => (
    <DSAvatar
      src="https://invalid-url-that-will-fail.com/image.jpg"
      alt="Fallback"
      children="FB"
    />
  ),
};

export const LargeSizes: Story = {
  render: () => (
    <div style={{ display: 'flex', alignItems: 'center', gap: '16px', flexWrap: 'wrap' }}>
      <DSAvatar size={32} children="32" />
      <DSAvatar size={40} children="40" />
      <DSAvatar size={48} children="48" />
      <DSAvatar size={56} children="56" />
      <DSAvatar size={64} children="64" />
    </div>
  ),
};