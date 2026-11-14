/**
 * DSDivider Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { DSDivider, DSSectionDivider } from './DSDivider';
import { DSButton } from './DSButton';
import { DSIcon, Icons } from './DSIcon';

const meta: Meta<typeof DSDivider> = {
  title: 'Atoms/DSDivider',
  component: DSDivider,
  parameters: {
    layout: 'padded',
  },
  tags: ['autodocs'],
  argTypes: {
    type: { control: 'select', options: ['horizontal', 'vertical'] },
    dashed: { control: 'boolean' },
    plain: { control: 'boolean' },
    labelPosition: { control: 'select', options: ['left', 'center', 'right'] },
  },
};

export default meta;
type Story = StoryObj<typeof DSDivider>;

export const Default: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
      <div>
        <p style={{ color: 'var(--slate-300)' }}>Content above divider</p>
        <DSDivider />
        <p style={{ color: 'var(--slate-300)' }}>Content below divider</p>
      </div>
      <div>
        <p style={{ color: 'var(--slate-300)' }}>With dashed line</p>
        <DSDivider dashed />
        <p style={{ color: 'var(--slate-300)' }}>Content below</p>
      </div>
    </div>
  ),
};

export const WithLabel: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
      <div>
        <p style={{ color: 'var(--slate-300)' }}>Section 1</p>
        <DSDivider label="Section 2" />
        <p style={{ color: 'var(--slate-300)' }}>Section 2 content</p>
      </div>
      <div>
        <p style={{ color: 'var(--slate-300)' }}>Section 1</p>
        <DSDivider label="OR" labelPosition="center" />
        <p style={{ color: 'var(--slate-300)' }}>Section 2 content</p>
      </div>
      <div>
        <p style={{ color: 'var(--slate-300)' }}>Left aligned label</p>
        <DSDivider label="Left" labelPosition="left" />
        <p style={{ color: 'var(--slate-300)' }}>Content</p>
      </div>
      <div>
        <p style={{ color: 'var(--slate-300)' }}>Right aligned label</p>
        <DSDivider label="Right" labelPosition="right" />
        <p style={{ color: 'var(--slate-300)' }}>Content</p>
      </div>
    </div>
  ),
};

export const Vertical: Story = {
  render: () => (
    <div style={{ display: 'flex', alignItems: 'center', gap: '16px', height: '100px' }}>
      <p style={{ color: 'var(--slate-300)' }}>Left</p>
      <DSDivider type="vertical" />
      <p style={{ color: 'var(--slate-300)' }}>Center</p>
      <DSDivider type="vertical" dashed />
      <p style={{ color: 'var(--slate-300)' }}>Right</p>
    </div>
  ),
};

export const ThicknessAndColor: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      <div>
        <p style={{ color: 'var(--slate-300)', marginBottom: '8px' }}>Default (1px)</p>
        <DSDivider />
      </div>
      <div>
        <p style={{ color: 'var(--slate-300)', marginBottom: '8px' }}>Thick (2px)</p>
        <DSDivider thickness={2} />
      </div>
      <div>
        <p style={{ color: 'var(--slate-300)', marginBottom: '8px' }}>Thicker (3px) with custom color</p>
        <DSDivider thickness={3} color="var(--teal-500)" />
      </div>
      <div>
        <p style={{ color: 'var(--slate-300)', marginBottom: '8px' }}>Custom color</p>
        <DSDivider color="var(--amber-500)" />
      </div>
    </div>
  ),
};

export const Plain: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0' }}>
      <p style={{ color: 'var(--slate-300)' }}>No margin (plain)</p>
      <DSDivider plain />
      <p style={{ color: 'var(--slate-300)' }}>No margin (plain)</p>
      <DSDivider plain />
      <p style={{ color: 'var(--slate-300)' }}>No margin (plain)</p>
    </div>
  ),
};

// DSSectionDivider Stories
export const SectionDivider: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
      <DSSectionDivider title="Personal Information" subtitle="Basic details" />
      <div style={{ color: 'var(--slate-300)', padding: '16px', background: 'var(--alpha-03)', borderRadius: 'var(--radius-sm)' }}>
        Content for personal information section
      </div>

      <DSSectionDivider title="Financial Details" subtitle="Income and assets" action={<DSButton size="small" variant="ghost">Edit</DSButton>} />
      <div style={{ color: 'var(--slate-300)', padding: '16px', background: 'var(--alpha-03)', borderRadius: 'var(--radius-sm)' }}>
        Content for financial details section
      </div>

      <DSSectionDivider title="Risk Assessment" subtitle="Underwriting evaluation" action={<DSButton size="small" variant="primary">Run Assessment</DSButton>} />
      <div style={{ color: 'var(--slate-300)', padding: '16px', background: 'var(--alpha-03)', borderRadius: 'var(--radius-sm)' }}>
        Content for risk assessment section
      </div>
    </div>
  ),
};

export const SectionDividerWithCustomColor: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
      <DSSectionDivider title="Primary Section" color="var(--teal-500)" />
      <DSSectionDivider title="Warning Section" color="var(--amber-500)" subtitle="Requires attention" />
      <DSSectionDivider title="Error Section" color="var(--red-500)" subtitle="Action needed" action={<DSButton size="small" variant="danger">Fix</DSButton>} />
      <DSSectionDivider title="Info Section" color="var(--blue-500)" subtitle="Informational" />
    </div>
  ),
};