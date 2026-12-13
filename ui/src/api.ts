import type { Row } from './grid'

export type Listing = { items: Row[]; next_cursor: string | null; available?: boolean; data_status?: string; sources_changed?: boolean; can_manage_projects?: boolean; source_counts?: Record<string, number>; job_counts?: Record<string, number>; source_scope?: string; partial?: boolean }

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api/v1' + path, {
    credentials: 'same-origin', ...options,
    headers: { ...(options?.body && typeof options.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      ...options?.headers },
  })
  if (!response.ok) {
    const codes: Record<string, string> = {
      INSTRUCTION_TEST_UNAVAILABLE: 'Sentetik deneme tamamlanamadı. Model atamasını ve geçit erişimini kontrol edin.',
      MODEL_PROBE_UNAVAILABLE: 'Küçük model denemesi doğrulanamadı.',
      SPECIALIST_PROFILE_CONFLICT: 'Profil sürümü değişti. Ekranı yenileyip tekrar deneyin.',
      SPECIALIST_SELECTOR_CONFLICT: 'Aynı öncelikteki başka etkin uzman bu seçiciyle kesişiyor.',
      SPECIALIST_PROFILE_INVALID: 'Profil adı, teknoloji, kaynak ve nesne seçimini kontrol edin.',
      MODEL_CATALOG_UNAVAILABLE: 'Geçit model listesi alınamadı. Bağlantıyı ve model listeleme yetkisini kontrol edin.',
      MODEL_ASSIGNMENT_UNAVAILABLE: 'Bu görev için erişilebilir ve yeteneği doğrulanmış bir model seçin.',
      MODEL_EFFORT_UNSUPPORTED: 'Seçili model bu efor düzeyini desteklemiyor.',
      BUILD_MODEL_ROLES_INVALID: 'Sentez ve bağımsız doğrulama için farklı modeller seçin.',
      BUILD_SOURCE_LIMIT: 'Tarama için projede 1 ile 512 etkin kaynak olmalı.',
      BUILD_IDEMPOTENCY_CONFLICT: 'Bu tarama isteği farklı bir kaynak seçimiyle zaten kaydedildi.',
      IMPORT_RESOURCE_LIMIT: 'Dosya izin verilen yükleme boyutunu aşıyor.',
      VERSION_CONFLICT: 'Kayıt değişti. Ekranı yenileyip tekrar deneyin.',
      ANALYSIS_CONTINUATION_POLICY_REQUIRED: 'Devam etmek için aynı model ayarlarıyla derleme bütçesini artırın.',
      ANALYSIS_CONTINUATION_UNAVAILABLE: 'Bu aday için bütçe nedeniyle ertelenmiş bir derleme bulunamadı.',
      ANALYSIS_CONTINUATION_ARTIFACT_INVALID: 'Devam noktasındaki aday paketin bütünlüğü doğrulanamadı.',
      PACKAGE_ENRICHMENT_BLOCKED: 'Anlamsal analiz veya vektör dizini eksik olduğu için paket onaylanamıyor.',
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
