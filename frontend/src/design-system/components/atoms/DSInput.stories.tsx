/**
 * DSInput Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { DSInput, DSTextArea, DSInputNumber } from './DSInput';

const meta: Meta<typeof DSInput> = {
  title: 'Atoms/DSInput',
  component: DSInput,
  parameters: {
    layout: 'centered',
  },
  tags: ['autodocs'],
  argTypes: {
    status: {
      control: 'select',
      options: [undefined, 'error', 'warning', 'success'],
      description: 'Validation status',
    },
    size: {
      control: 'select',
      options: ['small', 'middle', 'large'],
      description: 'Input size',
    },
    disabled: {
      control: 'boolean',
      description: 'Disable input',
    },
    allowClear: {
      control: 'boolean',
      description: 'Show clear button',
    },
  },
};

export default meta;
type Story = StoryObj<typeof DSInput>;

export const Default: Story = {
  args: {
    placeholder: 'Enter text...',
  },
};

export const WithPrefix: Story = {
  args: {
    placeholder: 'Amount',
    prefix: '$',
  },
};

export const WithSuffix: Story = {
  args: {
    placeholder: 'Enter value',
    suffix: 'kg',
  },
};

export const Error: Story = {
  args: {
    placeholder: 'This field has an error',
    status: 'error',
  },
};

export const Warning: Story = {
  args: {
    placeholder: 'This field has a warning',
    status: 'warning',
  },
};

export const Success: Story = {
  args: {
    placeholder: 'Valid input',
    status: 'success',
  },
};

export const Disabled: Story = {
  args: {
    placeholder: 'Disabled input',
    disabled: true,
  },
};

export const AllSizes: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', width: '300px' }}>
      <DSInput size="small" placeholder="Small" />
      <DSInput size="middle" placeholder="Middle" />
      <DSInput size="large" placeholder="Large" />
    </div>
  ),
};

export const AllStatuses: Story = {
  render: () => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', width: '300px' }}>
      <DSInput placeholder="Default" />
      <DSInput placeholder="Error" status="error" />
      <DSInput placeholder="Warning" status="warning" />
      <DSInput placeholder="Success" status="success" />
    </div>
  ),
};

// DSTextArea Stories
export const TextArea: Story = {
  render: () => (
    <DSTextArea
      placeholder="Enter description..."
      rows={4}
      style={{ width: '400px' }}
    />
  ),
};

export const TextAreaWithCount: Story = {
  render: () => (
    <DSTextArea
      placeholder="Max 200 characters"
      rows={3}
      maxLength={200}
      showCount
      style={{ width: '400px' }}
    />
  ),
};

// DSInputNumber Stories
export const InputNumber: Story = {
  render: () => (
    <DSInputNumber
      placeholder="Enter number"
      min={0}
      max={100}
      step={1}
      style={{ width: '200px' }}
    />
  ),
};

export const InputNumberWithPrecision: Story = {
  render: () => (
    <DSInputNumber
      placeholder="Decimal"
      precision={2}
      step={0.01}
      style={{ width: '200px' }}
    />
  ),
};

export const InputNumberWithFormatter: Story = {
  render: () => (
    <DSInputNumber
      placeholder="Currency"
      prefix="$"
      min={0}
      precision={2}
      step={0.01}
      style={{ width: '200px' }}
    />
  ),
};