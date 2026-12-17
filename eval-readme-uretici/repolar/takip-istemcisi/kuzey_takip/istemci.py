"""Gönderi takip API'si (v2) için ince bir istemci.

Adres ve erişim anahtarı ortam değişkenlerinden okunur; kurucuya verilirse onlar kullanılır.
"""

import os

import requests

VARSAYILAN_URL = "https://takip.kuzeylojistik.example/api/v2"


class TakipHatasi(Exception):
    """API bir hata döndürdüğünde ya da gönderi bulunamadığında fırlatılır."""


class TakipIstemcisi:
    def __init__(self, api_url: str | None = None, token: str | None = None, zaman_asimi: float = 10.0):
        self.api_url = (api_url or os.environ.get("KUZEY_TAKIP_URL") or VARSAYILAN_URL).rstrip("/")
        self.token = token or os.environ.get("KUZEY_TAKIP_TOKEN")
        if not self.token:
            raise TakipHatasi("Erişim anahtarı yok: KUZEY_TAKIP_TOKEN ortam değişkenini tanımla.")
        self.zaman_asimi = zaman_asimi

    def _get(self, yol: str) -> dict:
        yanit = requests.get(f"{self.api_url}{yol}", headers={"Authorization": f"Bearer {self.token}"},
                             timeout=self.zaman_asimi)
        if yanit.status_code == 404:
            raise TakipHatasi(f"Gönderi bulunamadı: {yol}")
        if not yanit.ok:
            raise TakipHatasi(f"API hatası (HTTP {yanit.status_code})")
        return yanit.json()

    def durum(self, gonderi_no: str) -> dict:
        """Gönderinin son durumu: {'gonderi_no', 'durum', 'konum', 'guncellendi'}."""
        return self._get(f"/gonderiler/{gonderi_no}")

    def gecmis(self, gonderi_no: str) -> list[dict]:
        """Gönderinin tüm hareketleri, eskiden yeniye."""
        return self._get(f"/gonderiler/{gonderi_no}/hareketler")["hareketler"]
