import type { LucideIcon } from 'lucide-react'
import {
  Activity, ArrowDownUp, BadgeCheck, Box, CalendarPlus, Cable, CircleAlert, Clock3,
  Columns3, Database, Eye, FileText, FolderGit2, GitBranch, Hash, KeyRound, ListOrdered,
  ListTree, Monitor, Search, Server, Settings2, Share2, Table2, Trash2, UserPlus, UserRoundPen, X, Zap,
} from 'lucide-react'

type Meaning = { label: string; Icon: LucideIcon; tone: string; align?: 'center' | 'right' }

function meaning(label: string, Icon: LucideIcon, tone = 'info', align?: Meaning['align']): Meaning {
  return { label, Icon, tone, align }
}

export const fields: Record<string, Meaning> = {
  overview: meaning('Genel Bakış', Monitor), sources: meaning('Kaynaklar', FolderGit2),
  jobs: meaning('Derlemeler', ListTree, 'violet'), usage: meaning('Model Kullanımı', Activity, 'teal'),
  packages: meaning('Bilgi Paketleri', Box, 'violet'), catalog: meaning('Bilgi Keşfi', Search),
  settings: meaning('Ayarlar', Settings2, 'soft'),
  id: meaning('Kimlik', Hash, 'info', 'center'), display_name: meaning('Ad', FileText, 'soft'),
  source_key: meaning('Kaynak', FolderGit2), component_id: meaning('Bileşen', Box, 'violet'),
  source_name: meaning('Dosya veya Depo', FolderGit2),
  repository_ref: meaning('Depo', FolderGit2), subpath: meaning('Depodaki Klasör', FolderGit2),
  default_branch: meaning('Varsayılan Dal', GitBranch, 'violet'),
  last_observed_revision: meaning('Sabit Revizyon', GitBranch, 'violet', 'center'),
  kind: meaning('Tür', FileText, 'soft'), status: meaning('Durum', Activity, 'info', 'center'),
  stage: meaning('Aşama', ListOrdered, 'success'), completed_units: meaning('Tamamlanan Birim', Hash, 'info', 'right'),
  total_units: meaning('Toplam Birim', Hash, 'info', 'right'), last_event_id: meaning('Son Olay', ListOrdered, 'success', 'center'),
  source_snapshot_id: meaning('Snapshot', Box, 'violet', 'center'), error_code: meaning('Hata Kodu', CircleAlert, 'danger'),
  model_alias: meaning('Model', Activity, 'teal'), attempt_no: meaning('Deneme', ArrowDownUp, 'violet', 'right'),
  task_role: meaning('Görev Rolü', ListTree, 'violet'),
  roles: meaning('Derleme Rolleri', ListTree, 'violet'),
  input_tokens: meaning('Girdi Tokenı', Hash, 'info', 'right'), output_tokens: meaning('Çıktı Tokenı', Hash, 'info', 'right'),
  cached_input_tokens: meaning('Önbellek Tokenı', Hash, 'info', 'right'),
  reasoning_tokens: meaning('Muhakeme Tokenı', Hash, 'info', 'right'),
  cost_nano_usd: meaning('Tutar (USD)', Hash, 'info', 'right'), duration_ms: meaning('Süre (ms)', Clock3, 'warning', 'right'),
  usage_status: meaning('Kullanım Durumu', Activity, 'teal', 'center'),
  cost_status: meaning('Tutar Durumu', Activity, 'teal', 'center'),
  package_id: meaning('Paket Kimliği', Box, 'violet', 'center'),
  production_status: meaning('Dağıtım Kanıtı', BadgeCheck, 'success', 'center'),
  activation_allowed: meaning('Etkinleştirme İzni', KeyRound, 'warning', 'center'),
  application_release_id: meaning('Uygulama Yayını', Box, 'violet', 'center'),
  blocking_issues: meaning('Kapsam Sınırları', CircleAlert, 'warning'),
  qualified_name: meaning('Tam Ad', FileText, 'soft'), entity_id: meaning('Varlık Kimliği', Hash, 'info', 'center'),
  verification_status: meaning('Doğrulama', BadgeCheck, 'success', 'center'),
  evidence_ids: meaning('Kanıt Kimlikleri', FileText, 'soft'),
  label: meaning('Bağlantı', Cable), server_profile: meaning('Sunucu Profili', Server),
  authentication: meaning('Kimlik Doğrulama', KeyRound, 'warning'),
  last_test_status: meaning('Bağlantı Kontrolü', Activity, 'info', 'center'),
  test_status: meaning('Model Kontrolü', Activity, 'info', 'center'),
  call_profile: meaning('Profil', Settings2, 'soft', 'center'),
  declared_input_limit: meaning('Beyan Edilen Sınır', Hash, 'info', 'right'),
  verified_input_limit: meaning('Doğrulanan Sınır', Hash, 'info', 'right'),
  enabled: meaning('Etkin', BadgeCheck, 'success', 'center'), blocked: meaning('Engelli', CircleAlert, 'warning', 'center'),
  management_configured: meaning('Yönetim Ayarı', Settings2, 'soft', 'center'),
  query_configured: meaning('Sorgu Ayarı', Settings2, 'soft', 'center'),
  operation: meaning('İşlem', Activity), view: meaning('Görüntüle', Eye),
  created_by: meaning('Oluşturan', UserPlus, 'success'),
  created_at: meaning('Oluşturulma Zamanı', CalendarPlus, 'info', 'center'),
  updated_by: meaning('Güncelleyen', UserRoundPen, 'violet'),
  updated_at: meaning('Güncellenme Zamanı', Clock3, 'warning', 'center'),
  started_at: meaning('Başlangıç Zamanı', Clock3, 'warning', 'center'),
  finished_at: meaning('Bitiş Zamanı', Clock3, 'warning', 'center'),
  table: meaning('Tablo', Table2), column: meaning('Kolon', Columns3, 'teal'),
  constraint: meaning('Kısıt', KeyRound, 'warning'), index: meaning('İndeks', ListTree, 'violet'),
  relation: meaning('İlişki', Share2, 'pink'), sequence: meaning('Sequence', ListOrdered, 'success'),
  database: meaning('Veritabanı', Database, 'teal'), schema: meaning('Mantıksal Şema', GitBranch, 'violet'),
  connection: meaning('Bağlantı', Cable), server: meaning('Sunucu', Server), trigger: meaning('Tetikleyici', Zap, 'warning'),
  removed: meaning('Silinen', Trash2, 'danger'), evidence: meaning('Kanıt', FileText, 'soft'),
}

export const jobStages: Record<string, string> = {
  snapshot: 'Kaynak Hazırlığı', parse: 'Ayrıştırma ve Kanıt', index: 'Metin İndeksi',
  resolve: 'Kaynak İlişkileri',
  validate: 'Paket Doğrulaması', package: 'Bilgi Paketi', embedding: 'Embedding Denemesi',
  analysis: 'Uzman İncelemesi', synthesis: 'Çapraz Kaynak Sentezi', verification: 'Bağımsız Doğrulama',
  vectorize: 'Embedding-IT İndeksi',
}

export const sourceKinds: Record<string, string> = {
  ddl_export: 'DDL Export', odi_export: 'ODI Export', document: 'Belge', git: 'Bitbucket',
}

export const statuses: Record<string, Meaning> = {
  PASS: meaning('Başarılı', BadgeCheck, 'success'), SUCCEEDED: meaning('Tamamlandı', BadgeCheck, 'success'),
  VERIFIED: meaning('Doğrulandı', BadgeCheck, 'success'), VALIDATED: meaning('Doğrulandı', BadgeCheck, 'success'),
  APPROVED: meaning('Onaylandı', BadgeCheck, 'success'), ACTIVATED: meaning('Etkin', BadgeCheck, 'success'),
  current_deployment_verified: meaning('Dağıtım Doğrulandı', BadgeCheck, 'success'),
  RUNNING: meaning('Çalışıyor', Activity), QUEUED: meaning('Sırada', Clock3),
  CANCELLING: meaning('İptal Ediliyor', Clock3, 'warning'), CANCELLED: meaning('İptal Edildi', X, 'soft'),
  INTERRUPTED: meaning('Kesintiye Uğradı', CircleAlert, 'warning'),
  OUTCOME_UNKNOWN: meaning('Sonuç Bilinmiyor', CircleAlert, 'warning'),
  unverified: meaning('Doğrulanmadı', CircleAlert, 'warning'), NOT_RUN: meaning('Çalıştırılmadı', X, 'soft'),
  CANDIDATE: meaning('Aday', CircleAlert, 'warning'), UNRESOLVED: meaning('Çözümlenmedi', CircleAlert, 'warning'),
  FAIL: meaning('Başarısız', CircleAlert, 'danger'), FAILED: meaning('Başarısız', CircleAlert, 'danger'),
  REJECTED: meaning('Reddedildi', CircleAlert, 'danger'),
  UNKNOWN: meaning('Bilinmiyor', X, 'soft'), MISSING: meaning('Eksik', CircleAlert, 'warning'),
  PARTIAL: meaning('Kısmi', CircleAlert, 'warning'), INCONSISTENT: meaning('Tutarsız', CircleAlert, 'danger'),
  SUPPORTED: meaning('Ayrıştırıldı', BadgeCheck, 'success'), UNSUPPORTED: meaning('Ayrıştırıcı Yok', CircleAlert, 'warning'),
  NOT_PROVIDED: meaning('Kaynak Yok', CircleAlert, 'warning'),
  ESTIMATED: meaning('Tahmini', Activity), MEASURED: meaning('Ölçüldü', BadgeCheck, 'success'),
  CALCULATED: meaning('Hesaplandı', BadgeCheck, 'success'),
}

export function Semantic({ field, label, status = false }: { field: string; label?: string; status?: boolean }) {
  const meta = (status ? statuses : fields)[field] ?? meaning(field, FileText, 'soft')
  const Icon = meta.Icon
  return <span className="semantic" data-meaning={field}>
    <Icon aria-hidden="true" size={16} strokeWidth={1.8} style={{ color: 'var(--color-' + meta.tone + ')' }} />
    <span>{label ?? meta.label}</span>
  </span>
}
