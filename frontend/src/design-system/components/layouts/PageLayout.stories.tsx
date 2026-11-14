/**
 * PageLayout Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { PageLayout, SectionLayout, GridLayout, StackLayout } from './PageLayout';
import { DSButton } from '../atoms/DSButton';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { DSCard } from '../molecules/DSCard';
import { DSMetricCard } from '../organisms/DSMetricCard';
import { DSNotificationCenterProvider } from '../organisms/DSNotificationCenter';

const meta: Meta<typeof PageLayout> = {
  title: 'Layouts/PageLayout',
  component: PageLayout,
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
    padding: { control: 'select', options: ['none', 'sm', 'md', 'lg'] },
    background: { control: 'select', options: ['default', 'secondary', 'transparent'] },
    showThemeToggle: { control: 'boolean' },
    showNotifications: { control: 'boolean' },
  },
};

export default meta;
type Story = StoryObj<typeof PageLayout>;

export const Default: Story = {
  args: {
    title: 'Dashboard',
    subtitle: 'Overview of your underwriting portfolio',
    breadcrumbs: [
      { label: 'Home', path: '/' },
      { label: 'Dashboard' },
    ],
    headerActions: (
      <>
        <DSButton variant="secondary" icon={<DSIcon icon={Icons.Download} size={14} />}>Export</DSButton>
        <DSButton variant="primary" icon={<DSIcon icon={Icons.Plus} size={14} />}>New Policy</DSButton>
      </>
    ),
    children: (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
        <DSMetricCardGrid
          columns={{ mobile: 1, tablet: 2, desktop: 4 }}
          gap="md"
          items={[
            { key: '1', title: 'Total Policies', value: 1284, previousValue: 1156, icon: <DSIcon icon={Icons.FileText} size={24} />, iconColor: 'var(--teal-500)', iconBg: 'rgba(0,212,170,0.12)' },
            { key: '2', title: 'Revenue', value: 2345678, previousValue: 1987654, format: 'currency', icon: <DSIcon icon={Icons.DollarCircle} size={24} />, iconColor: 'var(--green-500)', iconBg: 'rgba(24,201,106,0.12)' },
            { key: '3', title: 'Active Claims', value: 47, previousValue: 52, trendGoodWhenUp: false, icon: <DSIcon icon={Icons.ExclamationCircle} size={24} />, iconColor: 'var(--red-500)', iconBg: 'rgba(255,71,87,0.12)' },
            { key: '4', title: 'Approval Rate', value: 0.947, previousValue: 0.923, format: 'percent', decimals: 1, icon: <DSIcon icon={Icons.Percent} size={24} />, iconColor: 'var(--blue-500)', iconBg: 'rgba(0,122,255,0.12)' },
          ]}
        />
        <SectionLayout title="Recent Activity" subtitle="Latest updates across your portfolio" actions={<DSButton size="small" variant="ghost">View All</DSButton>}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '16px' }}>
            <DSCard title="Policy POL-2024-001234" subtitle="Assigned to you">
              <p style={{ color: 'var(--slate-300)' }}>New application received for review. Priority: High</p>
            </DSCard>
            <DSCard title="Report Generated" subtitle="2 minutes ago">
              <p style={{ color: 'var(--slate-300)' }}>Monthly underwriting summary is ready for download.</p>
            </DSCard>
            <DSCard title="Rule Update" subtitle="Medical Impairment M-045">
              <p style={{ color: 'var(--slate-300)' }}>Updated criteria for cardiac conditions. Effective immediately.</p>
            </DSCard>
          </div>
        </SectionLayout>
      </div>
    ),
  },
};

export const WithBreadcrumbs: Story = {
  args: {
    title: 'Policy Details',
    subtitle: 'POL-2024-001234 • John Smith',
    breadcrumbs: [
      { label: 'Home', path: '/' },
      { label: 'Policies', path: '/policies' },
      { label: 'POL-2024-001234' },
    ],
    headerActions: (
      <DSButton variant="primary" icon={<DSIcon icon={Icons.Edit} size={14} />}>Edit Policy</DSButton>
    ),
    children: (
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '16px' }}>
        <DSCard title="Applicant Info" subtitle="Personal details">
          <div style={{ color: 'var(--slate-300)', lineHeight: 1.8 }}>
            <strong>Name:</strong> John Smith<br />
            <strong>Age:</strong> 45<br />
            <strong>State:</strong> California<br />
            <strong>Occupation:</strong> Software Engineer
          </div>
        </DSCard>
        <DSCard title="Coverage Details" subtitle="Policy specifics">
          <div style={{ color: 'var(--slate-300)', lineHeight: 1.8 }}>
            <strong>Amount:</strong> $500,000<br />
            <strong>Term:</strong> 20 years<br />
            <strong>Premium:</strong> $1,245/yr<br />
            <strong>Rating:</strong> Standard Plus
          </div>
        </DSCard>
        <DSCard title="Medical Summary" subtitle="Key findings">
          <div style={{ color: 'var(--slate-300)', lineHeight: 1.8 }}>
            <strong>BMI:</strong> 26.4<br />
            <strong>Blood Pressure:</strong> 128/82<br />
            <strong>Cholesterol:</strong> 198 mg/dL<br />
            <strong>Family History:</strong> None
          </div>
        </DSCard>
      </div>
    ),
  },
};

export const Minimal: Story = {
  args: {
    title: 'Settings',
    showThemeToggle: false,
    showNotifications: false,
    padding: 'lg',
    background: 'secondary',
    children: (
      <div style={{ maxWidth: '600px' }}>
        <DSCard title="Profile Settings" subtitle="Manage your account information">
          <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            <div style={{ display: 'flex', gap: '16px' }}>
              <div style={{ flex: 1 }}>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, color: 'var(--slate-400)', marginBottom: '4px' }}>First Name</label>
                <input type="text" defaultValue="John" style={{ width: '100%', padding: '8px 12px', borderRadius: 'var(--radius-sm)', border: '1px solid var(--alpha-07)', background: 'var(--slate-900)', color: 'var(--slate-100)', fontFamily: 'var(--font-body)' }} />
              </div>
              <div style={{ flex: 1 }}>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, color: 'var(--slate-400)', marginBottom: '4px' }}>Last Name</label>
                <input type="text" defaultValue="Smith" style={{ width: '100%', padding: '8px 12px', borderRadius: 'var(--radius-sm)', border: '1px solid var(--alpha-07)', background: 'var(--slate-900)', color: 'var(--slate-100)', fontFamily: 'var(--font-body)' }} />
              </div>
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '12px', fontWeight: 500, color: 'var(--slate-400)', marginBottom: '4px' }}>Email</label>
              <input type="email" defaultValue="john@company.com" style={{ width: '100%', padding: '8px 12px', borderRadius: 'var(--radius-sm)', border: '1px solid var(--alpha-07)', background: 'var(--slate-900)', color: 'var(--slate-100)', fontFamily: 'var(--font-body)' }} />
            </div>
            <DSButton variant="primary" style={{ width: 'fit-content' }}>Save Changes</DSButton>
          </div>
        </DSCard>
      </div>
    ),
  },
};

export const WithFooter: Story = {
  args: {
    title: 'Report Builder',
    subtitle: 'Create custom underwriting reports',
    footer: (
      <>
        <span style={{ fontSize: '12px', color: 'var(--slate-400)' }}>RiskUW v2.4.0 • Last updated Jan 15, 2024</span>
        <DSButton variant="ghost" size="small">Help</DSButton>
        <DSButton variant="ghost" size="small">Privacy</DSButton>
        <DSButton variant="ghost" size="small">Terms</DSButton>
      </>
    ),
    children: (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
        <DSCard title="Report Templates" subtitle="Choose a starting point">
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '12px' }}>
            <DSCard title="Monthly Summary" clickable style={{ cursor: 'pointer' }}>
              <p style={{ color: 'var(--slate-400)', fontSize: '13px' }}>Portfolio overview with key metrics</p>
            </DSCard>
            <DSCard title="Claims Analysis" clickable style={{ cursor: 'pointer' }}>
              <p style={{ color: 'var(--slate-400)', fontSize: '13px' }}>Detailed claims breakdown by type</p>
            </DSCard>
            <DSCard title="Rule Performance" clickable style={{ cursor: 'pointer' }}>
              <p style={{ color: 'var(--slate-400)', fontSize: '13px' }}>Effectiveness of underwriting rules</p>
            </DSCard>
            <DSCard title="Custom Report" clickable style={{ cursor: 'pointer' }}>
              <p style={{ color: 'var(--slate-400)', fontSize: '13px' }}>Build your own report from scratch</p>
            </DSCard>
          </div>
        </DSCard>
      </div>
    ),
  },
};

export const SectionLayoutDemo: Story = {
  render: () => (
    <PageLayout title="Page with Sections" subtitle="Demonstrating SectionLayout component">
      <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
        <SectionLayout title="Personal Information" subtitle="Basic applicant details" actions={<DSButton size="small" variant="ghost">Edit</DSButton>}>
          <GridLayout columns={{ mobile: 1, tablet: 2, desktop: 2 }} gap="md">
            <DSCard title="Name" subtitle="John Smith">
              <p style={{ color: 'var(--slate-300)', fontSize: '18px', fontWeight: 500 }}>John Smith</p>
            </DSCard>
            <DSCard title="Contact" subtitle="Email & Phone">
              <p style={{ color: 'var(--slate-300)', lineHeight: 1.8 }}>john@example.com<br />+1 (555) 123-4567</p>
            </DSCard>
          </GridLayout>
        </SectionLayout>

        <SectionLayout title="Financial Details" subtitle="Income and assets" divider={true}>
          <StackLayout direction="vertical" gap="md">
            <DSCard title="Annual Income" subtitle="$125,000">
              <p style={{ color: 'var(--teal-500)', fontSize: '24px', fontWeight: 700, fontFamily: 'var(--font-mono)' }}>$125,000</p>
            </DSCard>
            <DSCard title="Net Worth" subtitle="$450,000">
              <p style={{ color: 'var(--teal-500)', fontSize: '24px', fontWeight: 700, fontFamily: 'var(--font-mono)' }}>$450,000</p>
            </DSCard>
          </StackLayout>
        </SectionLayout>

        <SectionLayout title="Risk Assessment" subtitle="Underwriting evaluation" actions={<DSButton size="small" variant="primary">Run Assessment</DSButton>}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '16px' }}>
            <DSCard title="Medical Risk" subtitle="Low">
              <div style={{ color: 'var(--green-500)', fontSize: '32px', fontWeight: 700 }}>Low</div>
            </DSCard>
            <DSCard title="Financial Risk" subtitle="Very Low">
              <div style={{ color: 'var(--green-500)', fontSize: '32px', fontWeight: 700 }}>Very Low</div>
            </DSCard>
            <DSCard title="Lifestyle Risk" subtitle="Moderate">
              <div style={{ color: 'var(--amber-500)', fontSize: '32px', fontWeight: 700 }}>Moderate</div>
            </DSCard>
          </div>
        </SectionLayout>
      </div>
    </PageLayout>
  ),
};

export const GridAndStackLayouts: Story = {
  render: () => (
    <PageLayout title="Layout Components" subtitle="GridLayout and StackLayout examples" showThemeToggle={false} showNotifications={false}>
      <SectionLayout title="GridLayout" subtitle="Responsive grid system">
        <GridLayout columns={{ mobile: 1, tablet: 2, desktop: 3 }} gap="md">
          <DSCard title="Card 1" subtitle="Grid item">Content</DSCard>
          <DSCard title="Card 2" subtitle="Grid item">Content</DSCard>
          <DSCard title="Card 3" subtitle="Grid item">Content</DSCard>
          <DSCard title="Card 4" subtitle="Grid item">Content</DSCard>
          <DSCard title="Card 5" subtitle="Grid item">Content</DSCard>
          <DSCard title="Card 6" subtitle="Grid item">Content</DSCard>
        </GridLayout>
      </SectionLayout>

      <SectionLayout title="StackLayout Vertical" subtitle="Vertical stack with gap">
        <StackLayout direction="vertical" gap="md" align="stretch">
          <DSCard title="Item 1">Vertical stack item</DSCard>
          <DSCard title="Item 2">Vertical stack item</DSCard>
          <DSCard title="Item 3">Vertical stack item</DSCard>
        </StackLayout>
      </SectionLayout>

      <SectionLayout title="StackLayout Horizontal" subtitle="Horizontal stack with wrap">
        <StackLayout direction="horizontal" gap="md" wrap={true} align="center">
          <DSCard style={{ width: '200px' }}>Horizontal item</DSCard>
          <DSCard style={{ width: '200px' }}>Horizontal item</DSCard>
          <DSCard style={{ width: '200px' }}>Horizontal item</DSCard>
          <DSCard style={{ width: '200px' }}>Horizontal item</DSCard>
          <DSCard style={{ width: '200px' }}>Horizontal item</DSCard>
        </StackLayout>
      </SectionLayout>
    </PageLayout>
  ),
};