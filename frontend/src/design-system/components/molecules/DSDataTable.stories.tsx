/**
 * DSDataTable Stories
 */

import type { Meta, StoryObj } from '@storybook/react';
import { useState } from 'react';
import { DSDataTable, DSColumn } from './DSDataTable';
import { DSButton } from '../atoms/DSButton';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { DSTag } from '../atoms/DSTag';

interface User {
  id: string;
  name: string;
  email: string;
  role: string;
  status: 'active' | 'inactive' | 'pending';
  lastLogin: string;
  policies: number;
}

const mockUsers: User[] = [
  { id: '1', name: 'John Smith', email: 'john@acme.com', role: 'Admin', status: 'active', lastLogin: '2024-01-15 10:30', policies: 12 },
  { id: '2', name: 'Sarah Johnson', email: 'sarah@acme.com', role: 'Underwriter', status: 'active', lastLogin: '2024-01-15 09:15', policies: 8 },
  { id: '3', name: 'Michael Brown', email: 'michael@acme.com', role: 'Analyst', status: 'pending', lastLogin: '2024-01-14 16:45', policies: 3 },
  { id: '4', name: 'Emily Davis', email: 'emily@acme.com', role: 'Admin', status: 'inactive', lastLogin: '2024-01-10 11:20', policies: 0 },
  { id: '5', name: 'David Wilson', email: 'david@acme.com', role: 'Underwriter', status: 'active', lastLogin: '2024-01-15 08:00', policies: 15 },
  { id: '6', name: 'Lisa Anderson', email: 'lisa@acme.com', role: 'Analyst', status: 'active', lastLogin: '2024-01-15 10:00', policies: 5 },
  { id: '7', name: 'James Taylor', email: 'james@acme.com', role: 'Viewer', status: 'pending', lastLogin: '2024-01-13 14:30', policies: 1 },
  { id: '8', name: 'Jennifer Martinez', email: 'jennifer@acme.com', role: 'Underwriter', status: 'active', lastLogin: '2024-01-15 07:45', policies: 11 },
  { id: '9', name: 'Robert Garcia', email: 'robert@acme.com', role: 'Admin', status: 'active', lastLogin: '2024-01-15 09:30', policies: 20 },
  { id: '10', name: 'Amanda Rodriguez', email: 'amanda@acme.com', role: 'Analyst', status: 'inactive', lastLogin: '2024-01-09 12:00', policies: 2 },
];

const columns: DSColumn<User>[] = [
  { key: 'name', dataIndex: 'name', title: 'Name', width: 180, sorter: true, render: (_, record) => <strong>{record.name}</strong> },
  { key: 'email', dataIndex: 'email', title: 'Email', width: 220, sorter: true },
  {
    key: 'role',
    dataIndex: 'role',
    title: 'Role',
    width: 140,
    sorter: true,
    filters: [
      { text: 'Admin', value: 'Admin' },
      { text: 'Underwriter', value: 'Underwriter' },
      { text: 'Analyst', value: 'Analyst' },
      { text: 'Viewer', value: 'Viewer' },
    ],
    onFilter: (value, record) => record.role === value,
  },
  {
    key: 'status',
    dataIndex: 'status',
    title: 'Status',
    width: 120,
    sorter: true,
    render: (status) => {
      const colors = { active: 'success', inactive: 'default', pending: 'warning' };
      return <DSTag color={colors[status] as any}>{status}</DSTag>;
    },
    filters: [
      { text: 'Active', value: 'active' },
      { text: 'Inactive', value: 'inactive' },
      { text: 'Pending', value: 'pending' },
    ],
    onFilter: (value, record) => record.status === value,
  },
  { key: 'lastLogin', dataIndex: 'lastLogin', title: 'Last Login', width: 160, sorter: true },
  { key: 'policies', dataIndex: 'policies', title: 'Policies', width: 100, sorter: true, align: 'right' },
  {
    key: 'actions',
    title: 'Actions',
    width: 120,
    fixed: 'right',
    render: (_, record) => (
      <DSButton size="small" variant="ghost" icon={<DSIcon icon={Icons.Edit} size={14} />}>Edit</DSButton>
    ),
  },
];

const meta: Meta<typeof DSDataTable> = {
  title: 'Molecules/DSDataTable',
  component: DSDataTable,
  parameters: {
    layout: 'padded',
  },
  tags: ['autodocs'],
  argTypes: {
    size: { control: 'select', options: ['small', 'middle', 'large'] },
    striped: { control: 'boolean' },
    bordered: { control: 'boolean' },
    hoverable: { control: 'boolean' },
    showSearch: { control: 'boolean' },
    showRefresh: { control: 'boolean' },
    loading: { control: 'boolean' },
  },
};

export default meta;
type Story = StoryObj<typeof DSDataTable>;

export const Default: Story = {
  args: {
    columns,
    dataSource: mockUsers,
    rowKey: 'id',
    title: 'User Management',
    subtitle: 'Manage user accounts and permissions',
    showSearch: true,
    showRefresh: true,
    onRefresh: () => console.log('Refresh clicked'),
  },
};

export const WithSelection: Story = {
  args: {
    columns,
    dataSource: mockUsers,
    rowKey: 'id',
    rowSelection: {
      selectedRowKeys: [],
      onChange: (keys) => console.log('Selected:', keys),
    },
    title: 'Select Users',
    showSearch: true,
  },
};

export const Loading: Story = {
  args: {
    columns,
    dataSource: mockUsers,
    rowKey: 'id',
    loading: true,
    title: 'Loading Data',
  },
};

export const Empty: Story = {
  args: {
    columns,
    dataSource: [],
    rowKey: 'id',
    title: 'No Users',
    emptyText: 'No users found matching your criteria',
  },
};

export const WithToolbar: Story = {
  args: {
    columns,
    dataSource: mockUsers,
    rowKey: 'id',
    title: 'User Management',
    toolbar: (
      <>
        <DSButton size="small" variant="primary" icon={<DSIcon icon={Icons.Plus} size={14} />}>
          Add User
        </DSButton>
        <DSButton size="small" variant="secondary">Export</DSButton>
      </>
    ),
    showSearch: true,
    showRefresh: true,
  },
};

export const SmallSize: Story = {
  args: {
    columns,
    dataSource: mockUsers,
    rowKey: 'id',
    size: 'small',
    title: 'Compact Table (small)',
  },
};

export const MiddleSize: Story = {
  args: {
    columns,
    dataSource: mockUsers,
    rowKey: 'id',
    size: 'middle',
    title: 'Standard Table (middle)',
  },
};

export const LargeSize: Story = {
  args: {
    columns,
    dataSource: mockUsers,
    rowKey: 'id',
    size: 'large',
    title: 'Comfortable Table (large)',
  },
};

export const WithRowClick: Story = {
  render: () => (
    <DSDataTable
      columns={columns}
      dataSource={mockUsers}
      rowKey="id"
      title={'Clickable Rows'}
      subtitle={'Click any row to view details'}
      onRowClick={(record) => alert(`Clicked: ${record.name} (${record.email})`)}
      showSearch
      showRefresh
    />
  ),
};

export const WithExpandableRows: Story = {
  args: {
    columns: columns.filter((c) => c.key !== 'actions'),
    dataSource: mockUsers,
    rowKey: 'id',
    title: 'Expandable Rows',
    expandedRowRender: (record) => (
      <div style={{ padding: '16px', background: 'var(--alpha-03)', borderRadius: 'var(--radius-sm)', margin: '8px' }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '16px' }}>
          <div>
            <strong>User ID:</strong> {record.id}
          </div>
          <div>
            <strong>Email:</strong> {record.email}
          </div>
          <div>
            <strong>Role:</strong> {record.role}
          </div>
          <div>
            <strong>Status:</strong> <DSTag color={record.status === 'active' ? 'success' : record.status === 'pending' ? 'warning' : 'default'}>{record.status}</DSTag>
          </div>
          <div>
            <strong>Policies Managed:</strong> {record.policies}
          </div>
          <div>
            <strong>Last Login:</strong> {record.lastLogin}
          </div>
        </div>
        <div style={{ marginTop: '16px', display: 'flex', gap: '8px' }}>
          <DSButton size="small" variant="primary">View Details</DSButton>
          <DSButton size="small" variant="secondary">Edit Permissions</DSButton>
        </div>
      </div>
    ),
    showSearch: true,
  },
};

export const WithScroll: Story = {
  render: () => (
    <div style={{ height: 400 }}>
      <DSDataTable
        columns={columns}
        dataSource={mockUsers}
        rowKey="id"
        title={'Scrollable Table'}
        subtitle={'Fixed height with vertical scroll'}
        scroll={{ y: 350 }}
        showSearch
        showRefresh
      />
    </div>
  ),
};

export const ServerSidePagination: Story = {
  render: () => {
    const [data, setData] = useState(mockUsers);
    const [page, setPage] = useState(1);
    const [pageSize, setPageSize] = useState(5);
    const [total, setTotal] = useState(mockUsers.length);
    const [loading, setLoading] = useState(false);

    const handleTableChange = (pagination: any) => {
      setPage(pagination.current);
      setPageSize(pagination.pageSize);
      setLoading(true);
      setTimeout(() => {
        setLoading(false);
      }, 500);
    };

    return (
      <DSDataTable
        columns={columns}
        dataSource={data}
        rowKey="id"
        title={'Server-Side Pagination'}
        subtitle={'Simulated server pagination (5 per page)'}
        pagination={{ current: page, pageSize, total, showSizeChanger: true, pageSizeOptions: ['5', '10', '20'] }}
        onChange={handleTableChange}
        loading={loading}
        showSearch
        showRefresh
      />
    );
  },
};