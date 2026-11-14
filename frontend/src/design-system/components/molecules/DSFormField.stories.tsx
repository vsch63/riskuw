/**
 * DSFormField Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { Form } from 'antd';
import { DSFormField, DSFormFieldGroup } from './DSFormField';
import { DSButton } from '../atoms/DSButton';
import { DSIcon, Icons } from '../atoms/DSIcon';

const meta: Meta<typeof DSFormField> = {
  title: 'Molecules/DSFormField',
  component: DSFormField,
  parameters: {
    layout: 'padded',
  },
  tags: ['autodocs'],
  decorators: [
    (Story) => (
      <Form layout="vertical">
        <Story />
      </Form>
    ),
  ],
  argTypes: {
    type: {
      control: 'select',
      options: ['text', 'number', 'select', 'date', 'textarea', 'switch', 'checkbox', 'radio'],
      description: 'Input type',
    },
    status: {
      control: 'select',
      options: [undefined, 'error', 'warning', 'success'],
      description: 'Validation status',
    },
    layout: {
      control: 'select',
      options: ['vertical', 'horizontal'],
      description: 'Form layout',
    },
    required: {
      control: 'boolean',
      description: 'Required field',
    },
    disabled: {
      control: 'boolean',
      description: 'Disabled field',
    },
  },
};

export default meta;
type Story = StoryObj<typeof DSFormField>;

export const Default: Story = {
  args: {
    label: 'Email Address',
    placeholder: 'Enter your email',
    name: 'email',
  },
};

export const Required: Story = {
  args: {
    label: 'Full Name',
    placeholder: 'Enter your name',
    name: 'name',
    required: true,
  },
};

export const WithHelp: Story = {
  args: {
    label: 'Password',
    type: 'text',
    placeholder: 'Enter password',
    name: 'password',
    help: 'Must be at least 8 characters with one number and one special character',
    inputProps: { type: 'password' },
  },
};

export const Error: Story = {
  args: {
    label: 'Email',
    placeholder: 'Enter email',
    name: 'emailError',
    status: 'error',
    error: 'Please enter a valid email address',
  },
};

export const Warning: Story = {
  args: {
    label: 'Storage Used',
    placeholder: 'Enter value',
    name: 'storage',
    status: 'warning',
    warning: 'You are using 90% of your storage quota',
  },
};

export const Select: Story = {
  args: {
    label: 'Country',
    type: 'select',
    name: 'country',
    placeholder: 'Select a country',
    options: [
      { value: 'us', label: 'United States' },
      { value: 'ca', label: 'Canada' },
      { value: 'uk', label: 'United Kingdom' },
      { value: 'au', label: 'Australia' },
      { value: 'de', label: 'Germany' },
    ],
  },
};

export const SelectMultiple: Story = {
  args: {
    label: 'Tags',
    type: 'select',
    name: 'tags',
    placeholder: 'Select tags',
    inputProps: { mode: 'multiple', maxTagCount: 3 },
    options: [
      { value: 'urgent', label: 'Urgent' },
      { value: 'review', label: 'Needs Review' },
      { value: 'approved', label: 'Approved' },
      { value: 'pending', label: 'Pending' },
      { value: 'archived', label: 'Archived' },
    ],
  },
};

export const DatePicker: Story = {
  args: {
    label: 'Effective Date',
    type: 'date',
    name: 'effectiveDate',
    placeholder: 'Select date',
  },
};

export const DateRange: Story = {
  args: {
    label: 'Date Range',
    type: 'date',
    name: 'dateRange',
    placeholder: 'Select date range',
    inputProps: { picker: 'range', showTime: true },
  },
};

export const TextArea: Story = {
  args: {
    label: 'Description',
    type: 'textarea',
    name: 'description',
    placeholder: 'Enter description...',
    inputProps: { rows: 4, maxLength: 500, showCount: true },
  },
};

export const NumberInput: Story = {
  args: {
    label: 'Coverage Amount',
    type: 'number',
    name: 'coverage',
    placeholder: 'Enter amount',
    inputProps: { min: 0, max: 1000000, step: 1000, prefix: '$' },
  },
};

export const Switch: Story = {
  args: {
    label: 'Enable Notifications',
    type: 'switch',
    name: 'notifications',
  },
};

export const Checkbox: Story = {
  args: {
    label: 'I agree to the terms and conditions',
    type: 'checkbox',
    name: 'terms',
  },
};

export const Radio: Story = {
  args: {
    label: 'Risk Level',
    type: 'radio',
    name: 'riskLevel',
    radioOptions: [
      { value: 'low', label: 'Low Risk' },
      { value: 'medium', label: 'Medium Risk' },
      { value: 'high', label: 'High Risk' },
    ],
  },
};

export const RadioButtons: Story = {
  args: {
    label: 'Plan Type',
    type: 'radio',
    name: 'planType',
    radioOptions: [
      { value: 'basic', label: 'Basic' },
      { value: 'pro', label: 'Professional' },
      { value: 'enterprise', label: 'Enterprise' },
    ],
    radioButtonGroup: true,
  },
};

export const HorizontalLayout: Story = {
  decorators: [
    (Story) => (
      <Form layout="horizontal" labelCol={{ span: 6 }} wrapperCol={{ span: 18 }}>
        <Story />
      </Form>
    ),
  ],
  render: () => (
    <div style={{ width: '600px' }}>
      <DSFormField label="First Name" name="firstName" placeholder="John" required />
      <DSFormField label="Last Name" name="lastName" placeholder="Doe" required />
      <DSFormField label="Email" name="email" type="text" placeholder="john@example.com" />
      <DSFormField label="Phone" name="phone" type="text" placeholder="+1 (555) 000-0000" />
    </div>
  ),
};

export const WithLabelTooltip: Story = {
  args: {
    label: 'Deductible',
    name: 'deductible',
    placeholder: 'Enter amount',
    labelTooltip: 'The amount you pay before insurance coverage begins',
  },
};

export const FormFieldGroup: Story = {
  render: () => (
    <Form>
      <DSFormFieldGroup label="Personal Information" help="Basic details for your profile">
        <DSFormField name="firstName" label="First Name" placeholder="John" required />
        <DSFormField name="lastName" label="Last Name" placeholder="Doe" required />
        <DSFormField name="email" label="Email" type="text" placeholder="john@example.com" />
      </DSFormFieldGroup>

      <DSFormFieldGroup label="Address" style={{ marginTop: '24px' }}>
        <DSFormField name="street" label="Street Address" placeholder="123 Main St" />
        <DSFormField name="city" label="City" placeholder="New York" />
        <DSFormField name="zip" label="ZIP Code" placeholder="10001" inputProps={{ style: { width: '150px' } }} />
      </DSFormFieldGroup>
    </Form>
  ),
};

export const CompleteForm: Story = {
  render: () => (
    <Form
      onFinish={(values) => console.log('Form submitted:', values)}
      style={{ width: '500px', maxWidth: '100%' }}
    >
      <DSFormField name="username" label="Username" placeholder="Choose a username" required help="Letters, numbers, and underscores only" />
      <DSFormField name="email" label="Email" type="text" placeholder="you@example.com" required />
      <DSFormField name="password" label="Password" inputProps={{ type: 'password' }} placeholder="Create a password" required help="At least 8 characters" />
      <DSFormField name="plan" label="Plan" type="select" placeholder="Select a plan" options={[
        { value: 'free', label: 'Free' },
        { value: 'pro', label: 'Pro - $29/mo' },
        { value: 'team', label: 'Team - $99/mo' },
      ]} />
      <DSFormField name="notifications" label="Email Notifications" type="switch" />
      <DSFormField name="bio" label="Bio" type="textarea" placeholder="Tell us about yourself" inputProps={{ rows: 3 }} />

      <div style={{ marginTop: '24px', display: 'flex', gap: '12px', justifyContent: 'flex-end' }}>
        <DSButton variant="ghost" htmlType="button">Cancel</DSButton>
        <DSButton variant="primary" htmlType="submit">Create Account</DSButton>
      </div>
    </Form>
  ),
};