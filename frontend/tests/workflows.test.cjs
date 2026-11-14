// Synthetic-only tests. Run: node --test tests/workflows.test.cjs
// Use the project's existing esbuild/React and Node test runner; no browser,
// backend, applicant records, credentials or .env files are loaded.
const { test, before, after } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { createRequire } = require('node:module')
const { resolve } = require('node:path')
const { runInNewContext } = require('node:vm')
const { createServer } = require('node:http')
const { once } = require('node:events')
const { transformSync } = require('esbuild')

function loadTs(relativePath, mocks = {}, globals = {}) {
  const filename = resolve(__dirname, '..', relativePath)
  const { code } = transformSync(readFileSync(filename, 'utf8'), {
    loader: filename.endsWith('.tsx') ? 'tsx' : 'ts', format: 'cjs', jsx: 'automatic',
    define: { 'import.meta.env': '{}' },
  })
  const module = { exports: {} }
  const realRequire = createRequire(filename)
  runInNewContext(code, {
    module, exports: module.exports,
    require: name => name in mocks ? mocks[name] : realRequire(name),
    console, URLSearchParams, setTimeout, clearTimeout, ...globals,
  }, { filename })
  return module.exports
}
const plain = value => JSON.parse(JSON.stringify(value))
const { serializeApplicant } = loadTs('src/utils/serializeApplicant.ts')
const synthetic = {
  applicant_ref: 'SYNTHETIC-ONLY', first_name: 'Synthetic', last_name: 'Fixture',
  age: 47, gender: 'FEMALE', state: 'MH', premium_mode: 'MONTHLY',
  tobacco_status: 'NON_SMOKER', tobacco_quit: 0,
  heart_condition: 'MI', heart_yrs: 0.5, diabetes_type: 'TYPE2', diabetes_dx_age: 30, a1c: 8.2,
  hiv_positive: true, cirrhosis: true, stroke_history: true, kidney_disease: true,
  depression_history: true, dep_hosp: true, epilepsy: true, copd: true,
  occ_class: 'D', occ_title: 'Synthetic occupation', alcohol_drinks_week: 18,
  hazardous_activity: true, hazard_types: ['AVIATION'],
  use_build: true, height_inches: 65, weight_lbs: 210,
  use_bp: true, systolic: 172, diastolic: 106, bp_on_med: true, bp_med_cnt: 3,
  use_labs: true, total_chol: 285, hdl: 32, ldl: 180, egfr: 37,
  fh_cardio: true, fh_stroke: true, dui_count: 2, major_vio: 3,
  annual_income: 0, existing_coverage: 450_000,
}
const options = { icd10Codes: [{ code: 'E11.9' }], icd10Debits: 35,
  userLabels: [{ label_key: 'synthetic_label' }] }

function checkMedical(payload) {
  for (const key of ['hiv_positive', 'cirrhosis', 'stroke_history', 'kidney_disease',
    'depression_history', 'depression_hospitalized', 'epilepsy', 'copd']) assert.equal(payload[key], true, key)
  assert.equal(payload.tobacco_quit_years, 0)
  assert.equal(payload.heart_event_years_ago, 0.5)
  assert.equal(payload.diabetes_dx_age, 30)
  assert.equal(payload.a1c, 8.2)
  assert.equal(payload.occupation_class, 'D')
  assert.equal(payload.alcohol_drinks_week, 18)
  assert.deepEqual(plain(payload.hazard_types), ['AVIATION'])
  assert.deepEqual(plain(payload.build), { height_inches: 65, weight_lbs: 210 })
  assert.deepEqual(plain(payload.blood_pressure), {
    systolic: 172, diastolic: 106, on_medication: true, medication_count: 3,
  })
  assert.deepEqual(plain(payload.lab_values), { total_cholesterol: 285, hdl: 32, ldl: 180, egfr: 37 })
  assert.equal(payload.family_history.cardiovascular_before_60, true)
  assert.equal(payload.family_history.stroke_before_65, true)
  assert.equal(payload.driving_record.dui_dwi_count_5yr, 2)
  assert.equal(payload.driving_record.major_violations_3yr, 3)
  assert.equal(payload.financial.annual_income, 0)
  assert.equal(payload.annual_income, 0)
  assert.equal(payload.existing_coverage, 450_000)
  assert.deepEqual(plain(payload.icd10_codes), ['E11.9'])
  assert.equal(payload.extra_debit_points, 35)
}

test('intake serialization preserves medical flags, nested measurements, histories, ICD and zero values', () => {
  const values = { ...synthetic, ul_synthetic_label: 0, policy_eff: '2030-01-02', policy_exp: '2050-01-02' }
  const before = plain(values)
  const payload = serializeApplicant(values, options)
  checkMedical(payload)
  assert.equal(payload.synthetic_label, 0)
  assert.equal(payload.policy_effective_date, '2030-01-02')
  assert.equal(payload.policy_expire_date, '2050-01-02')
  assert.deepEqual(plain(values), before, 'does not mutate the form store')
})

test('unchecked optional sections are omitted and inactive conditional values cleared', () => {
  const payload = serializeApplicant({ ...synthetic, use_build: false, use_bp: false, use_labs: false,
    tobacco_status: 'NEVER', diabetes_type: 'NONE', heart_condition: 'NONE', occ_class: 2 })
  for (const field of ['build', 'blood_pressure', 'lab_values']) assert.equal(field in payload, false)
  for (const field of ['tobacco_quit_years', 'heart_event_years_ago', 'diabetes_dx_age', 'a1c']) assert.equal(payload[field], null)
  assert.equal(payload.occupation_class, '2')
})

// Render only the page's JSX tree with controlled hook/form state. Ant Design
// widgets are not mounted, but the actual page event handlers and serializer run.
function evaluateHarness(invalid = false) {
  const states = []
  let cursor = 0
  let validated = 0
  const requests = []
  const notices = []
  let resetCalls = 0
  const setValues = []
  const form = {
    validateFields: async () => { validated++; if (invalid) throw new Error('Synthetic required field'); return synthetic },
    getFieldsValue: all => { assert.equal(all, true); return synthetic },
    resetFields: () => { resetCalls++ },
    setFieldsValue: values => { setValues.push(values) },
  }
  const react = {
    useState: initial => {
      const index = cursor++
      if (!(index in states)) states[index] = initial
      return [states[index], value => { states[index] = typeof value === 'function' ? value(states[index]) : value }]
    },
    useEffect: () => {}, useCallback: fn => fn,
  }
  const widget = name => Object.assign(function Widget() {}, { displayName: name })
  const antd = Object.fromEntries(['Form', 'Input', 'InputNumber', 'Select', 'DatePicker', 'Checkbox',
    'Button', 'Spin', 'Tooltip', 'Collapse', 'Tag', 'Divider', 'Tabs'].map(name => [name, widget(name)]))
  antd.Form.useForm = () => [form]
  antd.Form.useWatch = key => synthetic[key]
  antd.Form.Item = widget('Form.Item')
  antd.Select.Option = widget('Option')
  antd.Collapse.Panel = widget('Panel')
  antd.message = Object.fromEntries(['success', 'error', 'warning'].map(level => [level, text => notices.push({ level, text })]))
  const icons = new Proxy({}, { get: (_, name) => widget(name) })
  const uwAPI = {
    evaluate: async payload => { requests.push({ mode: 'single', payload }); return { data: { outcome: 'REFERRED' } } },
    evaluateProposal: async payload => { requests.push({ mode: 'multi', payload }); return { data: { overall_status: 'REFERRED' } } },
    aiScore: async () => ({ data: {} }),
  }
  const Page = loadTs('src/pages/EvaluatePage.tsx', {
    react, antd, '@ant-design/icons': icons,
    '../utils/serializeApplicant': { serializeApplicant },
    '../api/client': { api: {}, productsAPI: {}, uwAPI, apiErrorMessage: (_, fallback) => fallback },
    './DocumentUploadPanel': { __esModule: true, default: widget('Upload') },
    './Icd10Lookup': { __esModule: true, default: widget('ICD') },
    './WorkbenchAnalyticsTabs': { SessionAnalyticsTab: widget('Session'), PlatformAnalyticsTab: widget('Analytics') },
  }).default
  const render = () => { cursor = 0; return Page() }
  return { render, requests, notices, validated: () => validated, resetCalls: () => resetCalls, setValues }
}
function nodes(root) {
  if (Array.isArray(root)) return root.flatMap(nodes)
  if (!root || typeof root !== 'object') return []
  return [root, ...nodes(root.props?.children), ...(root.props?.items ?? []).flatMap(item => nodes(item.children))]
}
function button(tree, text) {
  const result = nodes(tree).find(n => n.props?.children === text && typeof n.props?.onClick === 'function')
  assert.ok(result, `button: ${text}`)
  return result
}

function loginHarness({ enrolled = false, setup } = {}) {
  const states = []
  let cursor = 0
  const requests = []
  const store = {
    mfaUsername: '', mfaSessionToken: '', user: null,
    setMFAPending: (username, token) => { store.mfaUsername = username; store.mfaSessionToken = token },
    clearMFA: () => { store.mfaUsername = ''; store.mfaSessionToken = '' },
    setUser: user => { store.user = user },
  }
  const react = {
    useState: initial => {
      const index = cursor++
      if (!(index in states)) states[index] = initial
      return [states[index], value => { states[index] = typeof value === 'function' ? value(states[index]) : value }]
    },
    useRef: initial => {
      const index = cursor++
      if (!(index in states)) states[index] = { current: initial }
      return states[index]
    },
    useEffect: () => {},
  }
  const widget = name => Object.assign(function Widget() {}, { displayName: name })
  const antd = Object.fromEntries(['Form', 'Input', 'Button', 'Alert', 'Space', 'QRCode', 'Spin']
    .map(name => [name, widget(name)]))
  antd.Form.useForm = () => [{}]
  antd.Form.Item = widget('Form.Item')
  antd.Input.Password = widget('Input.Password')
  antd.message = { success: () => {} }
  const authAPI = {
    login: async () => ({ data: { username: 'canonical-user', mfa_required: true,
      mfa_enrollment_required: !enrolled, mfa_session_token: 'synthetic-challenge' } }),
    setupMFA: async (username, token) => {
      requests.push({ action: 'setup', username, token })
      return setup ? setup() : { data: { secret: 'SYNTHETIC-ONLY', otpauth_uri: 'otpauth://totp/Synthetic' } }
    },
    verifySetupMFA: async (username, token, code) => {
      requests.push({ action: 'enroll', username, token, code })
      return { data: { username, access_token: 'synthetic-access' } }
    },
    verifyMFA: async (code, username, token) => {
      requests.push({ action: 'verify', username, token, code })
      return { data: { username, access_token: 'synthetic-access' } }
    },
  }
  const Page = loadTs('src/pages/LoginPage.tsx', {
    react, antd, '@ant-design/icons': new Proxy({}, { get: (_, name) => widget(name) }),
    '../api/client': { authAPI, ssoAPI: {}, apiErrorMessage: error => error.message },
    '../context/authStore': { useAuthStore: () => store },
  }).default
  const render = () => { cursor = 0; return Page() }
  const login = () => nodes(render()).find(n => n.type?.displayName === 'Form').props.onFinish({
    username: 'email@example.invalid', password: 'Synthetic123!',
  })
  return { render, login, requests, store }
}
const otp = tree => nodes(tree).find(n => n.type?.name === 'OTPInput')

test('unenrolled email login presents setup QR before OTP and uses canonical identity to enroll', async () => {
  const h = loginHarness()
  await h.login()
  const tree = h.render()
  assert.equal(h.requests.length, 1)
  assert.deepEqual(h.requests[0], { action: 'setup', username: 'canonical-user', token: 'synthetic-challenge' })
  assert.equal(nodes(tree).find(n => n.type?.displayName === 'QRCode').props.value, 'otpauth://totp/Synthetic')
  assert.equal(otp(tree), undefined, 'no request for a code before the user adds the account')
  assert.equal(h.store.user, null, 'setup does not grant access')
  h.render(); h.render()
  assert.equal(h.requests.length, 1, 'rendering again does not replace the QR secret')
  button(tree, 'I added RiskUW — continue').props.onClick()
  await otp(h.render()).props.onComplete('123456')
  assert.deepEqual(h.requests[1], { action: 'enroll', username: 'canonical-user', token: 'synthetic-challenge', code: '123456' })
  assert.equal(h.store.user.token, 'synthetic-access')
})

test('already-enrolled login verifies the existing authenticator without replacing its secret', async () => {
  const h = loginHarness({ enrolled: true })
  await h.login()
  assert.equal(h.requests.length, 0)
  assert.equal(nodes(h.render()).some(n => n.type?.displayName === 'QRCode'), false)
  await otp(h.render()).props.onComplete('123456')
  assert.deepEqual(h.requests, [{ action: 'verify', username: 'canonical-user', token: 'synthetic-challenge', code: '123456' }])
  assert.equal(h.store.user.token, 'synthetic-access')
})

test('failed setup displays an error with retry rather than requesting an unusable code', async () => {
  let attempts = 0
  const h = loginHarness({ setup: async () => {
    if (++attempts === 1) throw new Error('Synthetic setup failure')
    return { data: { secret: 'SYNTHETIC-ONLY', otpauth_uri: 'otpauth://totp/Synthetic' } }
  } })
  await h.login()
  const tree = h.render()
  assert.equal(otp(tree), undefined)
  assert.equal(nodes(tree).find(n => n.type?.displayName === 'Alert').props.message, 'Synthetic setup failure')
  await button(tree, 'Retry authenticator setup').props.onClick()
  assert.ok(nodes(h.render()).find(n => n.type?.displayName === 'QRCode'))
  assert.equal(h.requests.length, 2)
  assert.equal(h.store.user, null)
})

test('leaving enrollment ignores a late setup response and clears the pending challenge', async () => {
  let finishSetup
  const h = loginHarness({ setup: () => new Promise(resolve => { finishSetup = resolve }) })
  const pending = h.login()
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(otp(h.render()), undefined)
  button(h.render(), 'Use a different account').props.onClick()
  finishSetup({ data: { secret: 'SYNTHETIC-ONLY', otpauth_uri: 'otpauth://totp/Synthetic' } })
  await pending
  assert.equal(h.store.mfaSessionToken, '')
  assert.equal(nodes(h.render()).some(n => n.type?.displayName === 'QRCode'), false)
  assert.ok(nodes(h.render()).find(n => n.type?.displayName === 'Form'))
})

function prepareEvaluation(harness, multi) {
  let tree = harness.render()
  nodes(tree).find(n => n.type === 'select').props.onChange({ target: { value: 'SYN-TERM' } })
  nodes(tree).find(n => n.type?.displayName === 'ICD').props.onChange(options.icd10Codes, options.icd10Debits)
  if (multi) {
    button(harness.render(), '+ Add Benefit / Rider').props.onClick()
    tree = harness.render()
    nodes(tree).filter(n => n.type === 'select')[1].props.onChange({ target: { value: 'SYN-RIDER' } })
  }
  return button(harness.render(), multi ? 'Run Multi-Benefit Evaluation' : 'Run Underwriting Evaluation')
}

test('actual single and multi submit handlers serialize identical complete applicant data', async () => {
  const captures = []
  for (const multi of [false, true]) {
    const h = evaluateHarness()
    await prepareEvaluation(h, multi).props.onClick()
    assert.equal(h.validated(), 1)
    assert.equal(h.requests.length, 1)
    const { mode, payload } = h.requests[0]
    assert.equal(mode, multi ? 'multi' : 'single')
    checkMedical(payload)
    captures.push(payload)
    if (multi) assert.ok(payload.benefits.every(b => b.premium_mode === 'MONTHLY'))
  }
  const single = plain(captures[0]), multi = plain(captures[1])
  for (const key of ['product_type', 'product_code', 'face_amount', 'coverage_term_yrs']) delete single[key]
  delete multi.benefits; delete multi.proposal_ref
  assert.deepEqual(single, multi)
})

test('both submit paths block invalid intake before requesting an evaluation', async () => {
  for (const multi of [false, true]) {
    const h = evaluateHarness(true)
    await prepareEvaluation(h, multi).props.onClick()
    assert.equal(h.requests.length, 0)
    assert.ok(h.notices.some(n => n.level === 'warning'))
  }
})

test('completed evaluation offers New Case and clears the previous intake and result', async () => {
  const h = evaluateHarness()
  await prepareEvaluation(h, false).props.onClick()
  const completed = h.render()
  assert.ok(button(completed, 'New Case'))
  button(completed, 'New Case').props.onClick()
  assert.equal(h.resetCalls(), 1)
  assert.deepEqual(JSON.parse(JSON.stringify(h.setValues.at(-1))), { applicant_ref: '', age: null, gender: null, state: null,
    first_name: '', middle_name: '', last_name: '', email: '', mobile: '', pincode: '',
    address_line1: '', city: '', premium_mode: null, policy_eff: null, use_build: false,
    height_inches: null, weight_lbs: null, tobacco_status: null, tobacco_quit: null,
    use_bp: false, systolic: null, diastolic: null, bp_on_med: false, bp_med_cnt: null,
    diabetes_type: null, diabetes_dx_age: null, a1c: null, heart_condition: null, heart_yrs: null,
    hiv_positive: false, cirrhosis: false, stroke_history: false, kidney_disease: false,
    depression_history: false, dep_hosp: false, epilepsy: false, copd: false, occ_class: null,
    occ_title: '', dui_count: null, major_vio: null, alcohol_drinks_week: null,
    hazardous_activity: false, hazard_types: [], use_labs: false, total_chol: null, hdl: null,
    ldl: null, egfr: null, fh_cardio: false, fh_stroke: false, annual_income: null,
    existing_coverage: null })
  assert.equal(nodes(h.render()).some(n => n.type?.displayName === 'Button' && n.props?.children === 'New Case'), false)
})

let server, client, response, received, navigation
const caseId = '00000000-0000-4000-8000-000000000042'
const otherCaseId = '00000000-0000-4000-8000-000000000043'
before(async () => {
  received = []
  server = createServer(async (req, res) => {
    let body = ''
    for await (const chunk of req) body += chunk
    received.push({ url: req.url, method: req.method, body })
    const reply = response(req)
    res.writeHead(reply.status ?? 200, { 'Content-Type': reply.type ?? 'application/json' })
    res.end(typeof reply.data === 'string' ? reply.data : JSON.stringify(reply.data))
  }).listen(0, '127.0.0.1')
  await once(server, 'listening')
  navigation = { href: '' }
  client = loadTs('src/api/client.ts', {}, {
    localStorage: { getItem: () => null, removeItem: () => {} }, window: { location: navigation },
  })
  client.api.defaults.baseURL = `http://127.0.0.1:${server.address().port}/api`
  client.api.defaults.proxy = false
})
after(async () => { if (server) await new Promise(resolve => server.close(resolve)) })

test('invalid authenticator codes stay on the login form while protected 401s redirect', async () => {
  navigation.href = ''
  response = () => ({ status: 401, data: { detail: 'Invalid or expired code' } })
  for (const action of [
    () => client.authAPI.login('synthetic', 'Synthetic123!'),
    () => client.authAPI.setupMFA('synthetic', 'synthetic-challenge'),
    () => client.authAPI.verifySetupMFA('synthetic', 'synthetic-challenge', '123456'),
    () => client.authAPI.verifyMFA('123456', 'synthetic', 'synthetic-challenge'),
    () => client.authAPI.verifyResetMFA('synthetic-reset', '123456'),
  ]) {
    await assert.rejects(action())
    assert.equal(navigation.href, '', 'authentication error is handled inline')
  }
  await assert.rejects(client.api.get('/workbench/queue'))
  assert.equal(navigation.href, '/login')
})

test('queue and every workbench mutation reject non-2xx, including errors without detail', async () => {
  const { uwAPI, workbenchAPI: wb, apiErrorMessage } = client
  const actions = [
    () => uwAPI.decide({ case_id: '42', outcome: 'REFERRED' }),
    () => uwAPI.requestAPS({ case_id: '42' }),
    ...['assign', 'status', 'notes', 'requirements', 'decision'].map(action =>
      () => wb.post(`/workbench/cases/42/${action}`, {})),
    () => wb.patch('/workbench/requirements/42', { status: 'RECEIVED' }),
    () => uwAPI.evaluateProposal({ applicant_ref: 'SYNTHETIC-ONLY', benefits: [] }),
  ]
  for (const failure of [
    { status: 403, data: { detail: 'Synthetic forbidden action' } },
    { status: 422, data: { detail: [{ msg: 'Synthetic validation failure' }] } },
    { status: 500, data: { error: 'Synthetic server failure' } },
    { status: 502, data: '<html>Synthetic proxy failure</html>', type: 'text/html' },
  ]) {
    response = () => failure
    for (const action of actions) {
      let succeeded = false
      await assert.rejects(action().then(() => { succeeded = true }), err => {
        assert.equal(err.response.status, failure.status)
        assert.equal(typeof apiErrorMessage(err, 'Request failed'), 'string')
        return true
      })
      assert.equal(succeeded, false)
    }
  }
  assert.ok(received.every(r => r.url.startsWith('/api/')))
})

test('queue and workbench success paths accept real 2xx responses', async () => {
  response = () => ({ data: { status: 'recorded' } })
  assert.equal((await client.uwAPI.decide({ case_id: '42' })).data.status, 'recorded')
  assert.equal((await client.workbenchAPI.post('/workbench/cases/42/notes', { note: 'Synthetic' })).status, 'recorded')
  response = () => ({ status: 204, data: '' })
  await client.workbenchAPI.patch('/workbench/requirements/42', { status: 'WAIVED' })
})

function policyResponse(req, policies = [{ id: 'synthetic-policy', case_id: caseId }]) {
  if (req.url === '/api/queue/42') return { data: { id: 42, applicant_ref: 'SYNTHETIC-ONLY', case_id: caseId } }
  if (req.url.startsWith('/api/policy/list?')) {
    const url = new URL(req.url, 'http://synthetic.invalid')
    assert.equal(url.searchParams.get('case_id'), caseId)
    assert.equal(url.searchParams.has('applicant_ref'), false)
    return { data: { policies, total: policies.length } }
  }
  assert.equal(req.url, '/api/policy/synthetic-policy')
  return { data: { policy: { id: 'synthetic-policy', case_id: caseId, modal_premium: 123, maturity_date: '2050-01-02' } } }
}
test('policy lookup follows exact persisted UUID identity and loads full details', async () => {
  response = req => policyResponse(req)
  const policy = await client.policyAPI.forQueueCase('42')
  assert.equal(policy.case_id, caseId)
  assert.equal(policy.modal_premium, 123)
  assert.equal(policy.maturity_date, '2050-01-02')
})

test('no exact policy is distinct from missing case linkage', async () => {
  response = req => policyResponse(req, [])
  assert.equal(await client.policyAPI.forQueueCase('42'), null)
  for (const missing of [null, undefined, '42', 'SYNTHETIC-ONLY']) {
    const previous = received.length
    response = () => ({ data: { id: 42, case_id: missing } })
    await assert.rejects(client.policyAPI.forQueueCase('42'), /not linked/)
    assert.equal(received.length - previous, 1, 'no unfiltered policy request on missing linkage')
  }
})

test('policy lookup rejects ambiguous or mismatched identities instead of picking the first result', async () => {
  for (const policies of [
    [{ id: 'synthetic-policy', case_id: otherCaseId }],
    [{ id: 'one', case_id: caseId }, { id: 'two', case_id: caseId }],
  ]) {
    response = req => policyResponse(req, policies)
    await assert.rejects(client.policyAPI.forQueueCase('42'), /unique exact case match/)
  }
  response = req => req.url === '/api/policy/synthetic-policy'
    ? { data: { policy: { id: 'synthetic-policy', case_id: otherCaseId } } }
    : policyResponse(req)
  await assert.rejects(client.policyAPI.forQueueCase('42'), /does not match/)
})
