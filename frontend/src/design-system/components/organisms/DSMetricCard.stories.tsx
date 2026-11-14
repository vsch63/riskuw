/**
 * DSMetricCard Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { DSMetricCard, DSMetricCardGrid } from './DSMetricCard';
import { DSIcon, Icons } from '../atoms/DSIcon';

const meta: Meta<typeof DSMetricCard> = {
  title: 'Organisms/DSMetricCard',
  component: DSMetricCard,
  parameters: {
    layout: 'padded',
  },
  tags: ['autodocs'],
  argTypes: {
    format: {
      control: 'select',
      options: ['number', 'currency', 'percent', 'compact', 'raw'],
      description: 'Value format',
    },
    trendGoodWhenUp: {
      control: 'boolean',
      description: 'Trend is positive when value goes up',
    },
    clickable: {
      control: 'boolean',
      description: 'Make card clickable',
    },
    loading: {
      control: 'boolean',
      description: 'Show loading state',
    },
  },
};

export default meta;
type Story = StoryObj<typeof DSMetricCard>;

export const Default: Story = {
  args: {
    title: 'Total Policies',
    value: 1284,
    previousValue: 1156,
    icon: <DSIcon icon={Icons.FileText} size={24} />,
    iconColor: 'var(--teal-500)',
    iconBg: 'rgba(0,212,170,0.12)',
  },
};

export const WithTrendUp: Story = {
  args: {
    title: 'Revenue',
    value: 2345678,
    previousValue: 1987654,
    format: 'currency',
    currency: 'USD',
    icon: <DSIcon icon={Icons.DollarCircle} size={24} />,
    iconColor: 'var(--green-500)',
    iconBg: 'rgba(24,201,106,0.12)',
  },
};

export const WithTrendDown: Story = {
  args: {
    title: 'Active Claims',
    value: 47,
    previousValue: 52,
    trendGoodWhenUp: false,
    icon: <DSIcon icon={Icons.ExclamationCircle} size={24} />,
    iconColor: 'var(--red-500)',
    iconBg: 'rgba(255,71,87,0.12)',
  },
};

export const Percentage: Story = {
  args: {
    title: 'Approval Rate',
    value: 0.947,
    previousValue: 0.923,
    format: 'percent',
    decimals: 1,
    icon: <DSIcon icon={Icons.Percent} size={24} />,
    iconColor: 'var(--blue-500)',
    iconBg: 'rgba(0,122,255,0.12)',
  },
};

export const CompactFormat: Story = {
  args: {
    title: 'Total Users',
    value: 1234567,
    previousValue: 987654,
    format: 'compact',
    icon: <DSIcon icon={Icons.Team} size={24} />,
    iconColor: 'var(--purple-500)',
    iconBg: 'rgba(175,82,222,0.12)',
  },
};

export const WithSubtitle: Story = {
  args: {
    title: 'Risk Score',
    value: 23,
    previousValue: 28,
    subtitle: 'Lower is better',
    trendGoodWhenUp: false,
    format: 'number',
    icon: <DSIcon icon={Icons.Safety} size={24} />,
    iconColor: 'var(--amber-500)',
    iconBg: 'rgba(255,159,10,0.12)',
  },
};

export const Loading: Story = {
  args: {
    title: 'Loading Metric',
    value: 0,
    loading: true,
  },
};

export const Clickable: Story = {
  render: () => (
    <DSMetricCard
      title={'Clickable Card'}
      value={1234}
      previousValue={1100}
      clickable
      onClick={() => alert('Metric card clicked!')}
      subtitle={'Click to view details'}
    />
  ),
};

export const NoPreviousValue: Story = {
  args: {
    title: 'New Metric',
    value: 42,
    subtitle: 'No comparison data available',
    icon: <DSIcon icon={Icons.Star} size={24} />,
    iconColor: 'var(--teal-500)',
    iconBg: 'rgba(0,212,170,0.12)',
  },
};

export const WithFooter: Story = {
  args: {
    title: 'Portfolio Value',
    value: 12500000,
    previousValue: 11800000,
    format: 'currency',
    footer: (
      <div style={{ display: 'flex', gap: '8px', justifyContent: 'flex-end' }}>
        <span style={{ fontSize: '12px', color: 'var(--slate-400)' }}>Updated 2 min ago</span>
      </div>
    ),
  },
};

export const MetricCardGrid: Story = {
  render: () => (
    <DSMetricCardGrid
      columns={{ mobile: 1, tablet: 2, desktop: 4 }}
      gap="md"
      items={[
        {
          key: '1',
          title: 'Total Policies',
          value: 1284,
          previousValue: 1156,
          icon: <DSIcon icon={Icons.FileText} size={24} />,
          iconColor: 'var(--teal-500)',
          iconBg: 'rgba(0,212,170,0.12)',
        },
        {
          key: '2',
          title: 'Revenue',
          value: 2345678,
          previousValue: 1987654,
          format: 'currency',
          icon: <DSIcon icon={Icons.DollarCircle} size={24} />,
          iconColor: 'var(--green-500)',
          iconBg: 'rgba(24,201,106,0.12)',
        },
        {
          key: '3',
          title: 'Active Claims',
          value: 47,
          previousValue: 52,
          trendGoodWhenUp: false,
          icon: <DSIcon icon={Icons.ExclamationCircle} size={24} />,
          iconColor: 'var(--red-500)',
          iconBg: 'rgba(255,71,87,0.12)',
        },
        {
          key: '4',
          title: 'Approval Rate',
          value: 0.947,
          previousValue: 0.923,
          format: 'percent',
          decimals: 1,
          icon: <DSIcon icon={Icons.Percent} size={24} />,
          iconColor: 'var(--blue-500)',
          iconBg: 'rgba(0,122,255,0.12)',
        },
        {
          key: '5',
          title: 'Pending Reviews',
          value: 12,
          previousValue: 8,
          trendGoodWhenUp: false,
          icon: <DSIcon icon={Icons.ClockCircle} size={24} />,
          iconColor: 'var(--amber-500)',
          iconBg: 'rgba(255,159,10,0.12)',
        },
        {
          key: '6',
          title: 'Avg Processing Time',
          value: 3.2,
          previousValue: 3.8,
          trendGoodWhenUp: false,
          suffix: ' days',
          decimals: 1,
          icon: <DSIcon icon={Icons.Stopwatch} size={24} />,
          iconColor: 'var(--purple-500)',
          iconBg: 'rgba(175,82,222,0.12)',
        },
        {
          key: '7',
          title: 'Customer Satisfaction',
          value: 4.8,
          previousValue: 4.6,
          suffix: ' / 5',
          decimals: 1,
          icon: <DSIcon icon={Icons.Smile} size={24} />,
          iconColor: 'var(--pink-500)',
          iconBg: 'rgba(236,72,153,0.12)',
        },
        {
          key: '8',
          title: 'Compliance Score',
          value: 98,
          previousValue: 96,
          suffix: '%',
          icon: <DSIcon icon={Icons.CheckCircle} size={24} />,
          iconColor: 'var(--green-500)',
          iconBg: 'rgba(24,201,106,0.12)',
        },
      ]}
    />
  ),
};

export const DashboardLayout: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
      <div>
        <h3 style={{ color: 'var(--slate-200)', marginBottom: '16px', fontSize: '18px' }}>Executive Dashboard</h3>
        <DSMetricCardGrid
          columns={{ mobile: 1, tablet: 2, desktop: 4 }}
          gap="md"
          items={[
            {
              key: 'policies',
              title: 'Total Policies',
              value: 1284,
              previousValue: 1156,
              icon: <DSIcon icon={Icons.FileText} size={24} />,
              iconColor: 'var(--teal-500)',
              iconBg: 'rgba(0,212,170,0.12)',
            },
            {
              key: 'revenue',
              title: 'Revenue (YTD)',
              value: 2345678,
              previousValue: 1987654,
              format: 'currency',
              icon: <DSIcon icon={Icons.DollarCircle} size={24} />,
              iconColor: 'var(--green-500)',
              iconBg: 'rgba(24,201,106,0.12)',
            },
            {
              key: 'claims',
              title: 'Active Claims',
              value: 47,
              previousValue: 52,
              trendGoodWhenUp: false,
              icon: <DSIcon icon={Icons.ExclamationCircle} size={24} />,
              iconColor: 'var(--red-500)',
              iconBg: 'rgba(255,71,87,0.12)',
            },
            {
              key: 'approval',
              title: 'Approval Rate',
              value: 0.947,
              previousValue: 0.923,
              format: 'percent',
              decimals: 1,
              icon: <DSIcon icon={Icons.Percent} size={24} />,
              iconColor: 'var(--blue-500)',
              iconBg: 'rgba(0,122,255,0.12)',
            },
          ]}
        />
      </div>
      <div>
        <h3 style={{ color: 'var(--slate-200)', marginBottom: '16px', fontSize: '18px' }}>Operational Metrics</h3>
        <DSMetricCardGrid
          columns={{ mobile: 1, tablet: 2, desktop: 4 }}
          gap="md"
          items={[
            {
              key: 'pending',
              title: 'Pending Reviews',
              value: 12,
              previousValue: 8,
              trendGoodWhenUp: false,
              icon: <DSIcon icon={Icons.ClockCircle} size={24} />,
              iconColor: 'var(--amber-500)',
              iconBg: 'rgba(255,159,10,0.12)',
            },
            {
              key: 'processing',
              title: 'Avg Processing Time',
              value: 3.2,
              previousValue: 3.8,
              trendGoodWhenUp: false,
              suffix: ' days',
              decimals: 1,
              icon: <DSIcon icon={Icons.Stopwatch} size={24} />,
              iconColor: 'var(--purple-500)',
              iconBg: 'rgba(175,82,222,0.12)',
            },
            {
              key: 'satisfaction',
              title: 'Customer Satisfaction',
              value: 4.8,
              previousValue: 4.6,
              suffix: ' / 5',
              decimals: 1,
              icon: <DSIcon icon={Icons.Smile} size={24} />,
              iconColor: 'var(--pink-500)',
              iconBg: 'rgba(236,72,153,0.12)',
            },
            {
              key: 'compliance',
              title: 'Compliance Score',
              value: 98,
              previousValue: 96,
              suffix: '%',
              icon: <DSIcon icon={Icons.CheckCircle} size={24} />,
              iconColor: 'var(--green-500)',
              iconBg: 'rgba(24,201,106,0.12)',
            },
          ]}
        />
      </div>
    </div>
  ),
};