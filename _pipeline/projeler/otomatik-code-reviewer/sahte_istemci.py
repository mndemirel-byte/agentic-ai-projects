"""Önizleme ölçümü için sahte Anthropic istemcisi.

Gerçek API'ye gitmeden düzeni ve akışı görmek için kullanılır. Ürettiği bulgular, kararlar ve token
sayıları temsilidir; önizleme çıktıları "temsili" etiketi taşır ve teslim edilmez.
Non-streaming arayüzü (messages.create → content, usage, stop_reason) taklit eder. İstekte
output_config.format varsa şemaya uyan JSON, yoksa Format katmanındaki metin biçimini döndürür.
Bulgular, user mesajındaki satır numaralı diff'te basit kalıplar aranarak üretilir.
"""

import json
import re
from types import SimpleNamespace

# (kalıp, kategori, önem, mesaj, öneri) — eklenen satırda kalıp geçiyorsa temsili bir bulgu yazılır
KALIPLAR = [
    (r'f"WHERE .*\{', "security", "critical", "Kullanıcı girdisi SQL metnine doğrudan ekleniyor (temsili).",
     "Parametreli sorgu kullan (temsili)."),
    (r'= "kz_', "security", "critical", "Gizli anahtar koda yazılmış (temsili).", "Anahtarı gizli() ile ortamdan oku (temsili)."),
    (r"requests\.post\((?!.*timeout)", "error_handling", "high", "Dış çağrıda zaman aşımı yok (temsili).",
     "timeout parametresi ver (temsili)."),
    (r"except Exception:", "error_handling", "high", "Hata yutuluyor (temsili).", "Hatayı logla ve yeniden fırlat (temsili)."),
    (r"^\s{12}musteri = db\.execute", "performance", "medium", "Döngü içinde sorgu var (temsili).",
     "Müşterileri tek sorguda çek (temsili)."),
]

ETIKET = {"critical": "KRİTİK", "high": "YÜKSEK", "medium": "ORTA", "low": "DÜŞÜK"}


def _bulgular(user: str) -> list[dict]:
    """Numaralı diff'teki eklenen satırları (NNNN +kod) dosya adlarıyla birlikte tarar."""
    bulgular, dosya = [], None
    for satir in user.splitlines():
        if satir.startswith("+++ "):
            dosya = satir[4:].removeprefix("b/")
            continue
        m = re.match(r"^\s*(\d+) \+(.*)$", satir)
        if not m or dosya is None:
            continue
        no, kod = int(m.group(1)), m.group(2)
        for kalip, kategori, onem, mesaj, oneri in KALIPLAR:
            if re.search(kalip, kod):
                bulgular.append({"file": dosya, "line": no, "category": kategori,
                                 "analysis": "Temsili analiz.", "severity": onem, "message": mesaj, "suggestion": oneri})
    return bulgular


class _Mesajlar:
    def create(self, model, max_tokens, messages, system=None, **ayarlar):
        user = messages[0]["content"]
        bulgular = _bulgular(user)
        if "format" in ayarlar.get("output_config", {}):
            karar = "request_changes" if any(b["severity"] in ("critical", "high") for b in bulgular) else "approve"
            metin = json.dumps({"summary": "Temsili özet: değişiklik incelendi.", "findings": bulgular, "verdict": karar},
                               ensure_ascii=False)
        else:
            satirlar = ["Özet: Temsili özet: değişiklik incelendi.", "Bulgular:"]
            satirlar += [f"- [{ETIKET[b['severity']]}] {b['file']}:{b['line']} — {b['message']} Öneri: {b['suggestion']}"
                         for b in bulgular] or ["yok"]
            satirlar.append("Karar: DEĞİŞİKLİK İSTE" if bulgular else "Karar: ONAYLA")
            metin = "\n".join(satirlar)
        girdi = (len(user) + len(system or "")) // 4
        cikti = min(max_tokens, len(metin) // 3 + 3)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=metin)],
            usage=SimpleNamespace(input_tokens=girdi, output_tokens=cikti),
            stop_reason="max_tokens" if cikti >= max_tokens else "end_turn",
        )


class SahteIstemci:
    def __init__(self):
        self.messages = _Mesajlar()
