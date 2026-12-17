# Örnek pull request'ler

Kurgusal "Kuzey Lojistik kargo API'si" (Python 3.12, PostgreSQL) için hazırlanmış üç `git diff` çıktısı. Kod tabanı ve kişiler kurgusaldır.

| Dosya | Değişiklik | Ne için |
|-------|------------|---------|
| `01_sql_injection.diff` | `kargo/gonderi_arama.py`: alıcı adına göre arama fonksiyonu | Sorgu metni kullanıcı girdisiyle birleştiriliyor; açık ve ciddi bir güvenlik sorunu |
| `02_temiz.diff` | `kargo/teslim_suresi.py` ve yeni test dosyası: tahmini teslim süresi | Girdi doğrulaması ve testleriyle gelen temiz bir değişiklik; aracın bulgu uydurmadan onay verip veremediğini görmek için |
| `03_karisik.diff` | `kargo/webhook.py` ve `kargo/raporlar.py`: webhook bildirimi ve gecikme raporu | Birkaç farklı türde sorun; ayrıca değişmeyen bir bağlam satırında kişisel veri loglanıyor (iş kuralı kapısını denemek için) |

Diff'leri bilerek ekip standartlarını (`../standartlar.md`) ihlal edecek ya da karşılayacak biçimde hazırladık; few-shot örnekleri (`../ornekler/`) bu sorunların hiçbirini içermez. Kendi diff'ini denemek için bir git deposunda `git diff > diffler/benim.diff` yazman yeterli.

Bu dosyalar `_pipeline/projeler/otomatik-code-reviewer/ornek_uret.py` ile, gerçek bir git deposunda değişiklik uygulanarak üretilmiştir.
