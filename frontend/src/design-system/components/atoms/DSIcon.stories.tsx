/**
 * DSIcon Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { DSIcon, Icons } from './DSIcon';
import {
  HomeOutlined,
  SaveOutlined,
  FileOutlined,
  FolderOutlined,
  BarChartOutlined,
  CalendarOutlined,
  ClockCircleOutlined,
  LoadingOutlined,
  UserAddOutlined,
  QuestionCircleOutlined,
  PlusOutlined,
  CloudUploadOutlined,
} from '@ant-design/icons';

const meta: Meta<typeof DSIcon> = {
  title: 'Atoms/DSIcon',
  component: DSIcon,
  parameters: {
    layout: 'centered',
  },
  tags: ['autodocs'],
  argTypes: {
    size: {
      control: { type: 'number', min: 8, max: 48, step: 2 },
      description: 'Icon size in pixels',
    },
    spin: {
      control: 'boolean',
      description: 'Spin animation',
    },
    color: {
      control: 'color',
      description: 'Icon color',
    },
  },
};

export default meta;
type Story = StoryObj<typeof DSIcon>;

export const Default: Story = {
  args: {
    icon: Icons.Dashboard,
  },
};

export const Spin: Story = {
  args: {
    icon: LoadingOutlined,
    spin: true,
  },
};

export const CustomColor: Story = {
  args: {
    icon: Icons.Star,
    color: '#00d4aa',
  },
};

export const Sizes: Story = {
  render: () => (
    <div style={{ display: 'flex', alignItems: 'center', gap: '16px', flexWrap: 'wrap' }}>
      <DSIcon icon={Icons.Dashboard} size={12} />
      <DSIcon icon={Icons.Dashboard} size={16} />
      <DSIcon icon={Icons.Dashboard} size={20} />
      <DSIcon icon={Icons.Dashboard} size={24} />
      <DSIcon icon={Icons.Dashboard} size={32} />
      <DSIcon icon={Icons.Dashboard} size={48} />
    </div>
  ),
};

export const NavigationIcons: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap' }}>
      <DSIcon icon={HomeOutlined} />
      <DSIcon icon={Icons.Menu} />
      <DSIcon icon={Icons.MenuUnfold} />
      <DSIcon icon={Icons.MenuFold} />
      <DSIcon icon={Icons.ArrowLeft} />
      <DSIcon icon={Icons.ArrowRight} />
      <DSIcon icon={Icons.ChevronLeft} />
      <DSIcon icon={Icons.ChevronRight} />
      <DSIcon icon={Icons.ChevronUp} />
      <DSIcon icon={Icons.ChevronDown} />
    </div>
  ),
};

export const ActionIcons: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap' }}>
      <DSIcon icon={Icons.Plus} />
      <DSIcon icon={Icons.Minus} />
      <DSIcon icon={Icons.Edit} />
      <DSIcon icon={Icons.Delete} />
      <DSIcon icon={SaveOutlined} />
      <DSIcon icon={Icons.Search} />
      <DSIcon icon={Icons.Filter} />
      <DSIcon icon={Icons.Setting} />
      <DSIcon icon={CloudUploadOutlined} />
      <DSIcon icon={Icons.Upload} />
    </div>
  ),
};

export const StatusIcons: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap' }}>
      <DSIcon icon={Icons.CheckCircle} color="var(--green-500)" />
      <DSIcon icon={Icons.CloseCircle} color="var(--red-500)" />
      <DSIcon icon={Icons.Warning} color="var(--amber-500)" />
      <DSIcon icon={Icons.InfoCircle} color="var(--blue-500)" />
      <DSIcon icon={QuestionCircleOutlined} color="var(--slate-400)" />
    </div>
  ),
};

export const UserIcons: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap' }}>
      <DSIcon icon={Icons.User} />
      <DSIcon icon={UserAddOutlined} />
      <DSIcon icon={Icons.Team} />
      <DSIcon icon={Icons.Lock} />
      <DSIcon icon={Icons.Unlock} />
      <DSIcon icon={Icons.Logout} />
    </div>
  ),
};

export const DataIcons: Story = {
  render: () => (
    <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap' }}>
      <DSIcon icon={Icons.Table} />
      <DSIcon icon={FileOutlined} />
      <DSIcon icon={FolderOutlined} />
      <DSIcon icon={BarChartOutlined} />
      <DSIcon icon={CalendarOutlined} />
      <DSIcon icon={ClockCircleOutlined} />
    </div>
  ),
};

export const AllIcons: Story = {
  render: () => {
    const iconEntries = Object.entries(Icons).filter(([_, v]) => typeof v === 'function');
    return (
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(80px, 1fr))', gap: '12px', maxWidth: '600px' }}>
        {iconEntries.map(([name, IconComponent]) => (
          <div key={name} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '4px', padding: '8px', background: 'var(--alpha-03)', borderRadius: 'var(--radius-sm)' }}>
            <DSIcon icon={IconComponent} size={24} />
            <span style={{ fontSize: '10px', color: 'var(--slate-500)', textAlign: 'center' }}>{name}</span>
          </div>
        ))}
      </div>
    );
  },
};