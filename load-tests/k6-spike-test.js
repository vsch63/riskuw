// k6 spike test for RiskUW API - sudden traffic bursts
// Run: k6 run --env BASE_URL=http://localhost:8001 --env USERNAME=admin --env PASSWORD=TestPass123! load-tests/k6-spike-test.js

import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8001';
const USERNAME = __ENV.USERNAME || 'admin';
const PASSWORD = __ENV.PASSWORD || 'TestPass123!';

const errorRate = new Rate('errors');
const spikeDuration = new Trend('spike_duration');

export const options = {
  stages: [
    { duration: '30s', target: 5 },    // Baseline
    { duration: '10s', target: 100 },  // Spike! (20x)
    { duration: '30s', target: 100 },  // Sustain spike
    { duration: '10s', target: 5 },    // Drop
    { duration: '30s', target: 5 },    // Recover
    { duration: '10s', target: 100 },  // Second spike
    { duration: '30s', target: 100 },
    { duration: '10s', target: 0 },    // End
  ],
  thresholds: {
    http_req_duration: ['p(99)<10000'], // Allow higher latency during spike
    http_req_failed: ['rate<0.15'],     // Allow higher error rate during spike
    errors: ['rate<0.15'],
  },
}

let authToken = null;

function login() {
  const payload = JSON.stringify({ username: USERNAME, password: PASSWORD });
  const params = { headers: { 'Content-Type': 'application/json' } };
  const res = http.post(`${BASE_URL}/api/auth/login`, payload, params);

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
  const endpoints = ['/health', '/api/cases', '/api/products', '/api/audit/events?page=1&page_size=10'];
  const url = `${BASE_URL}${endpoints[Math.floor(Math.random() * endpoints.length)]}`;

  const start = new Date();
  const res = http.get(url, headers);
  spikeDuration.add(new Date() - start);

  errorRate.add(!check(res, { 'status 200': (r) => r.status === 200 }));

  sleep(Math.random() * 0.5); // Very short think time during spike
}

export function teardown(data) {}