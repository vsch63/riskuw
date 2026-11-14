/**
 * Design System — AppLayout Layout
 * Main application shell: collapsible sidebar, top bar, content area.
 */

import React from 'react';
import { Layout, Menu, Button, Tooltip, Drawer } from 'antd';
import { MenuFoldOutlined, MenuUnfoldOutlined } from '@ant-design/icons';
import { cn } from '../../utils/cn';
import { DSIcon, Icons } from '../atoms/DSIcon';
import { DSAvatar } from '../atoms/DSAvatar';
import { DSButton } from '../atoms/DSButton';
import { DSThemeToggle } from '../organisms/DSThemeToggle';
import { DSNotificationCenter } from '../organisms/DSNotificationCenter';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { useTheme } from '../../hooks/useTheme';

const { Sider, Header, Content } = Layout;

export interface AppLayoutMenuItem {
  key: string;
  label: React.ReactNode;
  icon?: React.ReactNode;
  path?: string;
  children?: AppLayoutMenuItem[];
  badge?: number | string;
  disabled?: boolean;
  onClick?: () => void;
}

export interface AppLayoutProps {
  /** Logo */
  logo?: React.ReactNode;
  /** App name */
  appName?: string;
  /** Menu items */
  menuItems: AppLayoutMenuItem[];
  /** Selected menu key */
  selectedKey?: string;
  /** Default open keys */
  defaultOpenKeys?: string[];
  /** On menu select */
  onMenuSelect?: (key: string) => void;
  /** Header content (right side) */
  headerRight?: React.ReactNode;
  /** User info */
  user?: {
    name: string;
    email?: string;
    avatar?: string;
    role?: string;
    initials?: string;
  };
  /** On user click */
  onUserClick?: () => void;
  /** Notification props */
  notificationProps?: React.ComponentProps<typeof DSNotificationCenter>;
  /** Default collapsed */
  defaultCollapsed?: boolean;
  /** Controlled collapsed */
  collapsed?: boolean;
  /** On collapse change */
  onCollapseChange?: (collapsed: boolean) => void;
  /** Sider width */
  siderWidth?: number;
  /** Collapsed width */
  collapsedWidth?: number;
  /** Children */
  children: React.ReactNode;
  /** Custom className */
  className?: string;
  /** Custom style */
  style?: React.CSSProperties;
  /** Header className */
  headerClassName?: string;
  /** Header style */
  headerStyle?: React.CSSProperties;
  /** Content className */
  contentClassName?: string;
  /** Content style */
  contentStyle?: React.CSSProperties;
  /** Sider className */
  siderClassName?: string;
  /** Sider style */
  siderStyle?: React.CSSProperties;
  /** Show theme toggle */
  showThemeToggle?: boolean;
  /** Show notifications */
  showNotifications?: boolean;
  /** Show user menu */
  showUserMenu?: boolean;
  /** Footer in sider */
  siderFooter?: React.ReactNode;
  /** Fixed sider */
  fixedSider?: boolean;
  /** Fixed header */
  fixedHeader?: boolean;
  /** Mobile breakpoint */
  mobileBreakpoint?: number;
}

export function AppLayout({
  logo,
  appName = 'RiskUW',
  menuItems,
  selectedKey,
  defaultOpenKeys = [],
  onMenuSelect,
  headerRight,
  user,
  onUserClick,
  notificationProps = {},
  defaultCollapsed = false,
  collapsed: controlledCollapsed,
  onCollapseChange,
  siderWidth = 256,
  collapsedWidth = 80,
  children,
  className,
  style,
  headerClassName,
  headerStyle,
  contentClassName,
  contentStyle,
  siderClassName,
  siderStyle,
  showThemeToggle = true,
  showNotifications = true,
  showUserMenu = true,
  siderFooter,
  fixedSider = true,
  fixedHeader = true,
  mobileBreakpoint = 768,
}: AppLayoutProps) {
  const { isMobile } = useMediaQuery();
  const [internalCollapsed, setInternalCollapsed] = React.useState(defaultCollapsed);
  const [drawerOpen, setDrawerOpen] = React.useState(false);

  const isControlled = controlledCollapsed !== undefined;
  const isCollapsed = isControlled ? controlledCollapsed : internalCollapsed;

  const handlesetCollapsed = (collapsed: boolean) => {
    if (!isControlled) {
      setInternalCollapsed(collapsed);
    }
    onCollapseChange?.(collapsed);
  };

  // Mobile: use drawer for menu
  React.useEffect(() => {
    if (isMobile && !isControlled) {
      setInternalCollapsed(true);
    }
  }, [isMobile, isControlled]);

  const handleMenuClick = ({ key }: { key: string }) => {
    const findItem = (items: AppLayoutMenuItem[]): AppLayoutMenuItem | undefined => {
      for (const item of items) {
        if (item.key === key) return item;
        if (item.children) {
          const found = findItem(item.children);
          if (found) return found;
        }
      }
      return undefined;
    };

    const item = findItem(menuItems);
    if (item?.onClick) {
      item.onClick();
    } else if (item?.path) {
      window.location.href = item.path;
    }
    onMenuSelect?.(key);

    if (isMobile) setDrawerOpen(false);
  };

  const renderMenu = (items: AppLayoutMenuItem[], collapse?: boolean) => (
    <Menu
      mode="inline"
      theme="dark"
      selectedKeys={selectedKey ? [selectedKey] : undefined}
      defaultOpenKeys={defaultOpenKeys}
      onClick={handleMenuClick}
      inlineCollapsed={collapse ?? isCollapsed}
      className="ds-app-menu"
      style={{ border: 'none', background: 'transparent' }}
      items={items.map((item) => ({
        key: item.key,
        icon: item.icon ? <span style={{ fontSize: '16px' }}>{item.icon}</span> : undefined,
        label: item.badge ? (
          <span style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', width: '100%' }}>
            <span>{item.label}</span>
            <span
              style={{
                fontSize: '11px',
                fontWeight: 600,
                color: 'var(--teal-500)',
                background: 'rgba(0,212,170,0.15)',
                padding: '1px 6px',
                borderRadius: 'var(--radius-full)',
              }}
            >
              {item.badge}
            </span>
          </span>
        ) : (
          item.label
        ),
        children: item.children?.map((child) => ({
          key: child.key,
          icon: child.icon ? <span style={{ fontSize: '14px' }}>{child.icon}</span> : undefined,
          label: child.label,
          disabled: child.disabled,
        })),
        disabled: item.disabled,
      }))}
    />
  );

  const defaultLogo = logo || (
    <div style={{ display: 'flex', alignItems: 'center', gap: '10px', minWidth: 0 }}>
      <div
        style={{
          width: '32px',
          height: '32px',
          borderRadius: 'var(--radius-md)',
          background: 'linear-gradient(135deg, var(--teal-500), var(--blue-500))',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
          boxShadow: '0 2px 8px rgba(0,212,170,0.3)',
        }}
      >
        <DSIcon icon={Icons.Shield} size={18} style={{ color: '#fff' }} />
      </div>
      {!isCollapsed && (
        <span
          style={{
            fontSize: '16px',
            fontWeight: 700,
            color: 'var(--slate-100)',
            fontFamily: 'var(--font-display)',
            letterSpacing: '-0.02em',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
          }}
        >
          {appName}
        </span>
      )}
    </div>
  );

  const siderContent = (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      {/* Logo / Header */}
      <div
        style={{
          height: '64px',
          display: 'flex',
          alignItems: 'center',
          padding: isCollapsed ? '0' : '0 20px',
          justifyContent: isCollapsed ? 'center' : 'flex-start',
          borderBottom: '1px solid var(--alpha-07)',
          flexShrink: 0,
        }}
      >
        {defaultLogo}
      </div>

      {/* Menu */}
      <div style={{ flex: 1, overflowY: 'auto', overflowX: 'hidden', padding: '12px 0', minHeight: 0 }}>
        {renderMenu(menuItems)}
      </div>

      {/* Sider Footer */}
      {siderFooter && (
        <div style={{ padding: '12px', borderTop: '1px solid var(--alpha-07)', flexShrink: 0 }}>
          {siderFooter}
        </div>
      )}
    </div>
  );

  const headerContent = (
    <div
      className={cn('ds-app-header', headerClassName)}
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '16px',
        padding: '0 24px',
        height: '64px',
        background: 'var(--alpha-02)',
        borderBottom: '1px solid var(--alpha-07)',
        position: fixedHeader ? 'sticky' : 'relative',
        top: 0,
        zIndex: 100,
        ...headerStyle,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
        {isMobile ? (
          <DSButton
            variant="ghost"
            size="small"
            icon={<DSIcon icon={Icons.Menu} size={18} />}
            onClick={() => setDrawerOpen(true)}
            aria-label="Open menu"
          />
        ) : (
          <DSButton
            variant="ghost"
            size="small"
            icon={<DSIcon icon={isCollapsed ? Icons.MenuUnfold : Icons.MenuFold} size={18} />}
            onClick={() => handlesetCollapsed(!isCollapsed)}
            aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!isCollapsed}
          />
        )}
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
        {headerRight}
        {showThemeToggle && <DSThemeToggle variant="ghost" showLabels={false} />}
        {showNotifications && <DSNotificationCenter {...notificationProps} />}
        {showUserMenu && user && (
          <button
            onClick={onUserClick}
            aria-label="User menu"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '10px',
              padding: '4px 12px 4px 4px',
              background: 'transparent',
              border: '1px solid var(--alpha-07)',
              borderRadius: 'var(--radius-full)',
              cursor: 'pointer',
              transition: 'var(--transition)',
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.background = 'var(--alpha-05)';
              e.currentTarget.style.borderColor = 'var(--alpha-09)';
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.background = 'transparent';
              e.currentTarget.style.borderColor = 'var(--alpha-07)';
            }}
          >
            <DSAvatar
              src={user.avatar}
              size="sm"
              shape="circle"
              status="online"
              style={{ flexShrink: 0 }}
            >
              {user.initials || user.name.slice(0, 2).toUpperCase()}
            </DSAvatar>
            <div style={{ textAlign: 'left', minWidth: 0 }}>
              <div
                style={{
                  fontSize: '13px',
                  fontWeight: 600,
                  color: 'var(--slate-200)',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                }}
              >
                {user.name}
              </div>
              {user.role && (
                <div
                  style={{
                    fontSize: '11px',
                    color: 'var(--slate-500)',
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                >
                  {user.role}
                </div>
              )}
            </div>
          </button>
        )}
      </div>
    </div>
  );

  const content = (
    <Content
      className={cn('ds-app-content', contentClassName)}
      style={{
        minHeight: 'calc(100vh - 64px)',
        background: 'var(--slate-950)',
        ...contentStyle,
      }}
    >
      {children}
    </Content>
  );

  // Mobile drawer version
  if (isMobile) {
    return (
      <Layout className={cn('ds-app-layout', className)} style={{ minHeight: '100vh', ...style }}>
        {headerContent}
        <Drawer
          placement="left"
          width={siderWidth}
          open={drawerOpen}
          onClose={() => setDrawerOpen(false)}
          closable={false}
          styles={{ body: { padding: 0, background: 'var(--slate-900)' } }}
          className="ds-app-drawer"
        >
          {siderContent}
        </Drawer>
        {content}
      </Layout>
    );
  }

  // Desktop version with sider
  return (
    <Layout className={cn('ds-app-layout', className)} style={{ minHeight: '100vh', ...style }}>
      <Sider
        width={siderWidth}
        collapsedWidth={collapsedWidth}
        collapsed={isCollapsed}
        collapsible
        trigger={null}
        theme="dark"
        className={cn('ds-app-sider', siderClassName)}
        style={{
          background: 'var(--slate-900)',
          borderRight: '1px solid var(--alpha-07)',
          position: fixedSider ? 'sticky' : 'relative',
          top: 0,
          height: '100vh',
          overflow: 'hidden',
          ...siderStyle,
        }}
      >
        {siderContent}
      </Sider>
      <Layout style={{ background: 'var(--slate-950)' }}>
        {headerContent}
        {content}
      </Layout>
    </Layout>
  );
}

export { AppLayout as default };