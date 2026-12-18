import { expect, test } from '@playwright/test'

test('Dört ekranlı yerel arayüz ve görsel kanıt', async ({ page }, info) => {
  test.skip(Boolean(process.env.CORTEX_UI_REAL_PROJECTS || process.env.CORTEX_UI_USE_EXISTING_GATEWAY),
    'Yalnız sentetik arayüz kanıtı')
  test.setTimeout(120_000)
  await page.goto('/#jobs')
  await expect(page.locator('html')).toHaveAttribute('data-cui-brand', 'cortex')
  await expect(page.locator('html')).toHaveAttribute('data-cui-appearance', 'light')
  await expect(page.getByRole('main')).toHaveCount(1)
  await expect(page.getByRole('link', { name: 'Ana İçeriğe Geç' })).toHaveCount(1)
  await page.getByRole('button', { name: 'Taramayı Başlat', exact: true }).click()
  await page.getByRole('row').filter({ has: page.getByRole('cell', { name: 'ddl.sql', exact: true }) }).getByRole('button', { name: 'Tara', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Üretilen Bilgileri İncele', exact: true })).toBeVisible({ timeout: 30_000 })
  const identifier = new URLSearchParams(new URL(page.url()).hash.split('?')[1]).get('job')
  expect(identifier).toBeTruthy()
  const calls = await page.request.get('/api/v1/jobs/' + identifier + '/model-calls')
  expect((await calls.json()).items).toEqual([])
  const nav = page.getByRole('navigation', { name: 'Yönetim Menüleri' })
  const screens = ['Genel Bakış', 'Kaynaklar', 'Taramalar', 'Ayarlar']
  await expect(nav.getByRole('link')).toHaveCount(screens.length + 1)
  for (const width of [1440, 1920, 320]) {
    for (const theme of ['light', 'dark']) {
      await page.setViewportSize({ width, height: 920 })
      if (await page.locator('html').getAttribute('data-theme') !== theme) {
        await page.getByRole('button', { name: theme === 'dark' ? 'Koyu Temaya Geç' : 'Açık Temaya Geç' }).click()
      }
      await expect(page.locator('html')).toHaveAttribute('data-cui-appearance', theme)
      await expect(page.locator('.cui-root')).toHaveAttribute('data-cui-brand', 'cortex')
      await expect(page.getByRole('button', { name: 'Proje Seç' })).toHaveCount(1)
      for (const [index, screen] of screens.entries()) {
        await nav.getByRole('link', { name: screen, exact: true }).click()
        await expect(page.getByRole('heading', { name: screen, exact: true })).toBeVisible()
        await expect(nav.locator('[aria-current=page]')).toHaveText(screen)
        await expect(page.locator('.cui-root')).toHaveAttribute('data-cui-appearance', theme)
        if (screen === 'Genel Bakış') {
          await expect(page.getByRole('region', { name: 'Mimari Harita' })).toBeVisible()
          await expect(page.getByRole('region', { name: 'Tarama Sonucu' })).toHaveCount(0)
        }
        if (screen === 'Kaynaklar') await expect(page.getByText('ddl.sql', { exact: true })).toBeVisible()
        if (screen === 'Taramalar') await expect(page.getByRole('region', { name: 'Tarama Özeti' })).toBeVisible()
        if (screen === 'Ayarlar') await expect(page.getByRole('tab', { name: 'Uzman Ajanlar' })).toBeVisible()
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
        await expect(page.getByRole('main')).not.toContainText(/Derleme #\d+|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i)
        await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))))
        await page.screenshot({ path: info.outputPath((index + 1) + '-' + width + '-' + theme + '.png'),
          fullPage: true, animations: 'disabled' })
      }
    }
  }
  await page.setViewportSize({ width: 1440, height: 920 })
  const picker = page.getByRole('button', { name: 'Proje Seç' })
  await picker.press('Enter')
  await expect(page.getByRole('menuitem', { name: 'GPU' })).toBeVisible()
  await page.screenshot({ path: info.outputPath('proje-secici.png'), animations: 'disabled' })
  await page.keyboard.press('Escape')
  await expect(page.getByRole('menuitem', { name: 'GPU' })).toBeHidden()
  await nav.getByRole('link', { name: 'Kaynaklar', exact: true }).click()
  for (const [index, source] of ['Bitbucket Deposu', 'Veritabanı', 'ODI', 'Belge'].entries()) {
    await page.getByRole('button', { name: 'Kaynak Ekle' }).click()
    const dialog = page.getByRole('dialog', { name: 'Kaynak Ekle' })
    await dialog.getByLabel('Kaynak Türü').click()
    await page.getByRole('option', { name: source, exact: true }).click()
    await page.screenshot({ path: info.outputPath('kaynak-secenegi-' + index + '.png'), animations: 'disabled' })
    await dialog.getByRole('button', { name: 'Vazgeç' }).click()
  }
  await nav.getByRole('link', { name: 'Taramalar', exact: true }).click()
  await page.getByRole('table').getByRole('button', { name: 'Görüntüle' }).first().click()
  const history = page.getByRole('dialog', { name: 'Kayıt Ayrıntısı' })
  await expect(history.getByText('Tamamlandı', { exact: true }).first()).toBeVisible()
  await expect(history.getByRole('region', { name: 'Analiz Planı' })).toBeVisible()
  await history.screenshot({ path: info.outputPath('derleme-gecmisi.png'), animations: 'disabled' })
})
