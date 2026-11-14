/**
 * DSCard Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { DSCard, DSCardGrid } from './DSCard';
import { DSButton } from '../atoms/DSButton';
import { DSIcon, Icons } from '../atoms/DSIcon';

const meta: Meta<typeof DSCard> = {
  title: 'Molecules/DSCard',
  component: DSCard,
  parameters: {
    layout: 'padded',
  },
  tags: ['autodocs'],
  argTypes: {
    elevation: {
      control: 'select',
      options: ['none', 'sm', 'md', 'lg'],
      description: 'Card shadow elevation',
    },
    padding: {
      control: 'select',
      options: ['none', 'sm', 'md', 'lg'],
      description: 'Card internal padding',
    },
    hoverable: {
      control: 'boolean',
      description: 'Enable hover effect',
    },
    clickable: {
      control: 'boolean',
      description: 'Make card clickable',
    },
    bordered: {
      control: 'boolean',
      description: 'Show border',
    },
    loading: {
      control: 'boolean',
      description: 'Show loading skeleton',
    },
  },
};

export default meta;
type Story = StoryObj<typeof DSCard>;

export const Default: Story = {
  args: {
    title: 'Card Title',
    subtitle: 'Optional subtitle text',
    children: <div style={{ color: 'var(--slate-300)', fontSize: '14px' }}>Card content goes here. This is the main body of the card where you put your primary information.</div>,
  },
};

export const WithActions: Story = {
  args: {
    title: 'Customer Profile',
    subtitle: 'Last updated 2 hours ago',
    actions: <DSButton size="small" variant="ghost">Edit</DSButton>,
    children: <div style={{ color: 'var(--slate-300)', fontSize: '14px' }}>John Doe • john.doe@example.com • Active since 2023</div>,
  },
};

export const WithFooter: Story = {
  args: {
    title: 'Subscription',
    children: <div style={{ color: 'var(--slate-300)', fontSize: '14px' }}>Premium plan with unlimited access</div>,
    footer: (
      <>
        <DSButton size="small" variant="ghost">Cancel</DSButton>
        <DSButton size="small" variant="primary">Upgrade</DSButton>
      </>
    ),
  },
};

export const Elevations: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap' }}>
      <DSCard title="None" elevation="none" style={{ width: 200 }}>
        <div style={{ fontSize: '14px', color: 'var(--slate-400)' }}>elevation="none"</div>
      </DSCard>
      <DSCard title="Small" elevation="sm" style={{ width: 200 }}>
        <div style={{ fontSize: '14px', color: 'var(--slate-400)' }}>elevation="sm"</div>
      </DSCard>
      <DSCard title="Medium" elevation="md" style={{ width: 200 }}>
        <div style={{ fontSize: '14px', color: 'var(--slate-400)' }}>elevation="md"</div>
      </DSCard>
      <DSCard title="Large" elevation="lg" style={{ width: 200 }}>
        <div style={{ fontSize: '14px', color: 'var(--slate-400)' }}>elevation="lg"</div>
      </DSCard>
    </div>
  ),
};

export const Loading: Story = {
  args: {
    title: 'Loading Card',
    loading: true,
  },
};

export const Clickable: Story = {
  render: () => (
    <DSCard
      title="Clickable Card"
      subtitle="Click anywhere on this card"
      clickable
      onClick={() => alert('Card clicked!')}
      style={{ width: 300 }}
    >
      <div style={{ fontSize: '14px', color: 'var(--slate-400)' }}>This card responds to clicks and keyboard.</div>
    </DSCard>
  ),
};

export const CardGrid: Story = {
  render: () => (
    <DSCardGrid
      columns={{ mobile: 1, tablet: 2, desktop: 3 }}
      gap="md"
      items={[
        {
          key: '1',
          title: 'Total Policies',
          children: <div style={{ fontSize: '24px', fontWeight: 700, color: 'var(--slate-100)' }}>1,284</div>,
        },
        {
          key: '2',
          title: 'Active Claims',
          children: <div style={{ fontSize: '24px', fontWeight: 700, color: 'var(--slate-100)' }}>47</div>,
        },
        {
          key: '3',
          title: 'Revenue',
          children: <div style={{ fontSize: '24px', fontWeight: 700, color: 'var(--slate-100)' }}>$2.3M</div>,
        },
        {
          key: '4',
          title: 'Risk Score',
          children: <div style={{ fontSize: '24px', fontWeight: 700, color: 'var(--slate-100)' }}>Low</div>,
        },
        {
          key: '5',
          title: 'Pending Reviews',
          children: <div style={{ fontSize: '24px', fontWeight: 700, color: 'var(--slate-100)' }}>12</div>,
        },
        {
          key: '6',
          title: 'Compliance',
          children: <div style={{ fontSize: '24px', fontWeight: 700, color: 'var(--slate-100)' }}>98%</div>,
        },
      ]}
    />
  ),
};