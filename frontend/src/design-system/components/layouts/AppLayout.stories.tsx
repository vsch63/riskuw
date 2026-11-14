/**
 * AppLayout Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';
import { AppLayout, AppLayoutMenuItem } from './AppLayout';
import { DSButton } from '../atoms/DSButton';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { DSCard } from '../molecules/DSCard';
import { DSMetricCard } from '../organisms/DSMetricCard';
import { DSNotificationCenterProvider } from '../organisms/DSNotificationCenter';

const meta: Meta<typeof AppLayout> = {
  title: 'Layouts/AppLayout',
  component: AppLayout,
  parameters: {
    layout: 'fullscreen',
  },
  tags: ['autodocs'],
  decorators: [
    (Story) => (
      <DSNotificationCenterProvider>
        <div style={{ minHeight: '600px' }}>
          <Story />
        </div>
      </DSNotificationCenterProvider>
    ),
  ],
  argTypes: {
    defaultCollapsed: { control: 'boolean' },
    fixedSider: { control: 'boolean' },
    fixedHeader: { control: 'boolean' },
    showThemeToggle: { control: 'boolean' },
    showNotifications: { control: 'boolean' },
    showUserMenu: { control: 'boolean' },
  },
};

export default meta;
type Story = StoryObj<typeof AppLayout>;

const defaultMenuItems: AppLayoutMenuItem[] = [
  { key: 'dashboard', label: 'Dashboard', icon: <DSIcon icon={Icons.Dashboard} size={16} />, path: '/dashboard' },
  { key: 'policies', label: 'Policies', icon: <DSIcon icon={Icons.FileText} size={16} />, path: '/policies', badge: 3 },
  {
    key: 'underwriting',
    label: 'Underwriting',
    icon: <DSIcon icon={Icons.Safety} size={16} />,
    children: [
      { key: 'rules', label: 'Rule Library', icon: <DSIcon icon={Icons.Book} size={14} />, path: '/underwriting/rules' },
      { key: 'custom-rules', label: 'Custom Rules', icon: <DSIcon icon={Icons.Edit} size={14} />, path: '/underwriting/custom-rules' },
      { key: 'bundles', label: 'Rule Bundles', icon: <DSIcon icon={Icons.Box} size={14} />, path: '/underwriting/bundles' },
      { key: 'assign', label: 'Assign to Product', icon: <DSIcon icon={Icons.Link} size={14} />, path: '/underwriting/assign' },
    ],
  },
  {
    key: 'products',
    label: 'Products',
    icon: <DSIcon icon={Icons.Box} size={16} />,
    children: [
      { key: 'product-list', label: 'Product Catalog', path: '/products' },
      { key: 'product-config', label: 'Configuration', path: '/products/config' },
      { key: 'fields', label: 'Manage Fields', path: '/products/fields' },
    ],
  },
  { key: 'reports', label: 'Reports', icon: <DSIcon icon={Icons.BarChart} size={16} />, path: '/reports' },
  { key: 'admin', label: 'Administration', icon: <DSIcon icon={Icons.Setting} size={16} />, path: '/admin' },
];

export const Default: Story = {
  args: {
    appName: 'RiskUW',
    menuItems: defaultMenuItems,
    selectedKey: 'dashboard',
    defaultOpenKeys: ['underwriting', 'products'],
    user: {
      name: 'Sarah Johnson',
      email: 'sarah@company.com',
      role: 'Senior Underwriter',
      initials: 'SJ',
    },
    headerRight: (
      <DSButton size="small" variant="ghost" icon={<DSIcon icon={Icons.Search} size={16} />}>
        Search
      </DSButton>
    ),
    children: (
      <div style={{ padding: '24px 32px', maxWidth: '1200px', margin: '0 auto' }}>
        <div style={{ marginBottom: '24px' }}>
          <h1 style={{ fontSize: '28px', fontWeight: 700, color: 'var(--slate-100)', fontFamily: 'var(--font-display)', margin: 0 }}>Dashboard</h1>
          <p style={{ color: 'var(--slate-400)', marginTop: '4px' }}>Welcome back, Sarah! Here's your portfolio overview.</p>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '16px', marginBottom: '24px' }}>
          <DSMetricCard title="Total Policies" value={1284} previousValue={1156} icon={<DSIcon icon={Icons.FileText} size={24} />} iconColor="var(--teal-500)" iconBg="rgba(0,212,170,0.12)" />
          <DSMetricCard title="Revenue (YTD)" value={2345678} previousValue={1987654} format="currency" icon={<DSIcon icon={Icons.DollarCircle} size={24} />} iconColor="var(--green-500)" iconBg="rgba(24,201,106,0.12)" />
          <DSMetricCard title="Active Claims" value={47} previousValue={52} trendGoodWhenUp={false} icon={<DSIcon icon={Icons.ExclamationCircle} size={24} />} iconColor="var(--red-500)" iconBg="rgba(255,71,87,0.12)" />
          <DSMetricCard title="Approval Rate" value={0.947} previousValue={0.923} format="percent" decimals={1} icon={<DSIcon icon={Icons.Percent} size={24} />} iconColor="var(--blue-500)" iconBg="rgba(0,122,255,0.12)" />
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(350px, 1fr))', gap: '16px' }}>
          <DSCard title="Recent Policies" subtitle="Last 5 updated" actions={<DSButton size="small" variant="ghost">View All</DSButton>}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '12px 0', borderBottom: '1px solid var(--alpha-07)' }}>
                <div>
                  <div style={{ fontWeight: 500, color: 'var(--slate-200)' }}>POL-2024-001234</div>
                  <div style={{ fontSize: '12px', color: 'var(--slate-400)' }}>John Smith • $500K • 20yr Term</div>
                </div>
                <DSIcon icon={Icons.CheckCircle} size={16} style={{ color: 'var(--green-500)' }} />
              </div>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '12px 0', borderBottom: '1px solid var(--alpha-07)' }}>
                <div>
                  <div style={{ fontWeight: 500, color: 'var(--slate-200)' }}>POL-2024-001233</div>
                  <div style={{ fontSize: '12px', color: 'var(--slate-400)' }}>Jane Doe • $250K • 10yr Term</div>
                </div>
                <DSIcon icon={Icons.ClockCircle} size={16} style={{ color: 'var(--amber-500)' }} />
              </div>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '12px 0' }}>
                <div>
                  <div style={{ fontWeight: 500, color: 'var(--slate-200)' }}>POL-2024-001232</div>
                  <div style={{ fontSize: '12px', color: 'var(--slate-400)' }}>Bob Wilson • $1M • 30yr Term</div>
                </div>
                <DSIcon icon={Icons.CloseCircle} size={16} style={{ color: 'var(--red-500)' }} />
              </div>
            </div>
          </DSCard>
          <DSCard title="Quick Actions" subtitle="Common tasks">
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
              <DSButton variant="primary" block icon={<DSIcon icon={Icons.Plus} size={14} />}>New Application</DSButton>
              <DSButton variant="secondary" block icon={<DSIcon icon={Icons.Upload} size={14} />}>Upload Documents</DSButton>
              <DSButton variant="ghost" block icon={<DSIcon icon={Icons.Search} size={14} />}>Find Policy</DSButton>
              <DSButton variant="outline" block icon={<DSIcon icon={Icons.Download} size={14} />}>Export Report</DSButton>
            </div>
          </DSCard>
        </div>
      </div>
    ),
  },
};

export const Collapsed: Story = {
  args: {
    ...Default.args,
    defaultCollapsed: true,
  },
};

export const WithCustomLogo: Story = {
  args: {
    ...Default.args,
    logo: (
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
        <div style={{ width: '32px', height: '32px', borderRadius: 'var(--radius-md)', background: 'linear-gradient(135deg, #6366f1, #8b5cf6)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <DSIcon icon={Icons.Shield} size={18} style={{ color: '#fff' }} />
        </div>
        <span style={{ fontSize: '16px', fontWeight: 700, color: 'var(--slate-100)', fontFamily: 'var(--font-display)' }}>RiskUW Pro</span>
      </div>
    ),
  },
};

export const WithUserMenu: Story = {
  args: {
    ...Default.args,
    user: {
      name: 'Michael Chen',
      email: 'michael@reinsure.com',
      role: 'Chief Underwriting Officer',
      initials: 'MC',
    },
    headerRight: (
      <>
        <DSButton size="small" variant="ghost" icon={<DSIcon icon={Icons.HelpCircle} size={16} />}>Help</DSButton>
        <DSButton size="small" variant="primary" icon={<DSIcon icon={Icons.Plus} size={14} />}>New Case</DSButton>
      </>
    ),
  },
};

export const MinimalMenu: Story = {
  args: {
    appName: 'RiskUW',
    menuItems: [
      { key: 'home', label: 'Home', icon: <DSIcon icon={Icons.Home} size={16} />, path: '/' },
      { key: 'policies', label: 'Policies', icon: <DSIcon icon={Icons.FileText} size={16} />, path: '/policies' },
      { key: 'reports', label: 'Reports', icon: <DSIcon icon={Icons.BarChart} size={16} />, path: '/reports' },
      { key: 'settings', label: 'Settings', icon: <DSIcon icon={Icons.Setting} size={16} />, path: '/settings' },
    ],
    selectedKey: 'home',
    user: {
      name: 'User',
      email: 'user@example.com',
      initials: 'US',
    },
    children: (
      <div style={{ padding: '32px', textAlign: 'center' }}>
        <h1 style={{ fontSize: '32px', fontWeight: 700, color: 'var(--slate-100)', marginBottom: '16px' }}>Minimal Layout</h1>
        <p style={{ color: 'var(--slate-400)', fontSize: '16px' }}>Simple sidebar with essential navigation only</p>
      </div>
    ),
  },
};

export const DeepNestedMenu: Story = {
  args: {
    ...Default.args,
    menuItems: [
      { key: 'dashboard', label: 'Dashboard', icon: <DSIcon icon={Icons.Dashboard} size={16} />, path: '/dashboard' },
      {
        key: 'underwriting',
        label: 'Underwriting',
        icon: <DSIcon icon={Icons.Safety} size={16} />,
        children: [
          {
            key: 'rules',
            label: 'Rules',
            icon: <DSIcon icon={Icons.Book} size={14} />,
            children: [
              { key: 'library', label: 'Rule Library', path: '/rules/library' },
              { key: 'custom', label: 'Custom Rules', path: '/rules/custom' },
              { key: 'templates', label: 'Templates', path: '/rules/templates' },
              { key: 'bundles', label: 'Rule Bundles', path: '/rules/bundles' },
            ],
          },
          {
            key: 'products',
            label: 'Products',
            icon: <DSIcon icon={Icons.Box} size={14} />,
            children: [
              { key: 'catalog', label: 'Catalog', path: '/products' },
              { key: 'config', label: 'Configuration', path: '/products/config' },
              { key: 'fields', label: 'Fields', path: '/products/fields' },
              { key: 'variants', label: 'Variants', path: '/products/variants' },
            ],
          },
          { key: 'workflows', label: 'Workflows', icon: <DSIcon icon={Icons.Flow} size={14} />, path: '/workflows' },
        ],
      },
      { key: 'reports', label: 'Reports', icon: <DSIcon icon={Icons.BarChart} size={16} />, path: '/reports' },
    ],
  },
};

export const MobileView: Story = {
  args: {
    ...Default.args,
    mobileBreakpoint: 1200, // Force mobile view for demo
  },
};

export const FixedLayout: Story = {
  args: {
    ...Default.args,
    fixedSider: true,
    fixedHeader: true,
  },
};

export const WithFooterInSider: Story = {
  args: {
    ...Default.args,
    siderFooter: (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
        <DSButton variant="ghost" block size="small" icon={<DSIcon icon={Icons.HelpCircle} size={14} />}>Help Center</DSButton>
        <DSButton variant="ghost" block size="small" icon={<DSIcon icon={Icons.Logout} size={14} />}>Logout</DSButton>
      </div>
    ),
  },
};

export const ContentHeavy: Story = {
  args: {
    ...Default.args,
    children: (
      <div style={{ padding: '24px 32px', maxWidth: '1400px', margin: '0 auto' }}>
        <h1 style={{ fontSize: '28px', fontWeight: 700, color: 'var(--slate-100)', fontFamily: 'var(--font-display)', marginBottom: '24px' }}>Data Tables</h1>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
          <DSCard title="Large Dataset" subtitle="10,000+ records with virtual scrolling">
            <div style={{ height: '400px', background: 'var(--alpha-03)', borderRadius: 'var(--radius-sm)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--slate-400)' }}>
              Table with virtual scrolling would render here
            </div>
          </DSCard>
          <DSCard title="Analytics Chart" subtitle="Revenue trends by product line">
            <div style={{ height: '300px', background: 'var(--alpha-03)', borderRadius: 'var(--radius-sm)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--slate-400)' }}>
              Chart component would render here
            </div>
          </DSCard>
        </div>
      </div>
    ),
  },
};

export const ControlledCollapsed: Story = {
  render: () => {
    const [collapsed, setCollapsed] = useState(false);

    return (
      <>
        <DSButton
          style={{ position: 'fixed', top: '20px', right: '20px', zIndex: 1000, boxShadow: 'var(--shadow-card)' }}
          onClick={() => setCollapsed(!collapsed)}
          variant="primary"
        >
          Toggle Sidebar ({collapsed ? 'collapsed' : 'expanded'})
        </DSButton>
        <AppLayout
          appName="RiskUW"
          menuItems={defaultMenuItems}
          selectedKey="dashboard"
          defaultOpenKeys={['underwriting', 'products']}
          collapsed={collapsed}
          onCollapseChange={setCollapsed}
          user={{ name: 'Test User', email: 'test@test.com', initials: 'TU' }}
          children={
            <div style={{ padding: '24px 32px', maxWidth: '1200px', margin: '0 auto' }}>
              <h1 style={{ fontSize: '28px', fontWeight: 700, color: 'var(--slate-100)', fontFamily: 'var(--font-display)', marginBottom: '16px' }}>Controlled Collapsed State</h1>
              <p style={{ color: 'var(--slate-400)' }}>Use the button in the top-right to toggle the sidebar programmatically.</p>
              <p style={{ color: 'var(--slate-400)', marginTop: '8px' }}>Current state: <strong>{collapsed ? 'Collapsed' : 'Expanded'}</strong></p>
            </div>
          }
        />
      </>
    );
  },
};