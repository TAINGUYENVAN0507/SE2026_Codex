import { test } from '@playwright/test'
import { twoTabConflict } from '../two-tab-conflict.js'

test('FE-12/17: two independent tabs resolve a task conflict without losing the draft', async ({
  browser,
  page,
}, info) => {
  await twoTabConflict(browser, page, info, 'task')
})
