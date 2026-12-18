# Cortex

Cortex, yerel proje kaynaklarını tarar ve kaynak kanıtlarıyla aranabilir bir SQLite kataloğu üretir. Yönetim uygulaması kaynakları, taramaları ve başarılı SQLite arşivlerini gösterir. MCP, yapılandırıldığı projenin güncel dosyasını salt okunur açar.

## Yerel kurulum

Windows PowerShell'de depo kökünden çalıştırın.

```powershell
python -m venv .cortex-management
python -m venv .cortex-runtime
./.cortex-management/Scripts/python -m pip install -r apps/management/requirements.txt
./.cortex-runtime/Scripts/python -m pip install -r apps/runtime/requirements.txt
npm --prefix ui ci
npm --prefix ui run build
./.cortex-management/Scripts/python -m apps.management init local/management.sqlite
```

Yönetim frontend'i `@cortex/ui` workspace kütüphanesini kullanır. Kök derleme kütüphaneyi otomatik olarak hazırlar. [Kütüphane ve tüketim örneği](ui/packages/cortex-ui/README.md).

Mevcut yönetim veritabanıyla devam ediyorsanız `init` adımını atlayın. Yönetim ve worker'ı iki ayrı terminalde başlatın.

```powershell
./.cortex-management/Scripts/python -m apps.management serve local/management.sqlite --workspace local/workspace
./.cortex-management/Scripts/python -m apps.management worker local/management.sqlite --workspace local/workspace
```

[Yerel yönetimi açın](http://127.0.0.1:8765). Üst menüden proje seçin veya oluşturun. **Ayarlar → LiteLLM** üzerinden kurum geçidi ve yönetim anahtarını kaydedin, **Modelleri Getir** ile mevcut atamaları kontrol edin. Geçidin onaylı HTTPS origin'i `PI_LITELLM_ALLOWED_ORIGIN` ve gerektiğinde CA dosyası `PI_CA_BUNDLE` üzerinden yapılandırılır. Sırlar uygulamanın repo dışı yerel ayar deposunda kalır.

**Kaynaklar** ekranından Bitbucket profili ve dalı, yerel klasör, DDL, belge veya ODI exportu ekleyin. Yerel klasörler için `CORTEX_LOCAL_SOURCE_ROOTS_<PROJE_KODU>` değişkenini yönetim ve worker süreçlerinde izinli köklere ayarlayın. Windows'ta kökleri noktalı virgülle ayırın. ODI 11g XML doğrudan yüklenebilir. ZIP ve 7z arşivlerinde tek XML kullanılmalıdır.

**Taramayı Başlat**, projenin tüm kaynaklarını işler. Satırdaki **Tara** veya **Seçilenleri Tara** işlemi önceki başarılı dosyada yer alan diğer etkin kaynakları korur. **Taramalar** ekranında ilerleme ve model kullanımını izleyin. Başarılı taramanın SQLite dosyasını Taramalar'dan veya güncel dosyayı Genel Bakış'tan indirin.

## MCP

İndirilen dosyayı MCP sürecinin çalışma dizinine `sky.sqlite` adıyla koyun. Depo kökünden alternatif bir dosya yoluyla da açabilirsiniz.

```powershell
./.cortex-runtime/Scripts/python -m apps.runtime --project sky --package local/mcp/sky.sqlite
./.cortex-runtime/Scripts/python -m apps.runtime --project sky --package local/mcp/sky.sqlite --serve --port 8766
```

MCP istemcisinde [Streamable HTTP uç noktasını](http://127.0.0.1:8766/mcp) kullanın. Her proje için ayrı süreç, dosya ve port yapılandırın. Dosyayı yenilerken aynı dizine geçici bir kopya bırakın ve kopya tamamlanınca `os.replace` ile hedefin yerine koyun. MCP dosyayı doğrular ve sonraki sorguları yeni katalogla çalıştırır. Bozuk, eksik veya başka projeye ait dosya geldiğinde çalışan süreç son sağlıklı kopyayı kullanır.

MCP için mevcut `CORTEX_RUNTIME_EMBEDDING_*` ayarlarıyla sorgu profili tanımlanabilir. Yönetimde özel bir embedding modeli seçildiğinde runtime'da `CORTEX_RUNTIME_EMBEDDING_MODEL` ve `CORTEX_RUNTIME_EMBEDDING_DIMENSIONS` değerlerini aynı model ve boyuta ayarlayın. Varsayılan model Embedding-IT ve boyut 1.024'tür. Model kullanılamadığında otomatik arama metin indeksine döner ve kullanılan arama kipini bildirir. Hibrit arama özellikle istendiğinde bağımlılığın durumunu döndürür.

Güncel kabul durumu [aktif görev kaydında](AI/AKTIF_GOREV.md), mavi arayüz entegrasyonu [V2 UI görev kaydında](AI/AKTIF_GOREV_CORTEX_UI_V2.md), işletim ayrıntıları [yerel işletim rehberinde](AI/18_ISLETIM_VE_KABUL.md) yer alır.
