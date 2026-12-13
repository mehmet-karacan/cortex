import { expect, test } from '@playwright/test'

test.skip(Boolean(process.env.CORTEX_UI_REAL_PROJECTS), 'Sentetik tarayıcı regresyonu')

test('artımlı güncelleme değişiklik yokken önceki aday paketi açar', async ({ page }) => {
  await page.goto('/#jobs')
  const projects = (await (await page.request.get('/api/v1/projects')).json()).items
  const project = projects.find((row: { code: string }) => row.code === 'gpu')
  const baseline = await page.request.post('/api/v1/jobs', {
    headers: { Origin: new URL(page.url()).origin },
    data: { project_id: project.id, selection: 'all', build_mode: 'reuse_validated_cache', structural_only: true },
  })
  expect(baseline.status()).toBe(202)
  const job = (await baseline.json()).id
  await expect.poll(async () => (await (await page.request.get('/api/v1/jobs/' + job)).json()).status).toBe('SUCCEEDED')

  await page.getByRole('button', { name: 'Derle', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Taramayı Başlat' })
  await dialog.getByRole('combobox', { name: 'Kaynaklar' }).click()
  await page.getByText('ddl.sql · DDL Export', { exact: true }).click()
  const mode = dialog.getByRole('combobox', { name: 'Derleme Türü' })
  await mode.click()
  await page.getByText('Artımlı Güncelle', { exact: true }).click()
  await dialog.getByRole('combobox', { name: 'Analiz Modu' }).click()
  await page.getByText('Yapısal derleme', { exact: true }).click()
  const posted = page.waitForRequest(request => request.method() === 'POST' && new URL(request.url()).pathname === '/api/v1/jobs')
  await dialog.getByRole('button', { name: 'Taramayı Başlat' }).click()
  expect((await posted).postDataJSON().build_mode).toBe('incremental')
  const report = page.getByRole('region', { name: 'Artımlı Güncelleme' })
  await expect(report).toContainText('Kaynak ve iş politikası değişmedi.')
  await report.getByRole('button', { name: 'Önceki Paketi İncele' }).click()
  await expect(page).toHaveURL(new RegExp('#catalog\\?job=' + job))
})

test('dört iş ekranı, sol menüde ayarlar ve ayrıntıda dört audit alanı', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('navigation').getByRole('link')).toHaveCount(5)
  for (const title of ['Genel Bakış', 'Kaynaklar', 'Derlemeler', 'Bilgi Keşfi']) {
    await page.getByRole('navigation').getByRole('link', { name: title }).click()
    await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
  }
  await page.getByRole('navigation').getByRole('link', { name: 'Ayarlar' }).click()
  await expect(page.getByRole('heading', { name: 'Ayarlar', exact: true })).toBeVisible()
  await page.getByRole('navigation').getByRole('link', { name: 'Kaynaklar' }).click()
  await expect(page.getByText('ddl.sql', { exact: true })).toBeVisible()
  const meaning = ['created_by', 'created_at', 'updated_by', 'updated_at']
  await expect(page.getByRole('table')).toBeVisible()
  await expect(page.getByRole('radio')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Proje Seç' })).toHaveCount(1)
  await expect(page.getByRole('menuitem', { name: 'Yeni Proje' })).toHaveCount(0)
  await expect(page.getByRole('columnheader', { name: 'Oluşturulma Zamanı' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Görüntüle' }).click()
  for (const key of meaning) await expect(page.getByRole('dialog').locator('[data-meaning="' + key + '"]')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.getByRole('button', { name: 'Proje Seç' }).click()
  await page.getByRole('menuitem', { name: 'SKY' }).click()
  await expect(page.getByText('Kayıt bulunamadı')).toBeVisible()
  await expect(page.getByText('ddl.sql', { exact: true })).toHaveCount(0)
})

test('tarama akışı, aday mimari haritası ve proje izolasyonu', async ({ page }, info) => {
  test.setTimeout(90_000)
  await page.goto('/#jobs')
  await page.getByRole('button', { name: 'Derle', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('combobox', { name: 'Kaynaklar' }).click()
  await page.getByText('ddl.sql · DDL Export', { exact: true }).click()
  await dialog.getByRole('button', { name: 'Taramayı Başlat' }).click()
  await expect(page).toHaveURL(/#jobs\?job=/)
  const gpuJob = new URLSearchParams(new URL(page.url()).hash.split('?')[1]).get('job')
  expect(gpuJob).toBeTruthy()
  const progress = page.getByRole('region', { name: 'Tarama Akışı' })
  await expect(progress).toBeVisible()
  await expect(progress.getByRole('status').first()).toBeVisible()
  await expect(progress.getByRole('list', { name: 'Son derleme olayları' })).toBeHidden()
  await progress.getByText('Derleme Olayları', { exact: true }).click()
  const events = progress.getByRole('list', { name: 'Son derleme olayları' })
  await expect(events.getByText('İş tamamlandı.', { exact: true })).toBeVisible({ timeout: 60_000 })
  await expect(events.getByText(/1 dosya.*envantere alındı/)).toBeVisible()
  await expect(events.getByText('Kaynaklar ayrıştırılıyor ve kanıtlar çıkarılıyor.')).toBeVisible()
  await expect(events.getByText('Metin arama indeksi oluşturuluyor.')).toBeVisible()
  await expect(events.getByText('Paket bütünlüğü ve kanıt bağlantıları doğrulanıyor.')).toBeVisible()
  await page.getByRole('tab', { name: 'Model Kullanımı' }).click()
  if (process.env.CORTEX_BUILD_MODEL_MAX_NANO_USD) {
    await expect(page.getByRole('row').filter({ hasText: 'Embedding-IT' })).toHaveCount(1)
    await expect(page.getByRole('row').filter({ hasText: 'Qwen3.8-27B-IT' })).toHaveCount(2)
    await expect(page.getByRole('row').filter({ hasText: 'DeepSeek-V4.1-Flash-IT' })).toHaveCount(2)
  } else {
    await expect(page.getByText('Bu işte model çağrısı kaydedilmedi.')).toBeVisible()
  }
  await page.getByRole('link', { name: 'Genel Bakış' }).click()
  await expect(page.getByRole('region', { name: 'Paket toplamları' })).toContainText(/Teknik Nesne\s*2/)
  await expect(page.getByRole('region', { name: 'Teknoloji Dağılımı' })).toBeVisible()
  await page.getByText('İlişki Türleri', { exact: true }).click()
  await expect(page.getByRole('region', { name: 'İlişki Dağılımı' })).toContainText('İçerir 1')
  const readiness = page.getByRole('region', { name: 'Bilgi Hazırlığı' })
  await expect(readiness.locator('.readiness-grid > li')).toHaveCount(4)
  await expect(readiness).toContainText('1 / 1 dosya')
  const expand = page.getByRole('button', { name: 'Haritayı Genişlet' })
  await expand.press('Enter')
  await expect(page.getByRole('dialog', { name: 'Mimari Harita' }).locator('[data-graph]')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(expand).toBeFocused()
  await page.screenshot({ path: info.outputPath('genel-bakis-1280.png'), fullPage: true })
  await page.setViewportSize({ width: 320, height: 900 })
  await page.getByRole('button', { name: 'Koyu Temaya Geç' }).click()
  await expect(page.getByRole('navigation').getByRole('link', { name: 'Kaynaklar' })).toHaveCSS('color', 'rgb(238, 243, 250)')
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.screenshot({ path: info.outputPath('genel-bakis-320-koyu.png'), fullPage: true, animations: 'disabled' })
  await page.setViewportSize({ width: 1280, height: 900 })
  const edge = page.getByRole('region', { name: 'Mimari Harita' }).locator('.graph-edge-control').first()
  await edge.press('Enter')
  await page.getByRole('button', { name: 'Kanıtı İncele' }).click()
  const relation = page.getByRole('region', { name: 'Seçili İlişki' })
  await expect(relation).toContainText('İçerir')
  await expect(page.getByRole('textbox', { name: 'Arama Metni' })).toHaveValue('GPU.DEMO')
  await relation.getByRole('button', { name: 'İlişki Kaynak Kanıtları' }).click()
  await expect(page.getByRole('dialog', { name: 'İlişki Kaynak Kanıtları' }).locator('pre')).toHaveCount(1)
  await page.keyboard.press('Escape')
  await page.getByRole('link', { name: 'Genel Bakış' }).click()
  await page.getByRole('button', { name: 'Bilgi Keşfinde Aç' }).click()
  await expect(page).toHaveURL(/#catalog\?component=db$/)
  const matches = page.getByRole('region', { name: 'Arama Sonuçları' })
  await matches.getByRole('button', { name: /^GPU[.]DEMO / }).click()
  await expect(page.getByRole('region', { name: 'Doğrudan ilişkiler' })).toContainText('GPU.DEMO.ID')
  const detail = page.getByRole('article', { name: 'Seçili Nesne' })
  const openProof = detail.getByRole('button', { name: 'Kaynak Kanıtları', exact: true })
  await openProof.press('Enter')
  const proof = page.getByRole('dialog', { name: 'Kaynak Kanıtları', exact: true })
  await expect(proof.getByText(/^ddl[.]sql · Satır/).first()).toBeVisible()
  await expect(proof.locator('pre')).toHaveCount(1)
  await page.keyboard.press('Escape')
  await expect(proof).toHaveCount(0)
  await expect(openProof).toBeFocused()
  await page.getByRole('button', { name: 'Proje Seç' }).click()
  await page.getByRole('menuitem', { name: 'SKY' }).click()
  await expect(page).toHaveURL(/#catalog$/)
  await expect(page.getByText('İncelenebilir bilgi paketi bulunamadı.')).toBeVisible()
  await expect(page.getByText('GPU.DEMO', { exact: true })).toHaveCount(0)
  await page.goto('/#jobs/usage?job=' + gpuJob)
  await expect(page.getByRole('alert')).toContainText('Bu işlem için yetkiniz yok.')
  await expect(page.getByRole('region', { name: 'Model Kullanımı Özeti' })).toHaveCount(0)
})

test('320 pikselde sayfa taşmaz, koyu tema ve filtre çalışır', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 850 })
  await page.goto('/#sources')
  await expect(page.getByText('ddl.sql', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.getByRole('button', { name: 'Koyu Temaya Geç' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByRole('button', { name: 'Filtreler', exact: true }).click()
  await page.getByRole('textbox', { name: 'Arama Metni' }).fill('mevcut olmayan kaynak')
  await page.getByRole('textbox', { name: 'Arama Metni' }).press('Enter')
  await expect(page.getByText('Kayıt bulunamadı')).toBeVisible()
  await page.getByRole('button', { name: 'Kaynak Ekle' }).click()
  await expect(page.getByRole('dialog').getByLabel('Kaynak Türü')).toBeVisible()
})

test('canlı tarama ilerlemesi geçmiş tablosunda yalnız ilgili işe yansır', async ({ page }) => {
  const job = { id: 'live-test', last_event_id: 2, status: 'QUEUED', stage: 'snapshot',
    completed_units: 0, total_units: null, created_at: '2026-01-01T08:00:00Z' }
  await page.route('**/api/v1/jobs?*', route => route.fulfill({ json: {
    items: [job, { ...job, id: 'waiting-test' }], next_cursor: null,
  } }))
  await page.route('**/api/v1/jobs/live-test?*', route => route.fulfill({ json: {
    ...job, project_id: new URL(route.request().url()).searchParams.get('project_id'),
  } }))
  const event = { id: 3, event_type: 'progress', stage: 'verification', status: 'RUNNING',
    completed_units: 7, total_units: 9, emitted_at: '2026-01-01T08:00:01Z', message: 'Doğrulama başladı.' }
  await page.route('**/api/v1/jobs/live-test/events', route => route.fulfill({ contentType: 'text/event-stream',
    body: `id: 3\nevent: progress\ndata: ${JSON.stringify(event)}\n\n` }))

  await page.goto('/#jobs?job=live-test')
  await expect(page.getByRole('region', { name: 'Tarama Akışı' }).getByRole('status')).toContainText('Bağımsız Doğrulama')
  const history = page.getByRole('table').filter({ has: page.getByRole('columnheader', { name: 'Kaynak Kapsamı' }) })
  const running = history.getByRole('row').filter({ hasText: 'Çalışıyor' })
  await expect(running).toHaveCount(1)
  await expect(history.getByRole('row').filter({ hasText: 'Sırada' })).toHaveCount(1)
  await running.getByRole('button', { name: 'Görüntüle' }).click()
  const detail = page.getByRole('dialog', { name: 'Kayıt Ayrıntısı' })
  await expect(detail.locator('[data-field="completed_units"] dd')).toHaveText('7')
  await expect(detail.locator('[data-field="total_units"] dd')).toHaveText('9')

})

test('dosya, anahtar ve bileşen sorulmadan adıyla eklenir', async ({ page }) => {
  await page.goto('/#sources')
  await page.getByRole('button', { name: 'Kaynak Ekle' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByLabel('Kaynak Türü')).toBeVisible()
  await expect(dialog.getByLabel('Kaynak Anahtarı')).toHaveCount(0)
  await expect(dialog.getByLabel('Bileşen')).toHaveCount(0)
  await dialog.locator('input[type=file]').setInputFiles({
    name: 'yeni-ddl.sql', mimeType: 'text/plain', buffer: Buffer.from('CREATE TABLE GPU.NEW_DEMO(ID NUMBER);'),
  })
  await dialog.getByRole('button', { name: 'Kaydet' }).click()
  await expect(page.getByText('yeni-ddl.sql', { exact: true })).toBeVisible()
})

test('Ana İçeriğe Geç seçili ekranda odağı taşır', async ({ page }) => {
  await page.goto('/#sources')
  await expect(page.getByRole('heading', { name: 'Kaynaklar', exact: true })).toBeVisible()
  const skip = page.getByRole('link', { name: 'Ana İçeriğe Geç' })
  await skip.focus()
  await skip.press('Enter')
  await expect(page.getByRole('main')).toBeFocused()
  await expect(page).toHaveURL(/#sources$/)
  await expect(page.getByRole('heading', { name: 'Kaynaklar', exact: true })).toBeVisible()
})

test('yetkili proje üst menüden eklenir ve tek proje seçicide açılır', async ({ page }) => {
  await page.goto('/#settings')
  await page.getByRole('button', { name: 'Proje Seç' }).press('Enter')
  await page.getByRole('menuitem', { name: 'Yeni Proje' }).click()
  const form = page.getByRole('dialog', { name: 'Yeni Proje' })
  await form.getByLabel('Proje Adı').fill('Deneme Projesi')
  await form.getByLabel('Yetkili Proje Kodu').fill('sandbox')
  await form.getByRole('button', { name: 'Kaydet' }).click()
  await expect(form).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Proje Seç' })).toHaveCount(1)
  await expect(page.getByText('Deneme Projesi', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Proje Seç' }).click()
  await page.getByRole('menuitem', { name: 'Seçili Projeyi Düzenle' }).click()
  const edit = page.getByRole('dialog', { name: 'Seçili Projeyi Düzenle' })
  await edit.getByLabel('Proje Adı').fill('Yeni Deneme Projesi')
  await edit.getByRole('button', { name: 'Kaydet' }).click()
  await expect(page.getByText('Yeni Deneme Projesi', { exact: true })).toBeVisible()
})

test('proje okuyucusu yönetim aksiyonlarını görmez ve API istekleri reddedilir', async ({ page, context }) => {
  const headers = { Authorization: 'Bearer local-test-project-reader' }
  await context.setExtraHTTPHeaders(headers)
  await page.goto('/')
  await page.getByRole('button', { name: 'Proje Seç' }).press('Enter')
  await expect(page.getByRole('menuitem', { name: 'GPU' })).toBeVisible()
  await expect(page.getByRole('menuitem', { name: 'SKY' })).toHaveCount(0)
  await expect(page.getByRole('menuitem', { name: 'Yeni Proje' })).toHaveCount(0)
  await expect(page.getByRole('menuitem', { name: 'Seçili Projeyi Düzenle' })).toHaveCount(0)
  const project = (await (await page.request.get('/api/v1/projects', { headers })).json()).items[0]
  const origin = new URL(page.url()).origin
  const request = { headers: { ...headers, Origin: origin }, data: { code: 'gpu', display_name: 'Deneme' } }
  expect((await page.request.post('/api/v1/projects', request)).status()).toBe(403)
  expect((await page.request.put('/api/v1/projects/' + project.id, request)).status()).toBe(403)
})

test('yönetim ekranları beş genişlikte taşmaz ve kayıt ayrıntısı erişilebilir kalır', async ({ page }) => {
  test.setTimeout(90_000)
  const screens = ['Genel Bakış', 'Kaynaklar', 'Derlemeler', 'Bilgi Keşfi']
  await page.goto('/')
  for (const width of [320, 390, 768, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 })
    const menu = page.getByRole('navigation', { name: 'Yönetim Menüleri' })
    for (const screen of screens) {
      await menu.getByRole('link', { name: screen, exact: true }).click()
      await expect(page.getByRole('heading', { name: screen, exact: true })).toBeVisible()
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    }
    await menu.getByRole('link', { name: 'Ayarlar', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Ayarlar', exact: true })).toBeVisible()
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    await menu.getByRole('link', { name: 'Kaynaklar', exact: true }).click()
    const details = page.getByRole('row').filter({ hasText: 'ddl.sql' }).first().getByRole('button', { name: 'Görüntüle' })
    await expect(details).toBeInViewport({ ratio: 1 })
    await details.click()
    const modal = page.getByRole('dialog', { name: 'Kayıt Ayrıntısı' })
    await expect(modal).toBeVisible()
    const box = await modal.boundingBox()
    expect(box!.x).toBeGreaterThanOrEqual(0)
    expect(box!.x + box!.width).toBeLessThanOrEqual(width)
    await page.keyboard.press('Escape')
    await expect(modal).toHaveCount(0)

    if (width === 320 || width === 1920) {
      await page.getByRole('button', { name: 'Kaynak Ekle' }).click()
      const sourceForm = page.getByRole('dialog', { name: 'Kaynak Ekle' })
      await expect(sourceForm.getByLabel('Kaynak Dosyası')).toBeVisible()
      await sourceForm.getByLabel('Kaynak Türü').click()
      await page.getByRole('option', { name: 'Bitbucket Deposu', exact: true }).click()
      await expect(sourceForm.getByLabel('Depo (PROJE/depo veya HTTPS URL)')).toBeVisible()
      await expect(sourceForm.getByRole('button', { name: 'Kaydet', exact: true })).toBeInViewport()
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
      await sourceForm.getByRole('button', { name: 'Vazgeç', exact: true }).click()
      await expect(sourceForm).toHaveCount(0)
    }
  }
})

test('beş kaynak ekleme ile tekli, seçili ve tam tarama gerçek worker ve katalog kapsamını korur', async ({ page }) => {
  test.setTimeout(150_000)
  await page.goto('/#sources')
  const project = (await (await page.request.get('/api/v1/projects')).json()).items.find((row: { code: string }) => row.code === 'gpu')
  const path = '/api/v1/catalog/overview?project_id=' + project.id
  let baseline = await (await page.request.get(path)).json()
  if (baseline.data_status === 'empty') {
    await page.getByRole('button', { name: 'Tümünü Tara', exact: true }).click()
    await expect(page.getByRole('button', { name: 'Üretilen Bilgileri İncele' })).toBeVisible({ timeout: 60_000 })
    baseline = await (await page.request.get(path)).json()
    await page.getByRole('navigation').getByRole('link', { name: 'Kaynaklar' }).click()
  }
  const folder = await (await page.request.get('/__browser_test__/folder')).json()
  const former = await page.request.post('/api/v1/sources', {
    headers: { Origin: new URL(page.url()).origin },
    data: { project_id: project.id, kind: 'local_folder', folder_path: folder.path,
      display_name: 'Tarama Kaynağı 1', auto_build: false, required_for_publish: true },
  })
  expect(former.status()).toBe(201)
  await page.reload()
  for (let index = 2; index <= 5; index++) {
    await page.getByRole('button', { name: 'Kaynak Ekle', exact: true }).click()
    const form = page.getByRole('dialog', { name: 'Kaynak Ekle' })
    await form.getByLabel('Kaynak Adı (isteğe bağlı)').fill('Tarama Kaynağı ' + index)
    await form.locator('input[type=file]').setInputFiles({
      name: 'check-' + index + '.sql', mimeType: 'text/plain', buffer: Buffer.from('CREATE TABLE GPU.CHECK_' + index + '(ID NUMBER);'),
    })
    await form.getByRole('button', { name: 'Kaydet', exact: true }).click()
    await expect(form).toHaveCount(0)
    await expect(page.getByRole('row').filter({ hasText: 'Tarama Kaynağı ' + index })).toContainText('Bilinmiyor')
  }
  async function runScan(click: () => Promise<void>, count: number, partial: boolean) {
    const pending = page.waitForResponse(response => response.url().endsWith('/api/v1/jobs') && response.request().method() === 'POST')
    await click()
    const response = await pending
    expect(response.status()).toBe(202)
    const result = await response.json()
    await expect(page).toHaveURL(/#jobs\?job=/)
    const selected = page.getByRole('region', { name: 'Seçili Tarama' })
    await expect(selected.locator('li')).toHaveCount(count)
    await expect(selected.getByRole('heading', { name: partial ? 'Kısmi Tarama' : 'Tarama', exact: true })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Üretilen Bilgileri İncele' })).toBeVisible({ timeout: 60_000 })
    const job = await (await page.request.get('/api/v1/jobs/' + result.id)).json()
    expect(job.status).toBe('SUCCEEDED')
    expect(job.source_scope).toBe(partial ? 'partial' : 'full')
    expect(job.source_names).toHaveLength(count)
    if (partial) {
      const current = await (await page.request.get(path)).json()
      expect(current.kinds).toEqual(baseline.kinds)
      await page.getByRole('button', { name: 'Üretilen Bilgileri İncele' }).click()
      await expect(page.getByText('Yalnız bu tarama işinin kapsadığı kaynaklar gösteriliyor.')).toBeVisible()
    }
    await page.getByRole('navigation').getByRole('link', { name: 'Kaynaklar' }).click()
    return result.id as string
  }
  const firstJob = await runScan(() => page.getByRole('row').filter({ hasText: 'Tarama Kaynağı 1' }).getByRole('button', { name: 'Tara', exact: true }).click(), 1, true)
  await page.getByRole('checkbox', { name: 'Tarama Kaynağı 2', exact: true }).check()
  await page.getByRole('checkbox', { name: 'Tarama Kaynağı 3', exact: true }).check()
  await runScan(() => page.getByRole('button', { name: 'Seçilenleri Tara (2)', exact: true }).click(), 2, true)
  const total = (await (await page.request.get('/api/v1/sources?project_id=' + project.id)).json()).items.length
  await runScan(() => page.getByRole('button', { name: 'Tümünü Tara', exact: true }).click(), total, false)
  await page.goto('/#jobs?job=' + firstJob)
  const old = await (await page.request.get(path + '&job_id=' + firstJob)).json()
  const latest = await (await page.request.get(path)).json()
  expect(old.sources).toHaveLength(1)
  expect(latest.sources).toHaveLength(total)
  const distribution = page.getByRole('region', { name: 'Seçili Paketin Dağılımı' })
  const technical = old.kinds.filter((kind: { kind: string }) => kind.kind !== 'business_rule')
    .reduce((sum: number, kind: { count: number }) => sum + kind.count, 0)
  await expect(distribution.getByRole('progressbar', { name: 'Teknik Nesne' })).toHaveAttribute('value', String(technical))
})

test('bağlantı formları maskeli yazar ve yeni oturumda güvenli ayarları okur', async ({ page }, info) => {
  await page.goto('/#settings')
  const lite = page.getByRole('region', { name: 'LiteLLM', exact: true })
  const git = page.getByRole('dialog', { name: 'Bitbucket Bağlantısı', exact: true })
  await expect(lite.getByRole('button', { name: 'Modelleri Getir' })).toBeVisible()
  await expect(lite.getByText(/Kurulum sınırı/)).toHaveCount(0)
  const placeholderSecret = 'cortex-fixture-secret-value'
  const key = lite.getByLabel('Management API Key')
  await expect(key).toHaveAttribute('type', 'password')
  await expect(key).toHaveValue('')
  await lite.getByLabel('Gateway URL').fill('https://gateway.example.test')
  await key.fill(placeholderSecret)
  const saving = page.waitForResponse(response => response.url().endsWith('/settings/litellm') && response.request().method() === 'PUT')
  await lite.getByRole('button', { name: 'Kaydet', exact: true }).click()
  const saved = await saving
  expect(saved.ok()).toBe(true)
  expect(await saved.text()).not.toContain(placeholderSecret)
  await expect(key).toHaveValue('')
  async function openBitbucket() {
    await page.getByRole('link', { name: 'Kaynaklar', exact: true }).click()
    await page.getByRole('button', { name: 'Kaynak Ekle', exact: true }).click()
    await page.getByRole('dialog', { name: 'Kaynak Ekle' }).getByLabel('Kaynak Türü').click()
    await page.getByRole('option', { name: 'Bitbucket Deposu', exact: true }).click()
    await page.getByRole('button', { name: 'Bağlantı Profili Ekle' }).click()
  }
  await openBitbucket()
  await git.getByLabel('Bağlantı Adı').fill('Sentetik Depo Profili')
  await git.getByLabel('Bitbucket Adresi').fill('https://bitbucket.example.test')
  const token = git.getByLabel('Erişim Tokenı')
  await expect(token).toHaveAttribute('type', 'password')
  await token.fill(placeholderSecret)
  const gitSaving = page.waitForResponse(response => response.url().endsWith('/connections/bitbucket') && response.request().method() === 'POST')
  await git.getByRole('button', { name: 'Kaydet', exact: true }).click()
  const gitSaved = await gitSaving
  expect(gitSaved.status()).toBe(201)
  expect(await gitSaved.text()).not.toContain(placeholderSecret)
  await expect(git).toHaveCount(0)
  await expect(page.getByRole('dialog', { name: 'Kaynak Ekle' }).getByText('Sentetik Depo Profili')).toBeVisible()
  await page.getByRole('dialog', { name: 'Kaynak Ekle' }).getByRole('button', { name: 'Vazgeç' }).click()
  await page.getByRole('link', { name: 'Ayarlar', exact: true }).click()
  await expect(lite.getByLabel('Gateway URL')).toHaveValue('https://gateway.example.test')
  expect(await key.inputValue()).toBe('')
  await expect(page.getByLabel(/Query API Key/i)).toHaveCount(0)
  const config = await page.request.get('/api/v1/settings/connections')
  expect(await config.text()).not.toContain(placeholderSecret)
  await page.setViewportSize({ width: 320, height: 880 })
  await page.getByRole('button', { name: 'Koyu Temaya Geç' }).click()
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.screenshot({ path: info.outputPath('ayarlar-320-koyu.png'), fullPage: true, animations: 'disabled' })
})

test('yetkili proje talimatı yeni sürüm oluşturur ve önceki sürümü geri yükler', async ({ page }) => {
  await page.goto('/#settings')
  await page.getByRole('tab', { name: 'Talimatlar' }).click()
  await page.getByRole('button', { name: 'Proje Talimatı' }).click()
  const field = page.getByRole('textbox', { name: 'Analiz Talimatı' })
  const save = page.getByRole('button', { name: 'Yeni Sürüm Kaydet' })
  await field.fill('Fixture ilk talimat.')
  await save.click()
  await expect(page.getByText('Etkin Sürüm 1', { exact: true })).toBeVisible()
  await field.fill('Fixture ikinci talimat.')
  await save.click()
  await expect(page.getByText('Etkin Sürüm 2', { exact: true })).toBeVisible()
  await page.getByText('Sürüm Geçmişi', { exact: true }).click()
  await page.getByRole('button', { name: /^Sürüm 1/ }).click()
  const compare = page.getByRole('dialog', { name: 'Talimat Sürümü Karşılaştırması' })
  await expect(compare.getByText('Fixture ilk talimat.', { exact: true })).toBeVisible()
  await compare.getByRole('button', { name: 'Yeni Sürüm Olarak Etkinleştir' }).click()
  await expect(field).toHaveValue('Fixture ilk talimat.')
  await expect(page.getByText('Etkin Sürüm 3', { exact: true })).toBeVisible()
})
