import { expect, test } from '@playwright/test'

test('yedi ekran, tablo ve dört audit alanı', async ({ page }) => {
  await page.goto('/')
  for (const title of ['Genel Bakış', 'Kaynaklar', 'Derleme İşleri', 'Model Kullanımı',
    'Bilgi Paketleri', 'Bilgi Kataloğu', 'Ayarlar']) {
    await page.getByRole('navigation').getByRole('link', { name: title }).click()
    await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
  }
  await page.getByRole('navigation').getByRole('link', { name: 'Kaynaklar' }).click()
  await expect(page.getByText('ddl.sql', { exact: true })).toBeVisible()
  const meaning = ['created_by', 'created_at', 'updated_by', 'updated_at']
  await expect(page.getByRole('table')).toBeVisible()
  await expect(page.getByRole('radio')).toHaveCount(0)
  await expect(page.getByRole('combobox', { name: 'Proje Seç' })).toHaveCount(1)
  await expect(page.getByRole('button', { name: 'Proje Ekle' })).toHaveCount(0)
  for (const key of meaning) await expect(page.locator('[data-meaning="' + key + '"]').first()).toBeVisible()
  await page.getByRole('button', { name: 'Görüntüle' }).click()
  await expect(page.getByRole('dialog').getByText('Oluşturulma Zamanı')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.getByRole('combobox', { name: 'Proje Seç' }).click()
  await page.getByRole('option', { name: 'SKY' }).click()
  await expect(page.getByText('Kayıt bulunamadı')).toBeVisible()
  await expect(page.getByText('ddl.sql', { exact: true })).toHaveCount(0)
})

test('tarama işlemleri panelde sıralanır ve boş model kullanımı açıklanır', async ({ page }) => {
  await page.goto('/#jobs')
  await page.getByRole('button', { name: 'Taramayı Başlat' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('combobox', { name: 'Kaynaklar' }).click()
  await page.getByText('ddl.sql · DDL Export', { exact: true }).click()
  await dialog.getByRole('button', { name: 'Taramayı Başlat' }).click()
  const progress = page.getByRole('region', { name: 'Tarama Akışı' })
  await expect(progress).toBeVisible()
  const events = progress.getByRole('list', { name: 'Son derleme olayları' })
  await expect(events.getByText('İş tamamlandı.', { exact: true })).toBeVisible()
  await expect(events.getByText(/1 dosya.*envantere alındı/)).toBeVisible()
  await expect(events.getByText('Kaynaklar ayrıştırılıyor ve kanıtlar çıkarılıyor.')).toBeVisible()
  await expect(events.getByText('Metin arama indeksi oluşturuluyor.')).toBeVisible()
  await expect(events.getByText('Paket bütünlüğü ve kanıt bağlantıları doğrulanıyor.')).toBeVisible()
  await page.getByRole('navigation').getByRole('link', { name: 'Model Kullanımı' }).click()
  await expect(page.getByText('Bu işte model çağrısı kaydedilmedi.')).toBeVisible()
  await expect(page.getByText(/Bu akış embedding veya başka bir model çağrısı başlatmaz/)).toBeVisible()
})

test('320 pikselde sayfa taşmaz, koyu tema ve filtre çalışır', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 850 })
  await page.goto('/#sources')
  await expect(page.getByText('ddl.sql', { exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await page.getByRole('button', { name: 'Koyu Temaya Geç' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByRole('textbox', { name: 'Arama Metni' }).fill('mevcut olmayan kaynak')
  await page.getByRole('textbox', { name: 'Arama Metni' }).press('Enter')
  await expect(page.getByText('Kayıt bulunamadı')).toBeVisible()
  await page.getByRole('button', { name: 'Kaynak Ekle' }).click()
  await expect(page.getByRole('dialog').getByLabel('Kaynak Türü')).toBeVisible()
})

test('dosya, anahtar ve bileşen sorulmadan adıyla eklenir', async ({ page }) => {
  await page.goto('/#sources')
  await page.getByRole('button', { name: 'Kaynak Ekle' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByLabel('Kaynak Türü')).toBeVisible()
  await expect(dialog.getByLabel('Kaynak Anahtarı')).toHaveCount(0)
  await expect(dialog.getByLabel('Bileşen')).toHaveCount(0)
  await expect(dialog.getByText('Tarama Cortex ayrıştırıcılarıyla çalışır.')).toBeVisible()
  await dialog.locator('input[type=file]').setInputFiles({
    name: 'yeni-ddl.sql', mimeType: 'text/plain', buffer: Buffer.from('CREATE TABLE GPU.NEW_DEMO(ID NUMBER);'),
  })
  await dialog.getByRole('button', { name: 'Kaydet' }).click()
  await expect(page.getByText('yeni-ddl.sql', { exact: true })).toBeVisible()
})
