Konu: Toplu gönderi yüklemesi büyük dosyalarda zaman aşımına düşüyor

Web panelindeki "Excel ile toplu gönderi oluştur" özelliği 2.000 satıra kadar sorunsuz çalışıyor. Yılbaşı kampanyaları için müşterilerimiz 10.000–25.000 satırlık dosyalar yüklemeye başladı; bu dosyalarda yükleme 60 saniye sonra zaman aşımına düşüyor ve hiçbir gönderi oluşmuyor. Müşteriler dosyayı 2.000 satırlık parçalara bölerek idare ediyor.

Teknik ekipten aldığım bilgiye göre yükleme tek bir HTTP isteği içinde, satır satır ve senkron işleniyor. Kalıcı çözüm için yüklemenin arka plan işine taşınması, ilerleme durumunun gösterilmesi ve hatalı satırların ayrıca raporlanması gerekiyor; bu birkaç haftalık bir iş gibi görünüyor.

Kemal Yurt
Ürün Yönetimi
