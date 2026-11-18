// k6 stress test for RiskUW API - find breaking point
// Run: k6 run --env BASE_URL=http://localhost:8001 --env USERNAME=admin --env PASSWORD=TestPass123! load-tests/k6-stress-test.js

import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8001';
const USERNAME = __ENV.USERNAME || 'admin';
const PASSWORD = __ENV.PASSWORD || 'TestPass123!';

const errorRate = new Rate('errors');
const loginDuration = new Trend('login_duration');
const apiDuration = new Trend('api_duration');

export const options = {
  stages: [
    { duration: '1m', target: 10 },   // Ramp up
    { duration: '2m', target: 25 },   // Stress
    { duration: '2m', target: 50 },   // More stress
    { duration: '2m', target: 100 },  // Peak
    { duration: '2m', target: 100 },  // Sustain peak
    { duration: '1m', target: 0 },    // Ramp down
  ],
  thresholds: {
    http_req_duration: ['p(99)<5000'], // 99% < 5s under stress
    http_req_failed: ['rate<0.10'],    // Error rate < 10% under stress
    errors: ['rate<0.10'],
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
  const endpoints = [
    { name: 'health', url: '/health' },
    { name: 'cases', url: '/api/cases' },
    { name: 'products', url: '/api/products' },
    { name: 'audit', url: '/api/audit/events?page=1&page_size=20' },
    { name: 'consent-metrics', url: '/api/compliance/consent/metrics' },
    { name: 'retention-jobs', url: '/api/compliance/retention-jobs' },
  ];

  // Pick random endpoint
  const endpoint = endpoints[Math.floor(Math.random() * endpoints.length)];
  const start = new Date();
  const res = http.get(`${BASE_URL}${endpoint.url}`, headers);
  apiDuration.add(new Date() - start);

  errorRate.add(!check(res, {
    [`${endpoint.name} status 200`]: (r) => r.status === 200,
  }));

  sleep(Math.random() * 2); // 0-2s think time
}

export function teardown(data) {}