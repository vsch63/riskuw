// k6 load test for RiskUW API endpoints
// Run: k6 run --env BASE_URL=http://localhost:8001 --env USERNAME=admin --env PASSWORD=TestPass123! load-tests/k6-api-load-test.js

import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8001';
const USERNAME = __ENV.USERNAME || 'admin';
const PASSWORD = __ENV.PASSWORD || 'TestPass123!';

// Custom metrics
const errorRate = new Rate('errors');
const loginDuration = new Trend('login_duration');
const healthDuration = new Trend('health_duration');
const casesDuration = new Trend('cases_duration');
const productsDuration = new Trend('products_duration');

export const options = {
  stages: [
    { duration: '30s', target: 5 },   // Ramp up to 5 VUs
    { duration: '1m', target: 10 },   // Stay at 10 VUs
    { duration: '30s', target: 20 },  // Ramp up to 20 VUs
    { duration: '1m', target: 20 },   // Stay at 20 VUs
    { duration: '30s', target: 0 },   // Ramp down
  ],
  thresholds: {
    http_req_duration: ['p(95)<1000'], // 95% of requests < 1s
    http_req_failed: ['rate<0.05'],    // Error rate < 5%
    errors: ['rate<0.05'],
    login_duration: ['p(95)<2000'],
    health_duration: ['p(95)<200'],
    cases_duration: ['p(95)<1500'],
    products_duration: ['p(95)<1000'],
  },
};

let authToken = null;

function login() {
  const payload = JSON.stringify({ username: USERNAME, password: PASSWORD });
  const params = { headers: { 'Content-Type': 'application/json' } };
  const start = new Date();
  const res = http.post(`${BASE_URL}/api/auth/login`, payload, params);
  loginDuration.add(new Date() - start);

  const success = check(res, {
    'login status 200': (r) => r.status === 200,
    'login has access_token': (r) => r.json('access_token') !== undefined,
  });

  errorRate.add(!success);

  if (success && res.json('access_token')) {
    authToken = res.json('access_token');
  }
  return success;
}

function authHeaders() {
  return { headers: { 'Authorization': `Bearer ${authToken}` } };
}

export function setup() {
  // Verify API is reachable
  const res = http.get(`${BASE_URL}/health`);
  check(res, { 'health check ok': (r) => r.status === 200 });

  // Initial login
  login();
  return { token: authToken };
}

export default function (data) {
  if (!authToken) {
    if (!login()) {
      sleep(1);
      return;
    }
  }

  const headers = authHeaders();

  // 1. Health check
  let start = new Date();
  let res = http.get(`${BASE_URL}/health`, headers);
  healthDuration.add(new Date() - start);
  errorRate.add(!check(res, { 'health status 200': (r) => r.status === 200 }));

  // 2. List cases (policy_admin_queue)
  start = new Date();
  res = http.get(`${BASE_URL}/api/cases`, headers);
  casesDuration.add(new Date() - start);
  errorRate.add(!check(res, { 'cases status 200': (r) => r.status === 200 }));

  // 3. List products
  start = new Date();
  res = http.get(`${BASE_URL}/api/products`, headers);
  productsDuration.add(new Date() - start);
  errorRate.add(!check(res, { 'products status 200': (r) => r.status === 200 }));

  // 4. Get audit events (with pagination)
  start = new Date();
  res = http.get(`${BASE_URL}/api/audit/events?page=1&page_size=20`, headers);
  errorRate.add(!check(res, { 'audit events status 200': (r) => r.status === 200 }));

  // 5. Get consent metrics (compliance)
  start = new Date();
  res = http.get(`${BASE_URL}/api/compliance/consent/metrics`, headers);
  errorRate.add(!check(res, { 'consent metrics status 200': (r) => r.status === 200 }));

  // 6. Get retention jobs
  start = new Date();
  res = http.get(`${BASE_URL}/api/compliance/retention-jobs`, headers);
  errorRate.add(!check(res, { 'retention jobs status 200': (r) => r.status === 200 }));

  sleep(1);
}

export function teardown(data) {
  // No cleanup needed
}