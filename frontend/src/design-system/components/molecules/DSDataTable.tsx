/**
 * Design System — DSDataTable Molecule
 * Wrapper around AntD Table with density, row hover, sort/filter icons,
 * empty state, skeleton loading, pagination.
 */

import React from 'react';
import { Table, TableProps, PaginationProps, Button, Space, Input, Select, Tag } from 'antd';
import { SearchOutlined, FilterOutlined, ReloadOutlined, DownOutlined, UpOutlined } from '@ant-design/icons';
import { cn } from '../../utils/cn';
import { DSSkeleton } from '../atoms/DSSkeleton';
import { ForwardRefExoticComponent, RefAttributes } from 'react';

export interface DSColumn<T = any> {
  /** Column key (required) */
  key: string;
  /** Data index */
  dataIndex?: string | (string | number)[];
  /** Title */
  title?: React.ReactNode;
  /** Width */
  width?: number | string;
  /** Fixed position */
  fixed?: 'left' | 'right';
  /** Render function */
  render?: (value: any, record: T, index: number) => React.ReactNode;
  /** Sortable */
  sorter?: boolean | ((a: T, b: T) => number);
  /** Sort directions */
  sortDirections?: ('ascend' | 'descend')[];
  /** Default sort order */
  defaultSortOrder?: 'ascend' | 'descend';
  /** Filterable */
  filters?: Array<{ text: React.ReactNode; value: any; children?: any }>;
  /** Filter mode */
  filterMode?: 'menu' | 'tree';
  /** Filter multiple */
  filterMultiple?: boolean;
  /** Filter search */
  filterSearch?: boolean;
  /** Ellipsis */
  ellipsis?: boolean | { showTitle?: boolean; rows?: number; expandable?: boolean; suffix?: string };
  /** Align */
  align?: 'left' | 'center' | 'right';
  /** ClassName for cells */
  className?: string;
  /** ClassName for header cell */
  headerClassName?: string;
}

export interface DSDataTableProps<T = any> extends Omit<TableProps<T>, 'columns' | 'dataSource' | 'pagination' | 'loading' | 'rowKey' | 'onChange'> {
  /** Columns */
  columns: DSColumn<T>[];
  /** Data source */
  dataSource: T[];
  /** Row key */
  rowKey: string | ((record: T) => string);
  /** Loading state */
  loading?: boolean;
  /** Loading variant */
  loadingVariant?: 'table' | 'list' | 'card';
  /** Pagination */
  pagination?: false | PaginationProps;
  /** Default page size */
  defaultPageSize?: number;
  /** Show page size changer */
  showPageSizeChanger?: boolean;
  /** Page size options */
  pageSizeOptions?: number[];
  /** Row selection */
  rowSelection?: TableProps<T>['rowSelection'];
  /** Expandable rows */
  expandedRowRender?: TableProps<T>['expandedRowRender'];
  /** Default expanded row keys */
  defaultExpandedRowKeys?: React.Key[];
  /** Expanded row keys */
  expandedRowKeys?: React.Key[];
  /** On expand change */
  onExpandedRowsChange?: (expandedKeys: React.Key[]) => void;
  /** On row click */
  onRowClick?: (record: T, index: number, event: React.MouseEvent<HTMLElement>) => void;
  /** On row double click */
  onRowDoubleClick?: (record: T, index: number, event: React.MouseEvent<HTMLElement>) => void;
  /** Row class name */
  rowClassName?: (record: T, index: number) => string;
  /** Striped rows */
  striped?: boolean;
  /** Bordered */
  bordered?: boolean;
  /** Hoverable */
  hoverable?: boolean;
  /** Size */
  size?: 'small' | 'middle' | 'large';
  /** Show header */
  showHeader?: boolean;
  /** Footer */
  footer?: (data: T[]) => React.ReactNode;
  /** Empty text */
  emptyText?: React.ReactNode;
  /** Empty image */
  emptyImage?: React.ReactNode;
  /** Toolbar */
  toolbar?: React.ReactNode;
  /** Title */
  title?: React.ReactNode;
  /** Subtitle */
  subtitle?: React.ReactNode;
  /** Search placeholder */
  searchPlaceholder?: string;
  /** Search value */
  searchValue?: string;
  /** On search change */
  onSearchChange?: (value: string) => void;
  /** Show search */
  showSearch?: boolean;
  /** Show refresh */
  showRefresh?: boolean;
  /** On refresh */
  onRefresh?: () => void;
  /** Refresh loading */
  refreshLoading?: boolean;
  /** Custom className */
  className?: string;
  /** Custom style */
  style?: React.CSSProperties;
  /** Scroll */
  scroll?: { x?: number | string; y?: number | string };
  /** Locale */
  locale?: TableProps<T>['locale'];
}

const defaultPageSizeOptions = ['10', '20', '50', '100'];

const DSDataTable = ((
  {
    columns,
    dataSource,
    rowKey,
    loading = false,
    loadingVariant = 'table',
    pagination = {},
    defaultPageSize = 20,
    showPageSizeChanger = true,
    pageSizeOptions = defaultPageSizeOptions,
    rowSelection,
    expandedRowRender,
    defaultExpandedRowKeys,
    expandedRowKeys,
    onExpandedRowsChange,
    onRowClick,
    onRowDoubleClick,
    rowClassName,
    striped = true,
    bordered = false,
    hoverable = true,
    size = 'small',
    showHeader = true,
    footer,
    emptyText,
    emptyImage,
    toolbar,
    title,
    subtitle,
    searchPlaceholder = 'Search…',
    searchValue,
    onSearchChange,
    showSearch = false,
    showRefresh = false,
    onRefresh,
    refreshLoading = false,
    className,
    style,
    scroll,
    locale,
    ...restProps
  }: DSDataTableProps,
  ref: React.Ref<any>,
) => {
  const [internalSearchValue, setInternalSearchValue] = React.useState(searchValue || '');
  const [internalPagination, setInternalPagination] = React.useState({
    current: 1,
    pageSize: defaultPageSize,
    ...(typeof pagination === 'object' ? pagination : {}),
  });

  const mergedSearchValue = searchValue ?? internalSearchValue;
  const handleSearchChange = (value: string) => {
    if (onSearchChange) {
      onSearchChange(value);
    } else {
      setInternalSearchValue(value);
    }
    setInternalPagination((prev) => ({ ...prev, current: 1 }));
  };

  const handleTableChange = (pagination: any, filters: any, sorter: any, extra: any) => {
    setInternalPagination(pagination);
    // Could emit events for filters/sorter if needed
  };

  const handleRefresh = () => {
    if (onRefresh) onRefresh();
  };

  // Filter data locally if searchValue provided and no server-side search
  const filteredData = React.useMemo(() => {
    if (!mergedSearchValue) return dataSource;
    const q = mergedSearchValue.toLowerCase();
    return dataSource.filter((record: any) => {
      return columns.some((col) => {
        if (!col.dataIndex) return false;
        const value = col.dataIndex.split('.').reduce((obj: any, key: string) => obj?.[key], record);
        return String(value ?? '').toLowerCase().includes(q);
      });
    });
  }, [dataSource, mergedSearchValue, columns]);

  const renderEmpty = () => (
    <div style={{ textAlign: 'center', padding: '48px 24px', color: 'var(--slate-500)' }}>
      {emptyImage}
      <div style={{ fontSize: '14px', marginTop: '12px', color: 'var(--slate-400)' }}>
        {emptyText || 'No data available'}
      </div>
    </div>
  );

  const renderLoading = () => <DSSkeleton variant={loadingVariant} />;

  // Toolbar with search and refresh
  const renderToolbar = () => {
    if (!toolbar && !title && !showSearch && !showRefresh) return null;

    return (
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          marginBottom: '16px',
          gap: '16px',
          flexWrap: 'wrap',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flex: 1, minWidth: 0 }}>
          {(title || subtitle) && (
            <div style={{ minWidth: 0 }}>
              {title && (
                <div
                  style={{
                    fontSize: '16px',
                    fontWeight: 600,
                    color: 'var(--slate-200)',
                    fontFamily: 'var(--font-display)',
                    letterSpacing: '-0.02em',
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                >
                  {title}
                </div>
              )}
              {subtitle && (
                <div
                  style={{
                    fontSize: '12px',
                    color: 'var(--slate-400)',
                    fontFamily: 'var(--font-body)',
                    marginTop: '2px',
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                >
                  {subtitle}
                </div>
              )}
            </div>
          )}
          {showSearch && (
            <Input
              prefix={<SearchOutlined style={{ color: 'var(--slate-500)' }} />}
              placeholder={searchPlaceholder}
              value={mergedSearchValue}
              onChange={(e) => handleSearchChange(e.target.value)}
              style={{ width: '280px', maxWidth: '100%' }}
              allowClear
              size={size}
            />
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          {toolbar}
          {showRefresh && (
            <Button
              icon={<ReloadOutlined />}
              onClick={handleRefresh}
              loading={refreshLoading}
              size={size}
              style={{ borderColor: 'rgba(0,212,170,0.25)', color: 'var(--teal-500)' }}
            >
              Refresh
            </Button>
          )}
        </div>
      </div>
    );
  };

  // Process columns to add default styles
  const processedColumns = React.useMemo(() => {
    return columns.map((col) => ({
      ...col,
      className: cn(col.className),
      headerClassName: cn(col.headerClassName, 'ds-table-header-cell'),
      onCell: (record: T, index: number) => ({
        onClick: (e: React.MouseEvent<HTMLElement>) => onRowClick?.(record, index, e),
        onDoubleClick: (e: React.MouseEvent<HTMLElement>) => onRowDoubleClick?.(record, index, e),
        ...col.onCell,
      }),
    }));
  }, [columns, onRowClick, onRowDoubleClick]);

  const tableStyle: React.CSSProperties = {
    ...style,
  };

  return (
    <div ref={ref} className={cn('ds-data-table', className)} style={tableStyle}>
      {renderToolbar()}

      <div style={{ borderRadius: 'var(--radius-md)', overflow: 'hidden', background: 'var(--alpha-02)', border: bordered ? '1px solid var(--alpha-07)' : 'none' }}>
        <Table
          columns={processedColumns}
          dataSource={filteredData}
          rowKey={rowKey}
          loading={loading}
          pagination={pagination === false ? false : { ...internalPagination, showSizeChanger: showPageSizeChanger, pageSizeOptions: pageSizeOptions.map((s) => String(s)), showTotal: (total: number) => `Showing ${(internalPagination.current - 1) * internalPagination.pageSize + 1}-${Math.min(internalPagination.current * internalPagination.pageSize, total)} of ${total}` }}
          rowSelection={rowSelection}
          expandedRowRender={expandedRowRender}
          defaultExpandedRowKeys={defaultExpandedRowKeys}
          expandedRowKeys={expandedRowKeys}
          onExpandedRowsChange={onExpandedRowsChange}
          onChange={handleTableChange}
          rowClassName={rowClassName}
          striped={striped}
          bordered={false} // We handle border on wrapper
          hoverable={hoverable}
          size={size}
          showHeader={showHeader}
          footer={footer}
          locale={{
            emptyText: '',
            filterTitle: 'Filter',
            filterConfirm: 'OK',
            filterReset: 'Reset',
            filterEmptyText: 'No filters',
            filterCheckall: 'Select all',
            filterSearchPlaceholder: 'Search in filter',
            selectAll: 'Select all',
            selectInvert: 'Invert selection',
            selectNone: 'Clear all',
            selectionAll: 'Select all',
            sortTitle: 'Sort',
            expand: 'Expand row',
            collapse: 'Collapse row',
            triggerDesc: 'Click to sort descending',
            triggerAsc: 'Click to sort ascending',
            cancelSort: 'Cancel sorting',
            ...locale,
          }}
          scroll={scroll}
          {...restProps}
        />
      </div>
    </div>
  );
}) as ForwardRefExoticComponent<DSDataTableProps & RefAttributes<any>>;

DSDataTable.displayName = 'DSDataTable';

export { DSDataTable, type DSColumn, type DSDataTableProps };