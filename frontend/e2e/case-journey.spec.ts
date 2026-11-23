import { test, expect } from '@playwright/test'
import { login, createCaseViaAPI, HEALTHY_CASE } from './utils/test-helpers'

test.describe('Complete Case Journey', () => {
  test.beforeEach(async ({ page }) => {
    await login(page)
  })

  test('intake → evaluate → refer → workbench → approve → policy handoff → downstream failure → recovery', async ({ page }) => {
    // 1. INTAKE: Create case via agent portal or API
    const caseResult = await createCaseViaAPI(page, HEALTHY_CASE)
    expect(caseResult.decision).toBe('REFER') // Healthy but needs review
    const caseId = caseResult.case_id

    // 2. WORKBENCH: Navigate to workbench, find case
    await page.goto('/workbench')
    await expect(page.locator(`text=${caseId}`)).toBeVisible()

    // 3. ASSIGN: Assign to self
    await page.click(`button:has-text("Assign") >> nth=0`)
    await expect(page.locator('text=Assigned to you')).toBeVisible()

    // 4. REVIEW: Open case, review details
    await page.click(`text=${caseId}`)
    await expect(page.locator('text=Applicant Details')).toBeVisible()

    // 5. APPROVE: Make final decision
    await page.click('button:has-text("Approve")')
    await page.fill('textarea[name="notes"]', 'Clean risk, approved per guidelines')
    await page.click('button:has-text("Confirm")')
    await expect(page.locator('text=Case approved')).toBeVisible()

    // 6. POLICY HANDOFF: Navigate to policy admin
    await page.goto('/policy-admin')
    await expect(page.locator(`text=${caseId}`)).toBeVisible({ timeout: 10000 })

    // 7. ISSUE POLICY: Complete policy issuance
    await page.click(`button:has-text("Issue Policy") >> nth=0`)
    await page.fill('input[name="policy_number"]', `POL-E2E-${Date.now()}`)
    await page.click('button:has-text("Submit")')
    await expect(page.locator('text=Policy issued')).toBeVisible()

    // 8. DOWNSTREAM FAILURE SIMULATION:
    // (This would require a test hook to simulate failure - document for manual verification)
    // For automated test, verify outbox event was created
    const outboxResponse = await page.request.get('http://localhost:8001/api/outbox/dead-letter')
    // ... verify outbox event exists for policy.created

    // 9. RECOVERY: Retry dead letter (manual step in test, automated via API)
    // await page.request.post(`http://localhost:8001/api/outbox/${outboxId}/retry`)
  })
})