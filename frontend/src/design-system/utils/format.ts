/**
 * Design System — Format Utilities
 * Common formatting helpers for numbers, dates, currency, etc.
 */

/**
 * Format number with locale-aware grouping
 */
export function formatNumber(value: number | null | undefined, options?: Intl.NumberFormatOptions): string {
  if (value == null) return '—';
  return new Intl.NumberFormat('en-IN', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
    ...options,
  }).format(value);
}

/**
 * Format currency in INR (Indian Rupees)
 */
export function formatCurrency(value: number | null | undefined, options?: {
  currency?: string;
  notation?: 'standard' | 'compact';
  maximumFractionDigits?: number;
}): string {
  if (value == null) return '—';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: options?.currency || 'INR',
    notation: options?.notation || 'standard',
    maximumFractionDigits: options?.maximumFractionDigits ?? 0,
    minimumFractionDigits: 0,
  }).format(value);
}

/**
 * Format currency per thousand (per K) — used in underwriting for flat extra
 */
export function formatPerThousand(value: number | null | undefined): string {
  if (value == null) return '—';
  return `${formatNumber(value)}/K`;
}

/**
 * Format percentage
 */
export function formatPercent(value: number | null | undefined, decimals = 1): string {
  if (value == null) return '—';
  return `${value.toFixed(decimals)}%`;
}

/**
 * Format basis points (1bp = 0.01%)
 */
export function formatBps(value: number | null | undefined): string {
  if (value == null) return '—';
  return `${value} bps`;
}

/**
 * Format date to YYYY-MM-DD
 */
export function formatDate(value: string | Date | null | undefined): string {
  if (!value) return '—';
  const date = typeof value === 'string' ? new Date(value) : value;
  if (isNaN(date.getTime())) return '—';
  return date.toISOString().split('T')[0];
}

/**
 * Format date for display (DD MMM YYYY)
 */
export function formatDateDisplay(value: string | Date | null | undefined): string {
  if (!value) return '—';
  const date = typeof value === 'string' ? new Date(value) : value;
  if (isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(date);
}

/**
 * Format date time for display (DD MMM YYYY, HH:mm)
 */
export function formatDateTime(value: string | Date | null | undefined): string {
  if (!value) return '—';
  const date = typeof value === 'string' ? new Date(value) : value;
  if (isNaN(date.getTime())) return '—';
  return new Intl.DateTimeFormat('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true,
  }).format(date);
}

/**
 * Format relative time (e.g., "2 hours ago")
 */
export function formatRelativeTime(value: string | Date | null | undefined): string {
  if (!value) return '—';
  const date = typeof value === 'string' ? new Date(value) : value;
  if (isNaN(date.getTime())) return '—';

  const now = new Date();
  const diffMs = now.getTime() - date.getTime();
  const diffSec = Math.floor(diffMs / 1000);
  const diffMin = Math.floor(diffSec / 60);
  const diffHour = Math.floor(diffMin / 60);
  const diffDay = Math.floor(diffHour / 24);

  if (diffSec < 60) return 'just now';
  if (diffMin < 60) return `${diffMin}m ago`;
  if (diffHour < 24) return `${diffHour}h ago`;
  if (diffDay < 7) return `${diffDay}d ago`;
  return formatDateDisplay(date);
}

/**
 * Format large numbers with compact notation (1.2K, 1.5M)
 */
export function formatCompact(value: number | null | undefined): string {
  if (value == null) return '—';
  return new Intl.NumberFormat('en-IN', {
    notation: 'compact',
    compactDisplay: 'short',
    maximumFractionDigits: 1,
  }).format(value);
}

/**
 * Truncate string with ellipsis
 */
export function truncate(str: string, maxLength: number): string {
  if (str.length <= maxLength) return str;
  return str.slice(0, maxLength - 1) + '…';
}

/**
 * Generate initials from name
 */
export function getInitials(name: string, max = 2): string {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, max)
    .map((part) => part[0].toUpperCase())
    .join('');
}

/**
 * Format rule ID with monospace styling hint
 */
export function formatRuleId(ruleId: string): string {
  return ruleId.toUpperCase();
}

/**
 * Format table rating
 */
export function formatTableRating(rating: number | null | undefined): string {
  if (rating == null || rating === 0) return '—';
  return `Table ${rating}`;
}

/**
 * Format debit points
 */
export function formatDebits(value: number | null | undefined): string {
  if (value == null || value === 0) return '—';
  return `${value} pts`;
}

/**
 * Format case status with emoji
 */
export function formatCaseStatus(status: string): { label: string; color: string } {
  const statusMap: Record<string, { label: string; color: string }> = {
    NEW: { label: '🆕 New', color: 'var(--teal-500)' },
    ASSIGNED: { label: '👤 Assigned', color: 'var(--slate-400)' },
    UNDER_REVIEW: { label: '🔍 Under Review', color: '#f59e0b' },
    APS_REQUESTED: { label: '📋 APS Requested', color: '#c084fc' },
    APS_RECEIVED: { label: '📥 APS Received', color: '#3b82f6' },
    DECIDED: { label: '✅ Decided', color: '#22c55e' },
    DECLINED: { label: '❌ Declined', color: '#ef4444' },
    WITHDRAWN: { label: '📤 Withdrawn', color: 'var(--slate-500)' },
  };
  return statusMap[status] || { label: status, color: 'var(--slate-500)' };
}