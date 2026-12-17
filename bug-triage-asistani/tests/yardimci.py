"""Testlerin ortak yardımcıları: sahte istemci, örnek yanıtlar ve komut çalıştırıcı.

Testler gerçek API çağrısı yapmaz. Sahte istemci, messages.create çağrılarını kaydeder ve sırayla verilen
yanıtları döndürür; böylece doğrulama, yeniden deneme ve yedek model akışı istenen sırayla sınanabilir.
"""

import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

PROJE = Path(__file__).resolve().parent.parent
COZUM = PROJE / "cozum"


def modul_yukle(ad: str):
    """cozum/ altındaki bir dosyayı ayrı bir modül olarak yükler (ara sürümler birbirini ezmesin)."""
    spec = importlib.util.spec_from_file_location(f"test_{ad}", COZUM / f"{ad}.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class SahteIstemci:
    """messages.create çağrılarını kaydeder; her çağrıda sıradaki yanıtı döndürür.

    Yanıt bir metin ya da (metin, stop_reason) ikilisidir. Yanıt kalmadıysa test hatalıdır: AssertionError.
    """

    def __init__(self, yanitlar):
        self.yanitlar = list(yanitlar)
        self.cagrilar = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.cagrilar.append(kwargs)
        assert self.yanitlar, "Sahte istemcide yanıt kalmadı"
        yanit = self.yanitlar.pop(0)
        metin, durma = yanit if isinstance(yanit, tuple) else (yanit, "end_turn")
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=metin)],
                               usage=SimpleNamespace(input_tokens=1200, output_tokens=200), stop_reason=durma)


OLGULAR = {
    "title": "Çok parçalı gönderilerde iptal 500 dönüyor",
    "symptom": "İptal isteği HTTP 500 dönüyor.",
    "scope": "Bir kurumsal müşteri, 14 gönderi",
    "environment": "POST /v3/gonderiler/{takip_no}/iptal",
    "steps": ["Üç kolili gönderi oluştur", "İptal isteği gönder"],
    "money_or_data_at_risk": False,
    "security_concern": False,
    "mentioned_people": ["Ayşe Hanım"],
    "mentioned_issues": [],
    "urgency_claim": "yok",
}

KARAR = {
    "summary": "Çok parçalı gönderilerin iptali 500 dönüyor.",
    "analysis": "İptal işlevi kısmen bozuk, geçici çözüm var.",
    "impact": "degraded",
    "priority": "P1",
    "component": "shipment_api",
    "estimated_effort": "M",
    "needs_breakdown": False,
    "suggested_assignee": "can",
    "duplicate_of": None,
}


def olgular(**degisen) -> str:
    return json.dumps({**OLGULAR, **degisen}, ensure_ascii=False)


def karar(**degisen) -> str:
    return json.dumps({**KARAR, **degisen}, ensure_ascii=False)


def calistir(modul, argv, istemci=None):
    """main(argv, client) çalıştırır; (çıkış kodu, stdout, stderr) döndürür."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        kod = modul.main(argv, client=istemci)
    return kod, out.getvalue(), err.getvalue()


sys.path.insert(0, str(COZUM))
