/**
 * DSButton Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { DSButton } from './DSButton';
import { DSIcon, Icons } from './DSIcon';

const meta: Meta<typeof DSButton> = {
  title: 'Atoms/DSButton',
  component: DSButton,
  parameters: {
    layout: 'centered',
  },
  tags: ['autodocs'],
  argTypes: {
    variant: {
      control: 'select',
      options: ['primary', 'secondary', 'ghost', 'danger', 'outline'],
      description: 'Button visual style',
    },
    size: {
      control: 'select',
      options: ['small', 'middle', 'large'],
      description: 'Button size',
    },
    loading: {
      control: 'boolean',
      description: 'Show loading spinner',
    },
    disabled: {
      control: 'boolean',
      description: 'Disable button',
    },
    block: {
      control: 'boolean',
      description: 'Full width button',
    },
    icon: {
      control: false,
      description: 'Icon element',
    },
  },
};

export default meta;
type Story = StoryObj<typeof DSButton>;

export const Primary: Story = {
  args: {
    variant: 'primary',
    children: 'Primary Button',
  },
};

export const Secondary: Story = {
  args: {
    variant: 'secondary',
    children: 'Secondary Button',
  },
};

export const Ghost: Story = {
  args: {
    variant: 'ghost',
    children: 'Ghost Button',
  },
};

export const Danger: Story = {
  args: {
    variant: 'danger',
    children: 'Danger Button',
  },
};

export const Outline: Story = {
  args: {
    variant: 'outline',
    children: 'Outline Button',
  },
};

export const Small: Story = {
  args: {
    size: 'small',
    children: 'Small Button',
  },
};

export const Large: Story = {
  args: {
    size: 'large',
    children: 'Large Button',
  },
};

export const Loading: Story = {
  args: {
    loading: true,
    children: 'Loading...',
  },
};

export const Disabled: Story = {
  args: {
    disabled: true,
    children: 'Disabled Button',
  },
};

export const WithIcon: Story = {
  args: {
    children: 'With Icon',
    icon: <DSIcon icon={Icons.Plus} size={16} />,
  },
};

export const IconOnly: Story = {
  args: {
    icon: <DSIcon icon={Icons.Search} size={18} />,
    'aria-label': 'Search',
  },
};

export const AllVariants: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap', alignItems: 'center' }}>
      <DSButton variant="primary">Primary</DSButton>
      <DSButton variant="secondary">Secondary</DSButton>
      <DSButton variant="ghost">Ghost</DSButton>
      <DSButton variant="danger">Danger</DSButton>
      <DSButton variant="outline">Outline</DSButton>
    </div>
  ),
};

export const AllSizes: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap', alignItems: 'center' }}>
      <DSButton size="small">Small</DSButton>
      <DSButton size="middle">Middle</DSButton>
      <DSButton size="large">Large</DSButton>
    </div>
  ),
};

export const ButtonGroup: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
      <DSButton variant="primary" icon={<DSIcon icon={Icons.Plus} size={16} />}>Add</DSButton>
      <DSButton variant="secondary">Cancel</DSButton>
      <DSButton variant="ghost">Skip</DSButton>
    </div>
  ),
};

export const FullWidth: Story = {
  args: {
    block: true,
    children: 'Full Width Button',
  },
  decorators: [
    (Story) => (
      <div style={{ width: '320px' }}>
        <Story />
      </div>
    ),
  ],
};