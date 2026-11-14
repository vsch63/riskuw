/**
 * DSModal Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';
import { DSModal } from './DSModal';
import { DSButton } from '../atoms/DSButton';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { DSFormField } from './DSFormField';
import { Form } from 'antd';

const meta: Meta<typeof DSModal> = {
  title: 'Molecules/DSModal',
  component: DSModal,
  parameters: {
    layout: 'centered',
  },
  tags: ['autodocs'],
  argTypes: {
    size: {
      control: 'select',
      options: ['sm', 'md', 'lg', 'xl', 'full'],
      description: 'Modal size',
    },
    open: {
      control: 'boolean',
      description: 'Modal visibility',
    },
    centered: {
      control: 'boolean',
      description: 'Center modal vertically',
    },
    maskClosable: {
      control: 'boolean',
      description: 'Close on mask click',
    },
    destroyOnClose: {
      control: 'boolean',
      description: 'Destroy on close',
    },
  },
};

export default meta;
type Story = StoryObj<typeof DSModal>;

export const Default: Story = {
  render: () => {
    const [open, setOpen] = useState(false);
    return (
      <>
        <DSButton variant="primary" onClick={() => setOpen(true)}>
          Open Modal
        </DSButton>
        <DSModal
          open={open}
          onClose={() => setOpen(false)}
          title="Modal Title"
          subtitle="This is a subtitle with additional context"
        >
          <div style={{ padding: '8px 0' }}>
            <p style={{ color: 'var(--slate-300)', lineHeight: 1.6 }}>
              This is the modal content. You can put any React components here including forms, tables,
              or other complex UI elements. The modal supports various sizes from small to full screen.
            </p>
          </div>
        </DSModal>
      </>
    );
  },
};

export const Small: Story = {
  render: () => {
    const [open, setOpen] = useState(false);
    return (
      <>
        <DSButton variant="primary" onClick={() => setOpen(true)}>
          Open Small Modal
        </DSButton>
        <DSModal
          open={open}
          onClose={() => setOpen(false)}
          size="sm"
          title="Small Modal"
        >
          <p style={{ color: 'var(--slate-300)', padding: '8px 0' }}>This is a small modal (400px wide). Good for simple confirmations or short forms.</p>
        </DSModal>
      </>
    );
  },
};

export const Large: Story = {
  render: () => {
    const [open, setOpen] = useState(false);
    return (
      <>
        <DSButton variant="primary" onClick={() => setOpen(true)}>
          Open Large Modal
        </DSButton>
        <DSModal
          open={open}
          onClose={() => setOpen(false)}
          size="lg"
          title="Large Modal"
          subtitle="More space for complex content"
        >
          <div style={{ padding: '8px 0' }}>
            <p style={{ color: 'var(--slate-300)', marginBottom: 16 }}>This large modal (720px) provides ample space for detailed forms or data tables.</p>
            <Form layout="vertical">
              <DSFormField name="name" label="Full Name" placeholder="Enter your name" required />
              <DSFormField name="email" label="Email" type="text" placeholder="email@example.com" required />
              <DSFormField name="role" label="Role" type="select" placeholder="Select role" options={[
                { value: 'admin', label: 'Administrator' },
                { value: 'user', label: 'User' },
                { value: 'viewer', label: 'Viewer' },
              ]} />
            </Form>
          </div>
        </DSModal>
      </>
    );
  },
};

export const ExtraLarge: Story = {
  render: () => {
    const [open, setOpen] = useState(false);
    return (
      <>
        <DSButton variant="primary" onClick={() => setOpen(true)}>
          Open XL Modal
        </DSButton>
        <DSModal
          open={open}
          onClose={() => setOpen(false)}
          size="xl"
          title="Extra Large Modal"
          subtitle="Nearly full width for complex layouts"
        >
          <div style={{ padding: '8px 0' }}>
            <p style={{ color: 'var(--slate-300)', marginBottom: 16 }}>Extra large modal (960px) - ideal for side-by-side layouts or wide tables.</p>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '24px' }}>
              <div>
                <h4 style={{ color: 'var(--slate-200)', marginBottom: 12 }}>Left Panel</h4>
                <p style={{ color: 'var(--slate-400)' }}>Content for the left side of the modal.</p>
              </div>
              <div>
                <h4 style={{ color: 'var(--slate-200)', marginBottom: 12 }}>Right Panel</h4>
                <p style={{ color: 'var(--slate-400)' }}>Content for the right side of the modal.</p>
              </div>
            </div>
          </div>
        </DSModal>
      </>
    );
  },
};

export const FullScreen: Story = {
  render: () => {
    const [open, setOpen] = useState(false);
    return (
      <>
        <DSButton variant="primary" onClick={() => setOpen(true)}>
          Open Full Screen Modal
        </DSButton>
        <DSModal
          open={open}
          onClose={() => setOpen(false)}
          size="full"
          title="Full Screen Modal"
          subtitle="90% viewport width"
        >
          <div style={{ padding: '8px 0', height: '500px' }}>
            <p style={{ color: 'var(--slate-300)', marginBottom: 16 }}>Full screen modal - perfect for complex workflows or detailed views.</p>
            <div style={{ background: 'var(--alpha-03)', borderRadius: 'var(--radius-md)', padding: '24px', height: 'calc(100% - 40px)' }}>
              <p style={{ color: 'var(--slate-400)' }}>Full screen content area...</p>
            </div>
          </div>
        </DSModal>
      </>
    );
  },
};

export const ConfirmDialog: Story = {
  render: () => {
    const [open, setOpen] = useState(false);
    return (
      <>
        <DSButton variant="danger" onClick={() => setOpen(true)}>
          Delete Item
        </DSButton>
        <DSModal
          open={open}
          onClose={() => setOpen(false)}
          size="sm"
          title="Delete Confirmation"
          subtitle="This action cannot be undone"
          actions={[
            { key: 'cancel', label: 'Cancel', variant: 'ghost', onClick: () => setOpen(false), autoClose: true },
            { key: 'confirm', label: 'Delete', variant: 'danger', onClick: () => { alert('Deleted!'); setOpen(false); }, autoClose: true },
          ]}
        >
          <p style={{ color: 'var(--slate-300)', padding: '8px 0' }}>
            Are you sure you want to delete this item? This will permanently remove all associated data and cannot be recovered.
          </p>
        </DSModal>
      </>
    );
  },
};

export const WithCustomHeader: Story = {
  render: () => {
    const [open, setOpen] = useState(false);
    return (
      <>
        <DSButton variant="primary" onClick={() => setOpen(true)}>
          Custom Header
        </DSButton>
        <DSModal
          open={open}
          onClose={() => setOpen(false)}
          header={
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <div style={{ width: '40px', height: '40px', borderRadius: 'var(--radius-md)', background: 'rgba(0,212,170,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <DSIcon icon={Icons.Shield} size={20} style={{ color: 'var(--teal-500)' }} />
              </div>
              <div>
                <div style={{ fontSize: '18px', fontWeight: 600, color: 'var(--slate-200)' }}>Security Settings</div>
                <div style={{ fontSize: '13px', color: 'var(--slate-400)' }}>Manage your account security</div>
              </div>
            </div>
          }
        >
          <p style={{ color: 'var(--slate-300)', padding: '8px 0' }}>Modal with a completely custom header component.</p>
        </DSModal>
      </>
    );
  },
};

export const FormModal: Story = {
  render: () => {
    const [open, setOpen] = useState(false);
    return (
      <>
        <DSButton variant="primary" icon={<DSIcon icon={Icons.Plus} size={14} />} onClick={() => setOpen(true)}>
          Create New Rule
        </DSButton>
        <DSModal
          open={open}
          onClose={() => setOpen(false)}
          size="lg"
          title="Create New Rule"
          subtitle="Define a new underwriting rule"
          actions={[
            { key: 'cancel', label: 'Cancel', variant: 'ghost', onClick: () => setOpen(false), autoClose: true },
            { key: 'save', label: 'Save as Draft', variant: 'secondary', onClick: () => { alert('Saved as draft'); setOpen(false); }, autoClose: true },
            { key: 'publish', label: 'Publish', variant: 'primary', onClick: () => { alert('Published!'); setOpen(false); }, autoClose: true },
          ]}
        >
          <Form layout="vertical" style={{ padding: '8px 0' }}>
            <DSFormField name="ruleName" label="Rule Name" placeholder="Enter rule name" required />
            <DSFormField name="description" label="Description" type="textarea" placeholder="Describe the rule" inputProps={{ rows: 3 }} />
            <DSFormField name="category" label="Category" type="select" placeholder="Select category" options={[
              { value: 'medical', label: 'Medical' },
              { value: 'financial', label: 'Financial' },
              { value: 'lifestyle', label: 'Lifestyle' },
              { value: 'avocation', label: 'Avocation' },
            ]} required />
            <DSFormField name="severity" label="Severity" type="select" placeholder="Select severity" options={[
              { value: 'low', label: 'Low' },
              { value: 'medium', label: 'Medium' },
              { value: 'high', label: 'High' },
              { value: 'critical', label: 'Critical' },
            ]} required />
            <DSFormField name="active" label="Active" type="switch" />
          </Form>
        </DSModal>
      </>
    );
  },
};

export const AllSizes: Story = {
  render: () => {
    const [opens, setOpens] = useState<Record<string, boolean>>({});

    const sizes = ['sm', 'md', 'lg', 'xl', 'full'] as const;

    return (
      <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap' }}>
        {sizes.map((size) => (
          <div key={size} style={{ display: 'flex', flexDirection: 'column', gap: '8px', alignItems: 'center' }}>
            <DSButton
              variant="primary"
              onClick={() => setOpens((prev) => ({ ...prev, [size]: true }))}
            >
              Open {size.toUpperCase()}
            </DSButton>
            <DSModal
              open={opens[size] || false}
              onClose={() => setOpens((prev) => ({ ...prev, [size]: false }))}
              size={size}
              title={`${size.toUpperCase()} Modal`}
            >
              <p style={{ color: 'var(--slate-300)', padding: '8px 0' }}>{size} modal content</p>
            </DSModal>
          </div>
        ))}
      </div>
    );
  },
};