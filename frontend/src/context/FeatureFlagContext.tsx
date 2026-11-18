/**
 * RiskUW Feature Flag Context
 *
 * React context for providing feature flag evaluation context globally.
 */

import React, { createContext, useContext, useMemo, useState, useCallback, ReactNode } from 'react';
import { FeatureFlagContext as FeatureFlagContextType, FeatureFlagEvaluation } from '../hooks/useFeatureFlag';

interface FeatureFlagProviderProps {
  children: ReactNode;
  initialContext?: FeatureFlagContextType;
}

interface FeatureFlagContextValue {
  context: FeatureFlagContextType;
  setContext: (context: Partial<FeatureFlagContextType>) => void;
  clearContext: () => void;
  evaluations: Record<string, FeatureFlagEvaluation>;
  setEvaluations: (evaluations: Record<string, FeatureFlagEvaluation>) => void;
  isEnabled: (flagKey: string) => boolean;
  getVariant: (flagKey: string) => 'control' | 'treatment';
}

const FeatureFlagContext = createContext<FeatureFlagContextValue | null>(null);

export function FeatureFlagProvider({ children, initialContext = {} }: FeatureFlagProviderProps) {
  const [context, setContextState] = useState<FeatureFlagContextType>(initialContext);
  const [evaluations, setEvaluations] = useState<Record<string, FeatureFlagEvaluation>>({});

  const setContext = useCallback((newContext: Partial<FeatureFlagContextType>) => {
    setContextState(prev => ({ ...prev, ...newContext }));
  }, []);

  const clearContext = useCallback(() => {
    setContextState({});
    setEvaluations({});
  }, []);

  const isEnabled = useCallback((flagKey: string) => {
    return evaluations[flagKey]?.enabled ?? false;
  }, [evaluations]);

  const getVariant = useCallback((flagKey: string) => {
    return evaluations[flagKey]?.variant ?? 'control';
  }, [evaluations]);

  const value = useMemo<FeatureFlagContextValue>(() => ({
    context,
    setContext,
    clearContext,
    evaluations,
    setEvaluations,
    isEnabled,
    getVariant,
  }), [context, evaluations, setContext, clearContext, isEnabled, getVariant]);

  return (
    <FeatureFlagContext.Provider value={value}>
      {children}
    </FeatureFlagContext.Provider>
  );
}

export function useFeatureFlagContext(): FeatureFlagContextValue {
  const context = useContext(FeatureFlagContext);

  if (!context) {
    throw new Error('useFeatureFlagContext must be used within a FeatureFlagProvider');
  }

  return context;
}

// Higher-order component for feature flag gating
interface WithFeatureFlagProps {
  flagKey: string;
  fallback?: ReactNode;
  children: ReactNode;
}

export function WithFeatureFlag({ flagKey, fallback = null, children }: WithFeatureFlagProps) {
  const { isEnabled, context } = useFeatureFlagContext();

  // Note: In a real implementation, you'd want to trigger evaluation here
  // This is a simplified version that assumes evaluations are pre-populated
  const enabled = isEnabled(flagKey);

  if (!enabled) {
    return <>{fallback}</>;
  }

  return <>{children}</>;
}

// Hook for components that need to trigger evaluation
export function useFeatureFlagEvaluation(flagKey: string) {
  const { context, evaluations, setEvaluations, isEnabled, getVariant } = useFeatureFlagContext();

  const evaluate = useCallback(async () => {
    try {
      // This would typically call the API
      // const response = await apiClient.post('/api/v1/feature-flags/evaluate', {
      //   flag_key: flagKey,
      //   ...context,
      // });
      // setEvaluations(prev => ({ ...prev, [flagKey]: response.data }));
    } catch (error) {
      console.error(`Failed to evaluate feature flag ${flagKey}:`, error);
    }
  }, [flagKey, context, setEvaluations]);

  return {
    enabled: isEnabled(flagKey),
    variant: getVariant(flagKey),
    evaluate,
  };
}