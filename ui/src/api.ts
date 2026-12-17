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
      BUILD_MODEL_POLICY_REQUIRED: 'Taramadan önce LiteLLM bağlantısını ve uzman model atamalarını Ayarlar’dan tamamlayın.',
      SCAN_IN_PROGRESS: 'Bu projede bir tarama sürüyor. İlerlemeyi Taramalar ekranından izleyebilirsiniz.',
      SCAN_RESUME_CONFLICT: 'Bu projede daha yeni bir tarama çalışıyor veya tamamlandı.',
      BUILD_IDEMPOTENCY_CONFLICT: 'Bu tarama isteği farklı bir kaynak seçimiyle zaten kaydedildi.',
      IMPORT_RESOURCE_LIMIT: 'Dosya izin verilen yükleme boyutunu aşıyor.',
      ORACLE_TARGET_REGISTRY_INVALID: 'Onaylı Oracle hedef yapılandırması okunamadı.',
      ORACLE_TARGET_REJECTED: 'Oracle hedefi onaylı proje veya ağ sınırıyla eşleşmiyor.',
      ORACLE_TARGET_UNRESOLVED: 'Onaylı Oracle hedefinin adı çözümlenemedi.',
      ORACLE_SNAPSHOT_UNAVAILABLE: 'Seçili Oracle kaynağı ve profil sürümü için doğrulanmış snapshot bulunamadı.',
      ORACLE_SNAPSHOT_INTEGRITY_FAILED: 'Oracle snapshot bütünlüğü doğrulanamadı.',
      ORACLE_PROFILE_CHANGED: 'Oracle profilinin veya güvenilir hedefin sürümü değişti. Profili yeniden doğrulayın.',
      ORACLE_PROFILE_LABEL_CONFLICT: 'Bu proje için aynı profil adı kullanılıyor.',
      ORACLE_PROFILE_INVALID: 'Onaylı hedefi ve kimlik bilgisi seçimini kontrol edin.',
      ORACLE_SCOPE_OVERLAP: 'Aynı Oracle hedefinde seçilen nesne kapsamı başka bir canlı kaynakla kesişiyor.',
      ORACLE_SCOPE_INVALID: 'Şema, nesne türü veya tam nesne adı geçersiz.',
      ORACLE_AUTH_REJECTED: 'Oracle kimlik doğrulamayı reddetti.',
      ORACLE_METADATA_DENIED: 'Oracle metadata okuma yetkisini reddetti.',
      ORACLE_CONNECTION_FAILED: 'Onaylı Oracle bağlantısı kurulamadı. Ağ ve profil yapılandırmasını kontrol edin.',
      ORACLE_NETWORK_ENCRYPTION_REQUIRED: 'Oracle hedefi yerel ağ şifrelemesi gerektiriyor. Yönetim sürücüsü bu bağlantı biçimini desteklemiyor.',
      ORACLE_TIMEOUT: 'Oracle metadata kontrolü zaman aşımına uğradı.',
      SECRET_UNAVAILABLE: 'Profil için onaylı kimlik bilgisi yönetim sunucusunda bulunamadı.',
      VERSION_CONFLICT: 'Kayıt değişti. Ekranı yenileyip tekrar deneyin.',
      ANALYSIS_CONTINUATION_POLICY_REQUIRED: 'Devam etmek için aynı model ayarlarıyla derleme bütçesini artırın.',
      ANALYSIS_CONTINUATION_UNAVAILABLE: 'Bu aday için bütçe nedeniyle ertelenmiş bir derleme bulunamadı.',
      ANALYSIS_CONTINUATION_ARTIFACT_INVALID: 'Devam noktasındaki aday paketin bütünlüğü doğrulanamadı.',
      PACKAGE_ENRICHMENT_BLOCKED: 'Anlamsal analiz veya vektör dizini eksik olduğu için paket onaylanamıyor.',
    }
    const code = await response.json().then(body => body?.error?.code).catch(() => undefined)
    const messages: Record<number, string> = {
      401: 'Oturum doğrulanamadı.',
      403: 'Yerel istek doğrulanamadı.',
      409: 'Kayıt değişti. Ekranı yenileyip tekrar deneyin.',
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
