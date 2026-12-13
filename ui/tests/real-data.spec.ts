import { expect, test } from '@playwright/test'

test('GPU ve SKY gerçek paket toplamları, mimari ve nesne ilişkisi', async ({ page }, info) => {
  test.skip(!process.env.CORTEX_UI_REAL_PROJECTS, 'Yerel gerçek GPU/SKY girdileri gerekir')
  test.setTimeout(105_000)
  const venues = (await (await page.request.get('/api/v1/projects')).json()).items
  const format = new Intl.NumberFormat('tr-TR')
  for (const code of ['GPU', 'SKY']) {
    await page.setViewportSize({ width: 1920, height: 1000 })
    await page.goto('/#overview')
    const project = venues.find((row: { display_name: string }) => row.display_name === code)
    const choice = page.getByRole('button', { name: 'Proje Seç' })
    await expect(choice).toHaveCount(1)
    const startedAt = Date.now()
    await choice.click()
    await page.getByRole('menuitem', { name: code, exact: true }).click()
    const overview = await (await page.request.get('/api/v1/catalog/overview?project_id=' + project.id)).json()
    const amount = (rows: { count: number }[]) => rows.reduce((sum, row) => sum + row.count, 0)
    const totals = page.getByRole('region', { name: 'Paket toplamları' })
    await expect(totals.locator('dd').nth(0)).toHaveText(format.format(amount(overview.kinds)))
    await expect(totals.locator('dd').nth(1)).toHaveText(format.format(amount(overview.links)))
    expect(amount(overview.kinds)).toBeGreaterThan(100)
    const graph = page.getByRole('region', { name: 'Mimari Harita' }).locator('[data-graph]')
    await expect(graph).toBeVisible()
    expect(await graph.locator('.graph-node').count()).toBeLessThanOrEqual(7)
    expect(await graph.locator('.graph-edge-control').count()).toBeLessThanOrEqual(12)
    await info.attach(code.toLowerCase() + '-grafik-olcumu', { contentType: 'application/json',
      body: JSON.stringify({ elapsed_ms: Date.now() - startedAt, nodes: await graph.locator('.graph-node').count(),
        edges: await graph.locator('.graph-edge-control').count(), objects: amount(overview.kinds), relationships: amount(overview.links) }) })
    await expect(page.getByRole('region', { name: 'İlişki Dağılımı' })).toBeVisible()
    await expect(page.getByRole('region', { name: 'Nesne Türü Dağılımı' })).toBeVisible()
    await expect(page.getByRole('region', { name: 'Kaynak Kapsamı' })).toBeVisible()
    await page.screenshot({ path: info.outputPath(code.toLowerCase() + '-1920.png'), fullPage: true, animations: 'disabled' })

    await page.setViewportSize({ width: 320, height: 880 })
    await page.getByRole('button', { name: 'Koyu Temaya Geç' }).click()
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
    await page.screenshot({ path: info.outputPath(code.toLowerCase() + '-320-koyu.png'), fullPage: true, animations: 'disabled' })
    await page.getByRole('button', { name: 'Açık Temaya Geç' }).click()
    await page.setViewportSize({ width: 1280, height: 880 })
    const nav = page.getByRole('navigation', { name: 'Yönetim Menüleri' })
    await nav.getByRole('link', { name: 'Bilgi Keşfi' }).click()
    const data = await (await page.request.get('/api/v1/catalog?project_id=' + project.id + '&kind=table&limit=16')).json()
    let sample: { entity_id: string; qualified_name: string } | undefined
    for (const item of data.items) {
      const graph = await (await page.request.get('/api/v1/catalog/relations?project_id=' + project.id + '&entity_id=' + item.entity_id)).json()
      if (graph.items.some((edge: { verification_status: string }) => ['VERIFIED', 'CANDIDATE'].includes(edge.verification_status))) {
        sample = item
        break
      }
    }
    expect(Boolean(sample)).toBe(true)
    if (!sample) return
    const search = page.getByRole('textbox', { name: 'Arama Metni' })
    await search.fill(sample.qualified_name)
    await search.press('Enter')
    const chosen = page.getByRole('row').filter({ has: page.getByText(sample.qualified_name, { exact: true }) }).first()
    await chosen.getByRole('button', { name: 'Görüntüle' }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog.locator('[data-graph]')).toBeVisible()
    const edge = dialog.locator('.graph-edge-control').first()
    await edge.focus()
    await edge.press('Enter')
    const proof = dialog.getByRole('list', { name: 'İlişki Kaynak Kanıtları' })
    await expect(proof).toContainText(/Satır|Sayfa|JSON konumu|XML/)
    await proof.scrollIntoViewIfNeeded()
    await page.screenshot({ path: info.outputPath(code.toLowerCase() + '-bilgi-kesfi.png'), animations: 'disabled' })
    if (code === 'GPU') {
      await page.setViewportSize({ width: 320, height: 880 })
      const box = await dialog.boundingBox()
      expect(box!.x).toBeGreaterThanOrEqual(0)
      expect(box!.x + box!.width).toBeLessThanOrEqual(320)
      await expect(proof).toBeVisible()
    }
    await page.keyboard.press('Escape')
    await expect(dialog).toHaveCount(0)
  }
})

test('gerçek yerel klasör girdisi arayüzden iş ve kısmi paket üretir', async ({ page }, info) => {
  test.skip(!process.env.CORTEX_UI_REAL_SMALL_SQL, 'Tek dosyalık gerçek kaynak gerekli')
  test.setTimeout(90_000)
  await page.goto('/#sources')
  const folder = await (await page.request.get('/__browser_test__/folder')).json()
  await page.getByRole('button', { name: 'Kaynak Ekle', exact: true }).click()
  const form = page.getByRole('dialog', { name: 'Kaynak Ekle' })
  await form.getByLabel('Kaynak Türü').click()
  await page.getByRole('option', { name: 'Yerel Klasör', exact: true }).click()
  await form.getByLabel('Yerel Klasör Yolu').fill(folder.path)
  await form.getByLabel('Kaynak Adı (isteğe bağlı)').fill('Tek Dosyalık Kabul Kaynağı')
  await form.getByRole('button', { name: 'Klasöre Erişimi Kontrol Et' }).click()
  await expect(form.getByText('Kaynağa erişildi.', { exact: true })).toBeVisible()
  await page.screenshot({ path: info.outputPath('klasor-kaynagi.png'), animations: 'disabled' })
  await form.getByRole('button', { name: 'Kaydet', exact: true }).click()
  const row = page.getByRole('row').filter({ hasText: 'Tek Dosyalık Kabul Kaynağı' })
  await expect(row).toContainText('Taranmadı')
  await row.getByRole('button', { name: 'Tara', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Kısmi Tarama', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Sonucu İncele' })).toBeVisible({ timeout: 60_000 })
  await expect(page.getByRole('region', { name: 'Seçili Tarama' })).toContainText('Tek Dosyalık Kabul Kaynağı')
  await page.getByRole('button', { name: 'Sonucu İncele' }).click()
  await expect(page.getByText('Yalnız bu tarama işinin kapsadığı kaynaklar gösteriliyor.')).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: /Tablo|Kolon/ }).first()).toBeVisible()
  await page.screenshot({ path: info.outputPath('gercek-kismi-sonuc.png'), animations: 'disabled' })
})

test('güvenilir LiteLLM geçidinin küçük tarayıcı bağlantı denemesi', async ({ page }, info) => {
  test.skip(!process.env.CORTEX_UI_USE_EXISTING_GATEWAY, 'Canlı geçit denemesi bu koşuma dahil değil')
  test.setTimeout(80_000)
  await page.goto('/#settings')
  const settings = page.getByRole('region', { name: 'LiteLLM', exact: true })
  const response = page.waitForResponse(event => event.url().endsWith('/settings/litellm/test')
    && event.request().method() === 'POST', { timeout: 66_000 })
  await settings.getByRole('button', { name: 'Bağlantıyı Test Et' }).click()
  const result = await response
  expect(result.ok()).toBe(true)
  const details = await result.json()
  const status = details.status
  expect(typeof status).toBe('string')
  expect(status).not.toBe('NOT_RUN')
  await info.attach('canli-litellm-sonucu', { body: JSON.stringify({ status, checks: details.checks, listing_status: details.listing_status }), contentType: 'application/json' })
  await expect(settings.getByLabel('Management API Key')).toHaveValue('')
  const gitRequest = page.waitForResponse(event => event.url().endsWith('/settings/bitbucket/test')
    && event.request().method() === 'POST', { timeout: 33_000 })
  await page.getByRole('region', { name: 'Bitbucket', exact: true }).getByRole('button', { name: 'Bağlantıyı Test Et' }).click()
  const bitbucket = await gitRequest
  expect(bitbucket.ok()).toBe(true)
  const bitbucketStatus = (await bitbucket.json()).status
  expect(typeof bitbucketStatus).toBe('string')
  await info.attach('canli-bitbucket-sonucu', { body: JSON.stringify({ status: bitbucketStatus }), contentType: 'application/json' })
})

test('küçük model destekli worker denemesi', async ({ page }, info) => {
  test.skip(!process.env.CORTEX_UI_LIVE_BUILD || !process.env.CORTEX_UI_USE_EXISTING_GATEWAY
    || Boolean(process.env.CORTEX_UI_REAL_PROJECTS), 'Yalnız tek dosyalı sentetik canlı geçit denemesi')
  test.setTimeout(120_000)
  await page.goto('/#sources')
  const source = page.getByRole('row').filter({ hasText: 'ddl.sql' })
  await source.getByRole('button', { name: 'Tara', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Sonucu İncele' })).toBeVisible({ timeout: 95_000 })
  const job = new URLSearchParams(new URL(page.url()).hash.split('?')[1]).get('job')
  const result = await (await page.request.get('/api/v1/jobs/' + job + '/model-calls')).json()
  expect(result.items).toHaveLength(5)
  expect(result.items.every((entry: { status: string }) => entry.status === 'SUCCEEDED')).toBe(true)
  await page.getByRole('tab', { name: 'Model Kullanımı' }).click()
  await expect(page.getByRole('region', { name: 'Model Kullanımı Özeti' })).toBeVisible()
  await page.getByText('Teknik Deneme Ayrıntıları', { exact: true }).click()
  await expect(page.getByRole('region', { name: 'Model Denemeleri' }).getByRole('row')).toHaveCount(6)
  await page.screenshot({ path: info.outputPath('model-kullanimi.png'), animations: 'disabled' })
  await info.attach('canli-worker-denemesi', { contentType: 'application/json', body: JSON.stringify({
    calls: result.items.length, cost_known: result.items.filter((entry: { cost_nano_usd?: number }) => typeof entry.cost_nano_usd === 'number').length,
  }) })
})
