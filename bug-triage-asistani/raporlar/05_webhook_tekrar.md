Kaynak: Entegrasyon destek kaydı

Pazaryeri ortağımız Kumsal Market'in yazılım ekibinden gelen e-posta:

> Hi, we are receiving the "delivered" webhook for the same shipment two or three times within a minute. Our system creates a new invoice for every webhook, so some customers got duplicate invoices before we added our own de-duplication. Example tracking numbers: KZ4471902, KZ4471977. This started around last Thursday.

Not: Bu, geçen ay kapattığımız BUG-0981'deki sorunun aynısı gibi duruyor; o zaman da teslim webhook'u tekrar ediyordu. Ortak kendi tarafında tekrarları ayıkladığı için şu an yeni mükerrer fatura oluşmuyor.
