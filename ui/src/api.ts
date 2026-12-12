import type { Row } from './grid'

export type Listing = { items: Row[]; next_cursor: string | null; available?: boolean; data_status?: string; sources_changed?: boolean }

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api/v1' + path, {
    credentials: 'same-origin', ...options,
    headers: { ...(options?.body && typeof options.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      ...options?.headers },
  })
  if (!response.ok) {
    const codes: Record<string, string> = {
      BUILD_SOURCE_LIMIT: 'Tarama için projede 1 ile 512 etkin kaynak olmalı.',
      BUILD_IDEMPOTENCY_CONFLICT: 'Bu tarama isteği farklı bir kaynak seçimiyle zaten kaydedildi.',
      IMPORT_RESOURCE_LIMIT: 'Dosya izin verilen yükleme boyutunu aşıyor.',
      VERSION_CONFLICT: 'Kayıt değişti. Ekranı yenileyip tekrar deneyin.',
    }
    const code = await response.json().then(body => body?.error?.code).catch(() => undefined)
    const messages: Record<number, string> = {
      401: 'Oturum gerekli. Kurum hesabınızla giriş yapın.',
      403: 'Bu işlem için yetkiniz yok.',
      409: 'Kayıt değişti veya gerekli yayın kanıtı eksik.',
      422: 'Girdi veya bağlantı doğrulanamadı.',
      503: 'Hizmet şu anda kullanılamıyor.',
    }
    throw new Error((typeof code === 'string' && Object.hasOwn(codes, code) ? codes[code] : messages[response.status])
      ?? 'İşlem tamamlanamadı.')
  }
  return response.json() as Promise<T>
}

export function queryPath(route: string, values: Record<string, string>) {
  return route + '?' + new URLSearchParams(values).toString()
}
