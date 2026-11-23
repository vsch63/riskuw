import { Page, expect } from '@playwright/test'

export async function login(page: Page, username: string = 'admin', password: string = 'TestPass123!') {
  await page.goto('/login')
  await page.fill('input[name="username"]', username)
  await page.fill('input[name="password"]', password)
  await page.click('button[type="submit"]')
  await expect(page).toHaveURL(/\/dashboard/)
}

export async function getToken(page: Page) {
  // Extract token from localStorage
  return await page.evaluate(() => localStorage.getItem('access_token'))
}

export async function createCaseViaAPI(page: Page, caseData: any) {
  // Use API to create case for faster test setup
  const token = await getToken(page)
  const response = await page.request.post('http://localhost:8000/api/underwriting/evaluate', {
    data: caseData,
    headers: { 'Authorization': `Bearer ${token}` }
  })
  return response.json()
}

export const HEALTHY_CASE = {
  applicant_ref: `E2E-${Date.now()}`,
  product_code: 'IND-TERM-20',
  age: 35,
  gender: 'MALE',
  state: 'MH',
  face_amount: 1000000,
  coverage_term_yrs: 20,
  tobacco_status: 'NEVER',
  height_inches: 70,
  weight_lbs: 180,
  systolic_bp: 120,
  diastolic_bp: 80,
  diabetes_type: 'NONE',
  heart_condition: 'NONE',
  annual_income: 1200000,
  existing_coverage: 0,
}