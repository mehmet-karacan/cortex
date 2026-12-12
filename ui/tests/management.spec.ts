import { expect, test } from '@playwright/test'

test('yedi ekran ve ortak görünümlerde dört audit alanı', async ({ page }) => {
  await page.goto('/')
  for (const title of ['Genel Bakış', 'Projeler ve Kaynaklar', 'Derleme İşleri', 'Model Kullanımı',
    'Bilgi Paketleri', 'Bilgi Kataloğu', 'Ayarlar']) {
    await page.getByRole('navigation').getByRole('link', { name: title }).click()
    await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
  }
  await page.getByRole('navigation').getByRole('link', { name: 'Projeler ve Kaynaklar' }).click()
  await expect(page.getByText('yerel-ddl', { exact: true })).toBeVisible()
  const meaning = ['created_by', 'created_at', 'updated_by', 'updated_at']
  for (const kind of ['Tablo', 'Liste', 'Kart']) {
    await page.getByText(kind, { exact: true }).first().click()
    for (const key of meaning) await expect(page.locator('[data-meaning="' + key + '"]').first()).toBeVisible()
  }
  await page.getByRole('button', { name: 'Görüntüle' }).click()
  await expect(page.getByRole('dialog').getByText('Oluşturulma Zamanı')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.getByRole('combobox', { name: 'Proje Seç' }).click()
  await page.getByRole('option', { name: 'SKY' }).click()
  await expect(page.getByText('Kayıt bulunamadı')).toBeVisible()
  await expect(page.getByText('yerel-ddl', { exact: true })).toHaveCount(0)
})

test('320 pikselde sayfa taşmaz, koyu tema ve filtre çalışır', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 850 })
  await page.goto('/#sources')
  await expect(page.getByText('yerel-ddl', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.getByRole('button', { name: 'Koyu Temaya Geç' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByRole('textbox', { name: 'Arama Metni' }).fill('mevcut olmayan kaynak')
  await page.getByRole('textbox', { name: 'Arama Metni' }).press('Enter')
  await expect(page.getByText('Kayıt bulunamadı')).toBeVisible()
  await page.getByRole('button', { name: 'Kaynak Ekle' }).click()
  await expect(page.getByRole('dialog').getByLabel('Kaynak Anahtarı')).toBeVisible()
})
