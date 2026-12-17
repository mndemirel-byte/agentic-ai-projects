Konu: Çok parçalı gönderilerde iptal hatası

Merhaba,

Kurumsal müşterimiz Yelken Tekstil'den bugün üç ayrı şikâyet geldi. Panelden ya da API üzerinden çok parçalı (birden fazla koli içeren) bir gönderiyi iptal etmeye çalıştıklarında `POST /v3/gonderiler/{takip_no}/iptal` isteği HTTP 500 dönüyor. Tek kolilik gönderilerde iptal sorunsuz çalışıyor.

Denediğimiz adımlar:
1. Üç kolili bir gönderi oluştur.
2. Kurye teslim almadan önce iptal isteği gönder.
3. Yanıt: 500 Internal Server Error, gövdede "unexpected error".

Şimdilik bu gönderileri müşteri hizmetleri üzerinden telefonla elle iptal ediyoruz. Bugün itibarıyla 14 gönderi etkilendi.

Geçen ay iptal uç noktasındaki benzer bir sorunu Ayşe Hanım çözmüştü; bu kaydı da ona iletirseniz çok seviniriz.

Burcu Şahin
Kurumsal Müşteri Temsilcisi
