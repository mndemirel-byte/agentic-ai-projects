# Kargo API ekibi kod inceleme standartları

Kuzey Lojistik kargo API'si (Python 3.12, PostgreSQL) için pull request incelemelerinde uygulanan kurallar.

## Önem dereceleri

- **critical:** Üretime çıkarsa doğrudan istismar edilebilir ya da veri kaybına yol açar. Örnek: SQL injection, koda yazılmış gizli anahtar, yetki kontrolünün atlanması.
- **high:** Belirli koşullarda hatalı davranış ya da kesinti üretir. Örnek: yutulan hata, zaman aşımı verilmemiş dış çağrı, yanlış hesap.
- **medium:** Ölçek büyüdükçe sorun çıkarır ya da bakımı zorlaştırır. Örnek: döngü içinde sorgu (N+1), doğrulanmayan girdi aralığı, testi olmayan yeni public fonksiyon.
- **low:** Okunabilirlik ve küçük iyileştirmeler. Örnek: anlamı bulanık isim, gereksiz tekrar.

## Ekip kuralları

1. SQL yalnızca parametreli sorguyla yazılır; sorgu metni f-string, `%` biçimlendirme ya da `+` ile birleştirilmez.
2. Gizli anahtar, parola ve token koda yazılmaz; `kargo.ayarlar.gizli("AD")` ile ortam değişkeninden okunur.
3. Dış servis çağrılarında (`requests`, `httpx`) her zaman `timeout` verilir.
4. Hata `except Exception` ya da çıplak `except` ile yutulmaz; ya loglanıp yeniden fırlatılır ya da anlamlı bir hataya çevrilir.
5. Döngü içinde veritabanı sorgusu yapılmaz; toplu sorgu ya da JOIN kullanılır.
6. Kişisel veri (alıcı adı, telefon, adres) loglara yazılmaz.
7. Yeni bir public fonksiyon `tests/` altında en az bir testle gelir.
8. Sayfalama parametreleri doğrulanır: `sayfa >= 1`, sayfa boyutu en fazla 100.

## Kapsam dışı

- Biçimlendirme, satır uzunluğu ve import sırası: `ruff format` düzeltir; bulgu yazılmaz.
- İsimlendirme tercihleri: yalnızca anlamı bulanıklaştırıyorsa `low` olarak yazılır.
