/**
 * DSNotificationCenter Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';
import { DSNotificationCenter, DSNotificationCenterProvider, useDSNotificationCenter, DSNotification } from './DSNotificationCenter';
import { DSButton } from '../atoms/DSButton';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { DSTag } from '../atoms/DSTag';

const meta: Meta<typeof DSNotificationCenter> = {
  title: 'Organisms/DSNotificationCenter',
  component: DSNotificationCenter,
  parameters: {
    layout: 'padded',
  },
  tags: ['autodocs'],
  argTypes: {
    showAvatar: { control: 'boolean' },
    groupByDate: { control: 'boolean' },
    placement: { control: 'select', options: ['bottomLeft', 'bottomRight', 'topLeft', 'topRight'] },
  },
};

export default meta;
type Story = StoryObj<typeof DSNotificationCenter>;

const mockNotifications: DSNotification[] = [
  {
    id: '1',
    type: 'info',
    title: 'New policy assigned',
    message: 'Policy POL-2024-001234 has been assigned to you for review.',
    timestamp: new Date(Date.now() - 1000 * 60 * 5),
    read: false,
    category: 'Assignment',
    action: { label: 'Review Now', onClick: () => alert('Review clicked'), variant: 'primary' },
  },
  {
    id: '2',
    type: 'success',
    title: 'Report generated',
    message: 'Your monthly underwriting report is ready for download.',
    timestamp: new Date(Date.now() - 1000 * 60 * 30),
    read: false,
    category: 'Report',
    action: { label: 'Download', onClick: () => alert('Download clicked'), variant: 'secondary' },
  },
  {
    id: '3',
    type: 'warning',
    title: 'Deadline approaching',
    message: 'Policy POL-2024-001100 review deadline is in 2 hours.',
    timestamp: new Date(Date.now() - 1000 * 60 * 60 * 2),
    read: true,
    category: 'Deadline',
  },
  {
    id: '4',
    type: 'error',
    title: 'Sync failed',
    message: 'Unable to sync with reinsurance partner. Retrying in 10 minutes.',
    timestamp: new Date(Date.now() - 1000 * 60 * 60 * 4),
    read: true,
    category: 'System',
  },
  {
    id: '5',
    type: 'system',
    title: 'System maintenance',
    message: 'Scheduled maintenance tonight 2:00-4:00 AM EST. System may be unavailable.',
    timestamp: new Date(Date.now() - 1000 * 60 * 60 * 24),
    read: true,
    category: 'Maintenance',
  },
  {
    id: '6',
    type: 'info',
    title: 'New team member',
    message: 'Sarah Chen has joined the underwriting team.',
    timestamp: new Date(Date.now() - 1000 * 60 * 60 * 25),
    read: true,
    category: 'Team',
  },
  {
    id: '7',
    type: 'success',
    title: 'Rule updated',
    message: 'Medical impairment rule M-045 has been updated with new criteria.',
    timestamp: new Date(Date.now() - 1000 * 60 * 60 * 48),
    read: true,
    category: 'Rules',
  },
];

export const Default: Story = {
  args: {
    notifications: mockNotifications,
    onNotificationClick: (n) => console.log('Clicked:', n.title),
    onMarkRead: (id) => console.log('Mark read:', id),
    onMarkAllRead: () => console.log('Mark all read'),
    onDelete: (id) => console.log('Delete:', id),
  },
};

export const WithUnreadCount: Story = {
  args: {
    notifications: mockNotifications,
    unreadCount: 3,
    onNotificationClick: (n) => console.log('Clicked:', n.title),
    onMarkRead: (id) => console.log('Mark read:', id),
    onMarkAllRead: () => console.log('Mark all read'),
    onDelete: (id) => console.log('Delete:', id),
  },
};

export const Empty: Story = {
  args: {
    notifications: [],
    emptyContent: 'All caught up! No new notifications.',
  },
};

export const Loading: Story = {
  args: {
    notifications: mockNotifications,
    loading: true,
  },
};

export const WithoutGrouping: Story = {
  args: {
    notifications: mockNotifications,
    groupByDate: false,
    onNotificationClick: (n) => console.log('Clicked:', n.title),
    onMarkRead: (id) => console.log('Mark read:', id),
    onMarkAllRead: () => console.log('Mark all read'),
    onDelete: (id) => console.log('Delete:', id),
  },
};

export const WithoutAvatars: Story = {
  args: {
    notifications: mockNotifications,
    showAvatar: false,
    onNotificationClick: (n) => console.log('Clicked:', n.title),
    onMarkRead: (id) => console.log('Mark read:', id),
    onMarkAllRead: () => console.log('Mark all read'),
    onDelete: (id) => console.log('Delete:', id),
  },
};

export const TopLeftPlacement: Story = {
  args: {
    notifications: mockNotifications,
    placement: 'topLeft',
    onNotificationClick: (n) => console.log('Clicked:', n.title),
    onMarkRead: (id) => console.log('Mark read:', id),
    onMarkAllRead: () => console.log('Mark all read'),
    onDelete: (id) => console.log('Delete:', id),
  },
};

export const CustomTrigger: Story = {
  render: () => (
    <DSNotificationCenter
      notifications={mockNotifications}
      trigger={
        <DSButton variant="outline" icon={<DSIcon icon={Icons.Bell} size={18} />}>
          Notifications <DSIcon icon={Icons.ChevronDown} size={14} />
        </DSButton>
      }
      onNotificationClick={(n) => console.log('Clicked:', n.title)}
      onMarkRead={(id) => console.log('Mark read:', id)}
      onMarkAllRead={() => console.log('Mark all read')}
      onDelete={(id) => console.log('Delete:', id)}
    />
  ),
};

export const WithContext: Story = {
  render: () => {
    const NotificationBell: React.FC = () => {
      const { notifications, unreadCount, addNotification, markRead, markAllRead, deleteNotification } = useDSNotificationCenter();

      return (
        <DSNotificationCenter
          notifications={notifications}
          unreadCount={unreadCount}
          onNotificationClick={(n) => { markRead(n.id); console.log('Clicked:', n.title); }}
          onMarkRead={markRead}
          onMarkAllRead={markAllRead}
          onDelete={deleteNotification}
        />
      );
    };

    return (
      <DSNotificationCenterProvider initialNotifications={mockNotifications}>
        <div style={{ display: 'flex', gap: '16px', alignItems: 'center', flexWrap: 'wrap' }}>
          <NotificationBell />
          <DSButton
            variant="primary"
            onClick={() => {
              const { addNotification } = useDSNotificationCenter();
              addNotification({
                type: 'info',
                title: 'Test Notification',
                message: 'This is a test notification added via context',
                category: 'Test',
              });
            }}
          >
            Add Test Notification
          </DSButton>
          <DSButton
            variant="secondary"
            onClick={() => {
              const { markAllRead } = useDSNotificationCenter();
              markAllRead();
            }}
          >
            Mark All Read
          </DSButton>
        </div>
      </DSNotificationCenterProvider>
    );
  },
};

export const InteractiveDemo: Story = {
  render: () => {
    const [notifications, setNotifications] = useState([...mockNotifications]);

    const addRandomNotification = () => {
      const types: DSNotification['type'][] = ['info', 'success', 'warning', 'error', 'system'];
      const titles = ['New assignment', 'Report ready', 'Deadline reminder', 'System alert', 'Team update'];
      const messages = [
        'A new policy has been assigned to you.',
        'Your requested report is now available.',
        'A review deadline is approaching.',
        'A system event requires your attention.',
        'A team member has posted an update.',
      ];
      const categories = ['Assignment', 'Report', 'Deadline', 'System', 'Team'];

      const idx = Math.floor(Math.random() * types.length);
      const newNotification: DSNotification = {
        id: `notif-${Date.now()}`,
        type: types[idx],
        title: titles[idx],
        message: messages[idx],
        timestamp: new Date(),
        read: false,
        category: categories[idx],
      };

      setNotifications((prev) => [newNotification, ...prev]);
    };

    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
        <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
          <DSButton variant="primary" onClick={addRandomNotification} icon={<DSIcon icon={Icons.Plus} size={14} />}>
            Add Random Notification
          </DSButton>
          <DSButton variant="secondary" onClick={() => setNotifications((prev) => prev.map((n) => ({ ...n, read: true })))} icon={<DSIcon icon={Icons.CheckCircle} size={14} />}>
            Mark All Read
          </DSButton>
          <DSButton variant="ghost" onClick={() => setNotifications([])} icon={<DSIcon icon={Icons.Delete} size={14} />}>
            Clear All
          </DSButton>
        </div>

        <DSNotificationCenter
          notifications={notifications}
          onNotificationClick={(n) => console.log('Clicked:', n.title)}
          onMarkRead={(id) => setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)))}
          onMarkAllRead={() => setNotifications((prev) => prev.map((n) => ({ ...n, read: true })))}
          onDelete={(id) => setNotifications((prev) => prev.filter((n) => n.id !== id))}
        />
      </div>
    );
  },
};

export const AllTypes: Story = {
  args: {
    notifications: [
      { id: '1', type: 'info', title: 'Information', message: 'This is an info notification', timestamp: new Date(), read: false, category: 'Info' },
      { id: '2', type: 'success', title: 'Success', message: 'This is a success notification', timestamp: new Date(), read: false, category: 'Success' },
      { id: '3', type: 'warning', title: 'Warning', message: 'This is a warning notification', timestamp: new Date(), read: false, category: 'Warning' },
      { id: '4', type: 'error', title: 'Error', message: 'This is an error notification', timestamp: new Date(), read: false, category: 'Error' },
      { id: '5', type: 'system', title: 'System', message: 'This is a system notification', timestamp: new Date(), read: false, category: 'System' },
    ],
    onNotificationClick: (n) => console.log('Clicked:', n.title),
    onMarkRead: (id) => console.log('Mark read:', id),
    onMarkAllRead: () => console.log('Mark all read'),
    onDelete: (id) => console.log('Delete:', id),
  },
};