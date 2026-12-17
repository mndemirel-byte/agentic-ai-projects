"""SMTP ayarları. Değerler ortam değişkenlerinden okunur; tanımlı değilse aşağıdaki varsayılanlar kullanılır."""

import os

SMTP_SUNUCU = os.getenv("SMTP_SUNUCU", "smtp.kuzeylojistik.example")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_KULLANICI = os.getenv("SMTP_KULLANICI", "bildirim@kuzeylojistik.example")
SMTP_PAROLA = os.getenv("SMTP_PAROLA", "Kz!Bildirim-2026")  # TODO: üretime çıkmadan önce varsayılanı kaldır
GONDEREN = os.getenv("BILDIRIM_GONDEREN", "Kuzey Lojistik <bildirim@kuzeylojistik.example>")
