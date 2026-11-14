/**
 * DSToast / DSNotification Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';
import { DSToastContainer, useDSToast, DSToast, useDSMessage, useDSNotification } from './DSToast';
import { DSButton } from '../atoms/DSButton';
import { DSIcon, Icons } from '../atoms/DSIcon';

const meta: Meta<typeof DSToastContainer> = {
  title: 'Molecules/DSToast',
  component: DSToastContainer,
  parameters: {
    layout: 'padded',
  },
  tags: ['autodocs'],
};

export default meta;
type Story = StoryObj<typeof DSToastContainer>;

// Demo component using the hook
const ToastDemo: React.FC = () => {
  const { success, error, warning, info, loading, addToast } = useDSToast();

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', maxWidth: '500px' }}>
      <DSButton variant="primary" onClick={() => success('Operation completed successfully!', { title: 'Success' })}>
        <DSIcon icon={Icons.CheckCircle} size={14} /> Show Success
      </DSButton>
      <DSButton variant="danger" onClick={() => error('Something went wrong. Please try again.', { title: 'Error', duration: 0 })}>
        <DSIcon icon={Icons.CloseCircle} size={14} /> Show Error
      </DSButton>
      <DSButton variant="warning" onClick={() => warning('This action requires attention', { title: 'Warning' })}>
        <DSIcon icon={Icons.Warning} size={14} /> Show Warning
      </DSButton>
      <DSButton variant="secondary" onClick={() => info('New update available', { title: 'Info' })}>
        <DSIcon icon={Icons.InfoCircle} size={14} /> Show Info
      </DSButton>
      <DSButton variant="ghost" onClick={() => {
        const id = loading('Processing your request...', { title: 'Loading' });
        setTimeout(() => {
          DSToast.close(id);
          success('Request processed!', { title: 'Complete' });
        }, 2000);
      }}>
        <DSIcon icon={Icons.Loading} size={14} /> Show Loading
      </DSButton>
      <DSButton onClick={() => addToast({
        content: 'Custom toast with action button',
        title: 'Custom',
        type: 'info',
        action: { label: 'View Details', onClick: () => alert('Action clicked!') },
        duration: 0,
      })}>
        <DSIcon icon={Icons.Setting} size={14} /> Custom with Action
      </DSButton>
    </div>
  );
};

export const Playground: Story = {
  render: () => (
    <>
      <DSToastContainer placement="topRight" maxCount={5} />
      <ToastDemo />
    </>
  ),
};

export const AllTypes: Story = {
  render: () => {
    const [mounted, setMounted] = useState(false);
    const { success, error, warning, info, loading } = useDSToast();

    // Auto-show all types on mount for demo
    React.useEffect(() => {
      if (!mounted) return;
      success('Your changes have been saved', { title: 'Saved' });
      setTimeout(() => error('Failed to connect to server', { title: 'Connection Error', duration: 0 }), 300);
      setTimeout(() => warning('Your session expires in 5 minutes', { title: 'Session Warning' }), 600);
      setTimeout(() => info('New feature: Dark mode is now available', { title: 'Announcement' }), 900);
      setTimeout(() => loading('Syncing data...', { title: 'Syncing' }), 1200);
    }, [mounted]);

    return (
      <>
        <DSToastContainer placement="topRight" maxCount={10} />
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <h4 style={{ color: 'var(--slate-300)', marginBottom: '8px' }}>All toast types will appear automatically</h4>
          <DSButton variant="ghost" onClick={() => setMounted(!mounted)}>
            {mounted ? 'Hide' : 'Show'} All Types
          </DSButton>
        </div>
      </>
    );
  },
};

export const WithAction: Story = {
  render: () => {
    const { addToast } = useDSToast();

    return (
      <>
        <DSToastContainer placement="topRight" />
        <DSButton
          variant="primary"
          onClick={() => addToast({
            content: 'A new version of the application is available.',
            title: 'Update Available',
            type: 'info',
            action: {
              label: 'Refresh Now',
              variant: 'primary',
              onClick: () => { alert('Refreshing...'); window.location.reload(); },
            },
            duration: 0,
          })}
        >
          <DSIcon icon={Icons.Refresh} size={14} /> Show Update Toast
        </DSButton>
      </>
    );
  },
};

export const PersistentError: Story = {
  render: () => {
    const { error } = useDSToast();

    return (
      <>
        <DSToastContainer placement="topRight" />
        <DSButton
          variant="danger"
          onClick={() => error(
            'Unable to save changes. The server returned an unexpected error. Please check your connection and try again.',
            { title: 'Save Failed', duration: 0 }
          )}
        >
          <DSIcon icon={Icons.CloseCircle} size={14} /> Show Persistent Error
        </DSButton>
      </>
    );
  },
};

export const Placements: Story = {
  render: () => {
    const placements = ['topLeft', 'topRight', 'bottomLeft', 'bottomRight', 'top', 'bottom'] as const;

    return (
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '16px' }}>
        {placements.map((placement) => {
          const { addToast } = useDSToast();
          return (
            <div key={placement} style={{ border: '1px solid var(--alpha-07)', borderRadius: 'var(--radius-md)', padding: '16px' }}>
              <h4 style={{ color: 'var(--slate-300)', marginBottom: '12px', textTransform: 'capitalize' }}>{placement}</h4>
              <DSToastContainer placement={placement} maxCount={3} />
              <DSButton
                size="small"
                block
                onClick={() => addToast({
                  content: `Toast at ${placement}`,
                  type: 'info',
                  title: 'Test Toast',
                })}
              >
                Show Toast
              </DSButton>
            </div>
          );
        })}
      </div>
    );
  },
};

// AntD Message demo
export const AntDMessage: Story = {
  render: () => {
    const { message, contextHolder, success, error, warning, info, loading } = useDSMessage();

    return (
      <>
        {contextHolder}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', maxWidth: '500px' }}>
          <DSButton variant="primary" onClick={() => success('Message sent successfully!')}>
            <DSIcon icon={Icons.CheckCircle} size={14} /> Success
          </DSButton>
          <DSButton variant="danger" onClick={() => error('Failed to send message')}>
            <DSIcon icon={Icons.CloseCircle} size={14} /> Error
          </DSButton>
          <DSButton variant="warning" onClick={() => warning('Please check your input')}>
            <DSIcon icon={Icons.Warning} size={14} /> Warning
          </DSButton>
          <DSButton variant="secondary" onClick={() => info('Information updated')}>
            <DSIcon icon={Icons.InfoCircle} size={14} /> Info
          </DSButton>
          <DSButton variant="ghost" onClick={() => {
            const hide = loading('Processing...', 0);
            setTimeout(hide, 2000);
          }}>
            <DSIcon icon={Icons.Loading} size={14} /> Loading
          </DSButton>
        </div>
      </>
    );
  },
};

// AntD Notification demo
export const AntDNotification: Story = {
  render: () => {
    const { notification, contextHolder, success, error, warning, info, open } = useDSNotification();

    return (
      <>
        {contextHolder}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', maxWidth: '500px' }}>
          <DSButton variant="primary" onClick={() => success({ title: 'Success', description: 'Your report has been generated', duration: 5 })}>
            <DSIcon icon={Icons.CheckCircle} size={14} /> Success
          </DSButton>
          <DSButton variant="danger" onClick={() => error({ title: 'Error', description: 'Failed to generate report. Please try again.', duration: 0 })}>
            <DSIcon icon={Icons.CloseCircle} size={14} /> Error
          </DSButton>
          <DSButton variant="warning" onClick={() => warning({ title: 'Warning', description: 'Report generation taking longer than expected', duration: 5 })}>
            <DSIcon icon={Icons.Warning} size={14} /> Warning
          </DSButton>
          <DSButton variant="secondary" onClick={() => info({ title: 'Info', description: 'New report template available', duration: 5 })}>
            <DSIcon icon={Icons.InfoCircle} size={14} /> Info
          </DSButton>
          <DSButton onClick={() => open({
            title: 'Custom Notification',
            description: 'This is a custom notification with an action',
            type: 'info',
            action: () => alert('Action clicked!'),
            duration: 0,
          })}>
            <DSIcon icon={Icons.Setting} size={14} /> Custom with Action
          </DSButton>
        </div>
      </>
    );
  },
};

import React from 'react';