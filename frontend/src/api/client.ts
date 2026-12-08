import axios from 'axios'

// Fall back to /api when VITE_API_BASE is empty (Docker builds default the ARG
// to "") — `||` treats "" as unset so axios calls always go through the /api
// prefix, which nginx strips. Bare /queue/… paths collided with SPA page routes
// in nginx (query strings are stripped for location matching), so the UW and
// Case queues rendered empty instead of proxying.
const API_BASE = import.meta.env.VITE_API_BASE || '/api'

export const api = axios.create({
  baseURL: API_BASE,
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json' },
})

// Separate axios instance with longer timeout for AI scoring (Ollama cold start can take 150s+)
export const aiApi = axios.create({
  baseURL: API_BASE,
  timeout: 600_000, // 10 minutes for AI product extraction (Ollama CPU inference)
  headers: { 'Content-Type': 'application/json' },
})

// Attach Bearer token from localStorage on every request
aiApi.interceptors.request.use((config) => {
  const token = localStorage.getItem('riskuw_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// Same auth error handling as main api
aiApi.interceptors.response.use(
  (res) => res,
  (err) => {
    const authAttempt = /^\/auth\/(login|verify-mfa|mfa\/(setup|verify-setup)|verify-reset-mfa|reset-password-confirm)(?:$|\?)/
      .test(err.config?.url ?? '')
    if (err.response?.status === 401 && !authAttempt) {
      localStorage.removeItem('riskuw_token')
      localStorage.removeItem('riskuw_user')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  },
)

// Attach Bearer token from localStorage on every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('riskuw_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// Authentication attempts display their own errors (e.g. an expired TOTP).
// A rejected protected request still clears the session and redirects to login.
api.interceptors.response.use(
  (res) => res,
  (err) => {
    const authAttempt = /^\/auth\/(login|verify-mfa|mfa\/(setup|verify-setup)|verify-reset-mfa|reset-password-confirm)(?:$|\?)/
      .test(err.config?.url ?? '')
    if (err.response?.status === 401 && !authAttempt) {
      localStorage.removeItem('riskuw_token')
      localStorage.removeItem('riskuw_user')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  },
)

/** Render API validation failures without passing objects to message.error. */
export function apiErrorMessage(error: unknown, fallback: string): string {
  if (!axios.isAxiosError(error)) return error instanceof Error ? error.message : fallback
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (typeof detail === 'object' && detail !== null) {
    // Handle structured error objects: { message: "...", error_code: "...", ... }
    if (typeof detail.message === 'string') return detail.message
  }
  if (Array.isArray(detail)) {
    const messages = detail.map(item => typeof item?.msg === 'string' ? item.msg : '').filter(Boolean)
    if (messages.length) return messages.join(', ')
  }
  return fallback
}

// ─── Auth ────────────────────────────────────────────────────────
export const authAPI = {
  login: (username: string, password: string) =>
    api.post('/auth/login', { username, password }),

  verifyMFA: (totp_code: string, username: string, session_token?: string) =>
    api.post('/auth/verify-mfa', { totp_code, username, session_token }),

  setupMFA: (username: string, session_token: string) =>
    api.post('/auth/mfa/setup', { username, session_token }),

  verifySetupMFA: (username: string, session_token: string, totp_code: string) =>
    api.post('/auth/mfa/verify-setup', { username, session_token, totp_code }),

  disableMFA: (username: string, session_token: string) =>
    api.post('/auth/mfa/disable', { username, session_token }),

  forgotPassword: (identifier: string) =>
    api.post('/auth/forgot-password', { identifier }),

  verifyResetMFA: (token: string, totp_code: string) =>
    api.post('/auth/verify-reset-mfa', { token, totp_code }),

  resetPasswordConfirm: (token: string, new_password: string) =>
    api.post('/auth/reset-password-confirm', { token, new_password }),

  getUsers: () => api.get('/auth/users'),
}

// ─── SSO (OIDC + LDAP) ───────────────────────────────────────────
export const ssoAPI = {
  // Public — login page
  providers: () => api.get('/auth/sso/providers'),
  authorize: (providerCode: string) => api.get(`/auth/sso/${providerCode}/authorize`),

  // Admin — provider config
  listProviders: () => api.get('/auth/sso/admin/providers'),
  upsertProvider: (payload: object) => api.post('/auth/sso/admin/providers', payload),
  updateProvider: (code: string, payload: object) =>
    api.patch(`/auth/sso/admin/providers/${code}`, payload),
  deactivateProvider: (code: string) =>
    api.delete(`/auth/sso/admin/providers/${code}`),
  testProvider: (code: string) =>
    api.post(`/auth/sso/admin/providers/${code}/test`),
}

// ─── Products ────────────────────────────────────────────────────
export const productsAPI = {
  list: (params?: { exclude_test?: boolean }) => api.get('/products', { params }),
  get: (code: string) => api.get(`/products/${code}`),
  getRules: (code: string) => api.get(`/products/${code}/rules`),
  // Product Versioning
  listVersions: (code: string) => api.get(`/products/${code}/versions`),
  getVersion: (code: string, version: number) => api.get(`/products/${code}/versions/${version}`),
  diffVersions: (code: string, from: number, to: number) => api.get(`/products/${code}/versions/diff`, { params: { from_version: from, to_version: to } }),
  rollbackVersion: (code: string, version: number, reason: string) => api.post(`/products/${code}/versions/${version}/rollback`, { reason }),
}

// ─── Underwriting ────────────────────────────────────────────────
export const uwAPI = {
  evaluate: (payload: object, idempotencyKey?: string) =>
    api.post('/underwriting/evaluate', payload,
      idempotencyKey ? { headers: { 'Idempotency-Key': idempotencyKey } } : undefined),
  // Use aiApi for AI scoring to allow longer timeout (Ollama cold start can take 150s+)
  aiScore: (payload: object) =>
    aiApi.post('/underwriting/ai-score', payload),
  getCases: (pageSize = 50) =>
    api.get(`/queue/?page_size=${pageSize}`),
  getCase: (id: string) => api.get(`/queue/${encodeURIComponent(id)}`),
  underwriters: () => api.get('/queue/underwriters'),
  decide: (payload: object) => api.post('/queue/decide', payload),
  requestAPS: (payload: object) => api.post('/queue/aps/request', payload),
  // Multi-benefit proposal evaluation (SAR + FCL integrated)
  evaluateProposal: (payload: object) =>
    api.post('/underwriting/evaluate-proposal', payload),
  evidence: (captureId: string) => api.get(`/underwriting/evidence/${encodeURIComponent(captureId)}`),
  reviewEvidence: (captureId: string, payload: object) =>
    api.post(`/underwriting/evidence/${encodeURIComponent(captureId)}/review`, payload),
  linkEvidence: (captureId: string, caseId: string) =>
    api.post(`/underwriting/evidence/${encodeURIComponent(captureId)}/link`, { case_id: caseId }),
}

// Keep the workbench's data-only interface, but use the same base URL, auth,
// timeout and non-2xx rejection as all other API calls.
export const workbenchAPI = {
  get: (path: string) => api.get(path).then(r => r.data),
  post: (path: string, body?: object) => api.post(path, body).then(r => r.data),
  patch: (path: string, body?: object) => api.patch(path, body).then(r => r.data),
}

export const policyAPI = {
  forQueueCase: async (queueId: string) => {
    // Queue integer IDs are NOT policy.case_id (a uw_case UUID). Fetch the
    // persisted link; never substitute applicant_ref, a queue ID or a first hit.
    const { data: queueCase } = await uwAPI.getCase(queueId)
    const caseId = queueCase.case_id
    // Gracefully handle missing/empty case_id (older queue entries before case linking)
    // Return null so the UI shows "No policy issued yet for this case" instead of an error.
    if (!caseId || typeof caseId !== 'string' || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(caseId)) {
      return null
    }
    const { data } = await api.get('/policy/list', { params: { case_id: caseId } })
    if (!Array.isArray(data.policies)) throw new Error('Invalid policy lookup response')
    if (data.total === 0 && data.policies.length === 0) return null
    if (data.total !== 1 || data.policies.length !== 1 ||
        String(data.policies[0].case_id).toLowerCase() !== caseId.toLowerCase()) {
      throw new Error('Policy lookup did not return a unique exact case match')
    }
    const { data: detail } = await api.get(`/policy/${encodeURIComponent(data.policies[0].id)}`)
    if (String(detail.policy?.case_id).toLowerCase() !== caseId.toLowerCase()) {
      throw new Error('Policy identity does not match the selected case')
    }
    return detail.policy
  },
  letter: (id: string) => api.get(`/policy/${encodeURIComponent(id)}/letter`, { responseType: 'blob' }),
}

// ─── Formula Engine (system-level, V025) ─────────────────────────
export const formulaAPI = {
  list: (params?: { formula_type?: string; product_code?: string }) =>
    api.get('/formulas', { params }),
  get: (id: string) => api.get(`/formulas/${id}`),
  create: (payload: object) => api.post('/formulas', payload),
  update: (id: string, payload: object) => api.put(`/formulas/${id}`, payload),
  remove: (id: string) => api.delete(`/formulas/${id}`),
  addStep: (id: string, payload: object) => api.post(`/formulas/${id}/steps`, payload),
  parseExpression: (payload: object) => api.post('/formulas/parse', payload),
  applyExpression: (id: string, payload: object) => api.post(`/formulas/${id}/expression`, payload),
  metadata: () => api.get('/formulas/metadata'),
  removeStep: (formulaId: string, stepId: string) =>
    api.delete(`/formulas/${formulaId}/steps/${stepId}`),
  // User labels (formula builder dropdown)
  listUserLabels: (productCode?: string) =>
    api.get('/formulas/user-labels', { params: productCode ? { product_code: productCode } : {} }),
  // Rate scales (RATE_SCALE parameter)
  listScales: (params?: { scale_type?: string; active_only?: boolean }) =>
    api.get('/uw-scales/', { params }),
  // Reference tables
  listRefTables: () => api.get('/formulas/reference-tables'),
  getRefTable: (id: string) => api.get(`/formulas/reference-tables/${id}`),
  createRefTable: (payload: object) => api.post('/formulas/reference-tables', payload),
  addRefRow: (tableId: string, payload: object) =>
    api.post(`/formulas/reference-tables/${tableId}/rows`, payload),
  removeRefRow: (tableId: string, rowId: string) =>
    api.delete(`/formulas/reference-tables/${tableId}/rows/${rowId}`),
}

/** Filter out test products (FLOW-TEST-*, GC-TEST-*, GC-REF-*, GC-TENANT-*, etc.) */
export function filterTestProducts<T extends { product_code?: string; code?: string }>(products: readonly T[]): T[] {
  const testPatterns = [
    /^FLOW-TEST-/i,
    /^GC-TEST-/i,
    /^GC-REF-/i,
    /^GC-TENANT-/i,
    /^TEST-/i,
    /^FRONTEND-TEST/i,
    /^MANUAL-TEST/i,
    /^EXTRACTED-/i,
  ]
  return products.filter(p => {
    const code = p.product_code ?? p.code ?? ''
    return !testPatterns.some(pattern => pattern.test(code))
  }) as T[]
}

// ─── SAR Config (V026) ───────────────────────────────────────────
export const sarConfigAPI = {
  listBenefits: () => api.get('/sar-config/benefits'),
  benefitOptions: () => api.get('/sar-config/benefit-options'),
  upsertBenefit: (payload: object) => api.post('/sar-config/benefits', payload),
  benefitVersions: (benefitCode: string) => api.get('/sar-config/benefits/versions', { params: { benefit_code: benefitCode } }),
  listRiskGroups: () => api.get('/sar-config/risk-groups'),
  upsertRiskGroup: (payload: object) => api.post('/sar-config/risk-groups', payload),
  listExposureGroups: () => api.get('/sar-config/exposure-groups'),
  upsertExposureGroup: (payload: object) => api.post('/sar-config/exposure-groups', payload),
  listAggregationRules: () => api.get('/sar-config/aggregation-rules'),
  createAggregationRule: (payload: object) => api.post('/sar-config/aggregation-rules', payload),
  listFcl: () => api.get('/sar-config/fcl'),
  upsertFcl: (payload: object) => api.post('/sar-config/fcl', payload),
  listNml: () => api.get('/sar-config/nml'),
  upsertNml: (payload: object) => api.post('/sar-config/nml', payload),
}

// ─── Compliance (Consent, Erasure, Retention, Audit) ────────────────────
export const complianceAPI = {
  // Consent
  listPurposes: (activeOnly = true) => api.get('/consent/purposes', { params: { active_only: activeOnly } }),
  getConsentRequests: (params?: { applicant_ref?: string; purpose_code?: string; status?: string; limit?: number; offset?: number }) =>
    api.get('/consent/requests', { params }),
  getApplicantSummary: (applicantRef: string) => api.get(`/consent/requests/${encodeURIComponent(applicantRef)}`),
  getConsentLog: (params?: { applicant_ref?: string; purpose_code?: string; limit?: number; offset?: number }) =>
    api.get('/consent/log', { params }),
  getActivePolicyVersion: () => api.get('/consent/policy-versions/active'),
  getComplianceConfig: () => api.get('/consent/compliance'),

  // Erasure
  listErasureRequests: (params?: { status?: string; limit?: number; offset?: number }) =>
    api.get('/erasure/requests', { params }),
  getErasureRequest: (id: string) => api.get(`/erasure/requests/${id}`),
  listPIIFields: () => api.get('/erasure/pii-fields'),

  // Retention
  getRetentionStatus: () => api.get('/retention/status'),
  listRetentionPolicies: () => api.get('/retention/policies'),
  listRetentionOverrides: () => api.get('/retention/overrides'),

  // Audit / SIEM
  listAuditEvents: (params?: { limit?: number; offset?: number }) =>
    api.get('/audit', { params }),
  exportSIEM: (format: 'json' | 'cef' | 'leef', params?: { start?: string; end?: string; tenant_id?: string }) =>
    api.get('/siem/export', { params: { format, ...params } }),
}

// ─── In-app notifications (Phase 3d) ─────────────────────────────
export const notificationsAPI = {
  list: (unreadOnly = false, limit = 30) =>
    api.get('/notifications', { params: { unread_only: unreadOnly, limit } }),
  unreadCount: () => api.get('/notifications/unread-count'),
  markRead: (notificationId?: number) =>
    api.post('/notifications/read', notificationId ? { notification_id: notificationId } : { all: true }),
  sync: () => api.post('/notifications/sync'),
}

// ─── AI Copilot ───────────────────────────────────────────────────
export const copilotAPI = {
  // Case Summary
  generateSummary: (caseId: string) =>
    api.post(`/copilot/cases/${encodeURIComponent(caseId)}/summary`),

  // Explain Decision
  explainDecision: (caseId: string) =>
    api.post(`/copilot/cases/${encodeURIComponent(caseId)}/explain`),

  // Get run status (poll until completed/failed)
  getRunStatus: (runId: string) =>
    api.get(`/copilot/runs/${encodeURIComponent(runId)}`),

  // Guideline Q&A
  askGuidelines: (payload: { question: string; case_id?: string; product_code?: string; reinsurer_code?: string }) =>
    api.post('/copilot/guidelines/ask', payload),

  // Feedback
  submitFeedback: (payload: { run_id: string; action: 'accepted' | 'edited' | 'dismissed' | 'escalated'; edited_text?: string; reason?: string }) =>
    api.post('/copilot/feedback', payload),

  // Override Analytics
  getOverrideAnalytics: () =>
    api.get('/copilot/analytics/overrides'),
}

// ─── Medical Standards (data-driven UW catalogue, V034) ──────────
export const medicalStandardsAPI = {
  list: (productCode?: string) =>
    api.get('/medical-standards/list', { params: productCode ? { product_code: productCode } : {} }),
  get: (code: string, productCode?: string) =>
    api.get(`/medical-standards/${code}`, { params: productCode ? { product_code: productCode } : {} }),
  upsert: (code: string, payload: object) => api.put(`/medical-standards/${code}`, payload),
  remove: (code: string, productCode?: string) =>
    api.delete(`/medical-standards/${code}`, { params: productCode ? { product_code: productCode } : {} }),
}

// ─── Rule Bundles (V047) ───────────────────────────────────────────
export const bundlesAPI = {
  list: () => api.get('/bundles'),
  get: (id: string) => api.get(`/bundles/${id}`),
  create: (payload: object) => api.post('/bundles', payload),
  update: (id: string, payload: object) => api.put(`/bundles/${id}`, payload),
  remove: (id: string) => api.delete(`/bundles/${id}`),
  addRules: (id: string, rules: object[]) => api.post(`/bundles/${id}/rules`, { rules }),
  removeRule: (id: string, ruleId: string, sourceType: string) =>
    api.delete(`/bundles/${id}/rules/${ruleId}`, { params: { source_type: sourceType } }),
  assign: (id: string, payload: object) => api.post(`/bundles/${id}/assign`, payload),
}

// ─── Outbox Dead Letter ────────────────────────────────────────────
export const outboxAPI = {
  getDeadLetters: (params?: { page?: number; pageSize?: number }) =>
    api.get('/outbox/dead-letter', { params }),

  retryDeadLetter: (id: string) =>
    api.post(`/outbox/${id}/retry`),
}

// ─── Claims Transparency ────────────────────────────────────────────
export const claimsAPI = {
  getFullTrace: (claimId: string) => api.get(`/claims/${claimId}/trace`),
  getSnapshot: (claimId: string) => api.get(`/claims/${claimId}/snapshot`),
  getDeclarations: (claimId: string) => api.get(`/claims/${claimId}/declarations`),
  getRuleResults: (claimId: string) => api.get(`/claims/${claimId}/rule-results`),
  getDocuments: (claimId: string) => api.get(`/claims/${claimId}/documents`),
  getEvidence: (claimId: string) => api.get(`/claims/${claimId}/evidence`),
  getComparisons: (claimId: string) => api.get(`/claims/${claimId}/comparisons`),
  createComparison: (claimId: string, payload: object) => api.post(`/claims/${claimId}/comparisons`, payload),
  getReviewCases: (claimId: string) => api.get(`/claims/${claimId}/review-cases`),
  createReviewCase: (claimId: string, payload: object) => api.post(`/claims/${claimId}/review-cases`, payload),
  updateReviewCase: (claimId: string, caseId: string, payload: object) => api.patch(`/claims/${claimId}/review-cases/${caseId}`, payload),
  updateComparison: (claimId: string, compId: string, payload: object) => api.patch(`/claims/${claimId}/comparisons/${compId}`, payload),
  getAuditTrail: (claimId: string, limit?: number) => api.get(`/claims/${claimId}/audit`, { params: limit ? { limit } : {} }),
  getByPolicyNumber: (policyNumber: string) => api.get(`/claims/by-policy/${encodeURIComponent(policyNumber)}`),
}
