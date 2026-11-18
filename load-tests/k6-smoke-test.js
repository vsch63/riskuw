// k6 smoke test for RiskUW API - quick verification
// Run: k6 run --env BASE_URL=http://localhost:8001 --env USERNAME=admin --env PASSWORD=TestPass123! load-tests/k6-smoke-test.js

import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8001';
const USERNAME = __ENV.USERNAME || 'admin';
const PASSWORD = __ENV.PASSWORD || 'TestPass123!';

export const options = {
  vus: 1,
  duration: '30s',
  thresholds: {
    http_req_duration: ['p(95)<2000'],
    http_req_failed: ['rate<0.01'],
  },
};

let authToken = null;

function login() {
  const payload = JSON.stringify({ username: USERNAME, password: PASSWORD });
  const params = { headers: { 'Content-Type': 'application/json' } };
  const res = http.post(`${BASE_URL}/api/auth/login`, payload, params);

  const success = check(res, {
    'login status 200': (r) => r.status === 200,
    'login has access_token': (r) => r.json('access_token') !== undefined,
  });

  if (success && res.json('access_token')) {
    authToken = res.json('access_token');
    return true;
  }
  return false;
}

function authHeaders() {
  return { headers: { 'Authorization': `Bearer ${authToken}` } };
}

export default function () {
  if (!authToken) {
    if (!login()) {
      sleep(1);
      return;
    }
  }

  const headers = authHeaders();

  // Health check
  let res = http.get(`${BASE_URL}/health`, headers);
  check(res, { 'health status 200': (r) => r.status === 200 });

  // Auth verify
  res = http.get(`${BASE_URL}/api/auth/me`, headers);
  check(res, { 'auth/me status 200': (r) => r.status === 200 });

  // Cases list
  res = http.get(`${BASE_URL}/api/cases`, headers);
  check(res, { 'cases status 200': (r) => r.status === 200 });

  // Products list
  res = http.get(`${BASE_URL}/api/products`, headers);
  check(res, { 'products status 200': (r) => r.status === 200 });

  // Audit events
  res = http.get(`${BASE_URL}/api/audit/events?page=1&page_size=10`, headers);
  check(res, { 'audit events status 200': (r) => r.status === 200 });

  // Compliance consent metrics
  res = http.get(`${BASE_URL}/api/compliance/consent/metrics`, headers);
  check(res, { 'consent metrics status 200': (r) => r.status === 200 });

  // Compliance retention jobs
  res = http.get(`${BASE_URL}/api/compliance/retention-jobs`, headers);
  check(res, { 'retention jobs status 200': (r) => r.status === 200 });

  // Rate limit quotas (admin)
  res = http.get(`${BASE_URL}/api/admin/rate-limits`, headers);
  check(res, { 'rate limits status 200': (r) => r.status === 200 });

  sleep(2);
}