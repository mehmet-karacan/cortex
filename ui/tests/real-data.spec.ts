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
    await expect(totals.locator('dd').nth(1)).toHaveText(format.format(amount(overview.kinds)))
    await expect(totals.locator('dd').nth(2)).toHaveText(format.format(amount(overview.links)))
    expect(amount(overview.kinds)).toBeGreaterThan(100)
    const graph = page.getByRole('region', { name: 'Mimari Harita' }).locator('[data-graph]')
    await expect(graph).toBeVisible()
    expect(await graph.locator('.graph-node').count()).toBeLessThanOrEqual(7)
    expect(await graph.locator('.graph-edge-control').count()).toBeLessThanOrEqual(12)
    await info.attach(code.toLowerCase() + '-grafik-olcumu', { contentType: 'application/json',
      body: JSON.stringify({ elapsed_ms: Date.now() - startedAt, nodes: await graph.locator('.graph-node').count(),
        edges: await graph.locator('.graph-edge-control').count(), objects: amount(overview.kinds), relationships: amount(overview.links) }) })
    await expect(page.getByRole('region', { name: 'Teknoloji Dağılımı' })).toBeVisible()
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
    await nav.getByRole('link', { name: 'Genel Bakış' }).click()
    await page.getByRole('button', { name: 'Nesne Ara' }).click()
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
    const chosen = page.getByRole('region', { name: 'Arama Sonuçları' })
      .getByRole('button').filter({ has: page.getByText(sample.qualified_name, { exact: true }) }).first()
    await chosen.click()
    const dialog = page.getByRole('article', { name: 'Seçili Nesne' })
    await expect(dialog.locator('[data-graph]')).toBeVisible()
    const edge = dialog.locator('.graph-edge-control').first()
    await edge.focus()
    await edge.press('Enter')
    await dialog.getByRole('button', { name: 'İlişki Kaynak Kanıtları' }).click()
    const proof = page.getByRole('dialog', { name: 'İlişki Kaynak Kanıtları' })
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
  }
})

test('GPU gerçek ODI 11g exportu paket ve yetkili kanıt üretir', async ({ page }, info) => {
  test.skip(!process.env.CORTEX_UI_REAL_PROJECTS || !process.env.CORTEX_UI_REAL_ODI,
    'Yerel GPU ODI 11g exportu gerekir')
  test.setTimeout(75_000)

  const projects = (await (await page.request.get('/api/v1/projects')).json()).items
  const gpu = projects.find((row: { code: string }) => row.code === 'gpu')
  const sky = projects.find((row: { code: string }) => row.code === 'sky')
  const projectQuery = '?project_id=' + gpu.id
  const overview = await (await page.request.get('/api/v1/catalog/overview' + projectQuery)).json()
  const skyOverview = await (await page.request.get('/api/v1/catalog/overview?project_id=' + sky.id)).json()
  const odiSource = overview.sources.find((row: { kind: string }) => row.kind === 'odi_export')
  const technology = overview.technologies.find((row: { component_id: string; parser: string }) =>
    row.component_id === 'odi' && /^odi-11g-/.test(row.parser))

  expect(odiSource?.parsed_files).toBe(1)
  expect(technology?.count).toBe(1)
  expect(skyOverview.sources.some((row: { kind: string }) => row.kind === 'odi_export')).toBe(false)

  const jobList = await (await page.request.get('/api/v1/jobs' + projectQuery)).json()
  const job = jobList.items.find((row: { source_names: string[] }) => row.source_names.includes('odi.xml'))
  expect(job?.status).toBe('SUCCEEDED')
  const ledger = await (await page.request.get('/api/v1/jobs/' + job.id + '/model-calls')).json()
  expect(ledger.items).toHaveLength(0)

  const response = await page.request.get('/api/v1/catalog' + projectQuery + '&component=odi&kind=odi_mapping')
  expect(response.ok()).toBe(true)
  const { items } = await response.json() as { items: { entity_id: string }[] }
  let sample: { entity: string; relation: string; evidence: string } | undefined
  for (const item of items.slice(0, 8)) {
    const relations = await (await page.request.get('/api/v1/catalog/relations' + projectQuery +
      '&entity_id=' + item.entity_id)).json()
    const edge = relations.items.find((link: { kind: string; verification_status: string; evidence_ids: string[] }) =>
      link.kind === 'reads_physical' && link.verification_status === 'VERIFIED' && link.evidence_ids.length > 0)
    if (edge) {
      sample = { entity: item.entity_id, relation: edge.id, evidence: edge.evidence_ids[0] }
      break
    }
  }
  if (!sample) throw new Error('Doğrulanmış fiziksel ODI okuması bulunamadı.')

  await page.goto('/#overview?detail=1&component=odi&kind=odi_mapping&entity=' + sample.entity + '&relation=' + sample.relation)
  const graph = page.getByRole('article', { name: 'Seçili Nesne' })
  await expect(graph.locator('[data-graph]')).toBeVisible()
  const proofId = sample.evidence
  const responseForProof = page.waitForResponse(value => {
    const url = new URL(value.url())
    return url.pathname.endsWith('/catalog/evidence') && (url.searchParams.get('ids') ?? '').split(',').includes(proofId)
  })
  const proofButton = graph.getByRole('button', { name: 'İlişki Kaynak Kanıtları' })
  await proofButton.focus()
  await proofButton.press('Enter')
  const proof = page.getByRole('dialog', { name: 'İlişki Kaynak Kanıtları' })
  await expect(proof).toContainText(/XML/)
  expect((await (await responseForProof).json()).items.some((item: { evidence_id: string }) => item.evidence_id === proofId)).toBe(true)
  const objects = overview.kinds.filter((row: { component_id: string }) => row.component_id === 'odi')
    .reduce((sum: number, row: { count: number }) => sum + row.count, 0)
  const links = overview.links.filter((row: { origin: string; target: string; verification_status: string }) =>
    (row.origin === 'odi' || row.target === 'odi') && row.verification_status === 'VERIFIED')
    .reduce((sum: number, row: { count: number }) => sum + row.count, 0)
  expect(objects).toBeGreaterThan(0)
  expect(links).toBeGreaterThan(0)
  await info.attach('gpu-odi-11g-olcum.json', { contentType: 'application/json',
    body: JSON.stringify({ parser: technology.parser, odiObjects: objects, verifiedOdiLinks: links,
      parsedFiles: odiSource.parsed_files, sourceStatus: odiSource.status, modelCalls: ledger.items.length }) })
})

test('gerçek yerel klasör girdisi arayüzden iş ve kısmi paket üretir', async ({ page }, info) => {
  test.skip(!process.env.CORTEX_UI_REAL_SMALL_SQL, 'Tek dosyalık gerçek kaynak gerekli')
  test.setTimeout(90_000)
  await page.goto('/#sources')
  const folder = await (await page.request.get('/__browser_test__/folder')).json()
  const projects = (await (await page.request.get('/api/v1/projects')).json()).items
  const gpu = projects.find((row: { code: string }) => row.code === 'gpu')
  const created = await page.request.post('/api/v1/sources', {
    headers: { Origin: new URL(page.url()).origin },
    data: { project_id: gpu.id, kind: 'local_folder', folder_path: folder.path,
      display_name: 'Tek Dosyalık Kabul Kaynağı', auto_build: false, required_for_publish: true },
  })
  expect(created.status()).toBe(201)
  await page.reload()
  const row = page.getByRole('row').filter({ hasText: 'Tek Dosyalık Kabul Kaynağı' })
  await expect(row).toContainText('Bilinmiyor')
  await row.getByRole('button', { name: 'Tara', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Kısmi Tarama', exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Üretilen Bilgileri İncele' })).toBeVisible({ timeout: 60_000 })
  await expect(page.getByRole('region', { name: 'Seçili Tarama' })).toContainText('Tek Dosyalık Kabul Kaynağı')
  await page.getByRole('button', { name: 'Üretilen Bilgileri İncele' }).click()
  await expect(page.getByText('Yalnız bu tarama işinin kapsadığı kaynaklar gösteriliyor.')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Arama Sonuçları' }).getByRole('button').first()).toBeVisible()
  await page.screenshot({ path: info.outputPath('gercek-kismi-sonuc.png'), animations: 'disabled' })
})

test('güvenilir LiteLLM geçidinin küçük tarayıcı bağlantı denemesi', async ({ page }, info) => {
  test.skip(!process.env.CORTEX_UI_USE_EXISTING_GATEWAY, 'Canlı geçit denemesi bu koşuma dahil değil')
  test.setTimeout(80_000)
  await page.goto('/#settings')
  const settings = page.getByRole('region', { name: 'LiteLLM', exact: true })
  const response = page.waitForResponse(event => event.url().endsWith('/settings/models/refresh')
    && event.request().method() === 'POST')
  await settings.getByRole('button', { name: 'Modelleri Getir' }).click()
  const result = await response
  expect(result.ok()).toBe(true)
  const catalog = await result.json()
  expect(catalog.models.length).toBeGreaterThan(0)
  await expect(settings.getByLabel('Management API Key')).toHaveValue('')
  await info.attach('canli-litellm-katalog', { body: JSON.stringify({
    metadata_status: catalog.metadata_status, models: catalog.models.length,
  }), contentType: 'application/json' })
})

test('küçük model destekli worker denemesi', async ({ page }, info) => {
  test.skip(!process.env.CORTEX_UI_LIVE_BUILD || !process.env.CORTEX_UI_USE_EXISTING_GATEWAY
    || Boolean(process.env.CORTEX_UI_REAL_PROJECTS), 'Yalnız tek dosyalı sentetik canlı geçit denemesi')
  test.setTimeout(120_000)
  await page.goto('/#settings')
  const listing = page.waitForResponse(event => event.url().endsWith('/settings/models/refresh') &&
    event.request().method() === 'POST')
  await page.getByRole('button', { name: 'Modelleri Getir' }).click()
  const resultList = await listing
  expect(resultList.ok()).toBe(true)
  await page.getByRole('link', { name: 'Kaynaklar', exact: true }).click()
  const source = page.getByRole('row').filter({ hasText: 'ddl.sql' })
  await source.getByRole('button', { name: 'Tara', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Üretilen Bilgileri İncele' })).toBeVisible({ timeout: 95_000 })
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
