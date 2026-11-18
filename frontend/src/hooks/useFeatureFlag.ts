/**
 * RiskUW Feature Flag Hooks
 *
 * React hooks for feature flag evaluation in the frontend.
 */

import { useCallback, useEffect, useState } from 'react';
import { apiClient } from '../api/client';

export interface FeatureFlagContext {
  userId?: string;
  userEmail?: string;
  userRole?: string;
  tenantId?: string;
  customAttributes?: Record<string, any>;
}

export interface FeatureFlagEvaluation {
  flagKey: string;
  enabled: boolean;
  variant: 'control' | 'treatment';
}

export interface FeatureFlag {
  id: string;
  key: string;
  name: string;
  description: string;
  enabled: boolean;
  rolloutPercentage: number;
  targetingRules: Record<string, any>;
  createdAt?: string;
  updatedAt?: string;
}

/**
 * Hook to evaluate a single feature flag
 */
export function useFeatureFlag(flagKey: string, context?: FeatureFlagContext) {
  const [evaluation, setEvaluation] = useState<FeatureFlagEvaluation | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const evaluate = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);

      // Use the API to evaluate the flag with user context
      const response = await apiClient.post<FeatureFlagEvaluation>(
        '/api/v1/feature-flags/evaluate',
        {
          flag_key: flagKey,
          ...context,
        }
      );

      setEvaluation(response.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to evaluate feature flag');
      // Default to disabled on error
      setEvaluation({ flagKey, enabled: false, variant: 'control' });
    } finally {
      setLoading(false);
    }
  }, [flagKey, context]);

  useEffect(() => {
    evaluate();
  }, [evaluate]);

  return {
    enabled: evaluation?.enabled ?? false,
    variant: evaluation?.variant ?? 'control',
    loading,
    error,
    revaluate: evaluate,
  };
}

/**
 * Hook to evaluate multiple feature flags at once
 */
export function useFeatureFlags(flagKeys: string[], context?: FeatureFlagContext) {
  const [evaluations, setEvaluations] = useState<Record<string, FeatureFlagEvaluation>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const evaluate = useCallback(async () => {
    if (flagKeys.length === 0) {
      setEvaluations({});
      setLoading(false);
      return;
    }

    try {
      setLoading(true);
      setError(null);

      const response = await apiClient.post<FeatureFlagEvaluation[]>(
        '/api/v1/feature-flags/bulk-evaluate',
        flagKeys
      );

      const evalMap: Record<string, FeatureFlagEvaluation> = {};
      response.data.forEach(eval => {
        evalMap[eval.flagKey] = eval;
      });

      setEvaluations(evalMap);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to evaluate feature flags');
      // Default all to disabled on error
      const defaults: Record<string, FeatureFlagEvaluation> = {};
      flagKeys.forEach(key => {
        defaults[key] = { flagKey: key, enabled: false, variant: 'control' };
      });
      setEvaluations(defaults);
    } finally {
      setLoading(false);
    }
  }, [flagKeys.join(','), context]);

  useEffect(() => {
    evaluate();
  }, [evaluate]);

  const isEnabled = useCallback((flagKey: string) => {
    return evaluations[flagKey]?.enabled ?? false;
  }, [evaluations]);

  const getVariant = useCallback((flagKey: string) => {
    return evaluations[flagKey]?.variant ?? 'control';
  }, [evaluations]);

  return {
    evaluations,
    isEnabled,
    getVariant,
    loading,
    error,
    revaluate: evaluate,
  };
}

/**
 * Hook for checking if a feature is enabled (simple boolean)
 */
export function useIsFeatureEnabled(flagKey: string, context?: FeatureFlagContext): boolean {
  const { enabled, loading } = useFeatureFlag(flagKey, context);

  // Return false while loading to prevent flash of enabled content
  if (loading) return false;

  return enabled;
}

/**
 * Hook for feature flag with fallback
 */
export function useFeatureFlagWithFallback<T>(
  flagKey: string,
  enabledValue: T,
  disabledValue: T,
  context?: FeatureFlagContext
): T {
  const { enabled, loading } = useFeatureFlag(flagKey, context);

  if (loading) return disabledValue;

  return enabled ? enabledValue : disabledValue;
}