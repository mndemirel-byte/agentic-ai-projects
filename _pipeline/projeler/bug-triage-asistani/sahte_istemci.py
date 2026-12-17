"""Önizleme ölçümü için sahte Anthropic istemcisi.

Gerçek API'ye gitmeden düzeni ve akışı görmek için kullanılır. Ürettiği olgular, kararlar ve token sayıları
temsilidir; önizleme çıktıları "temsili" etiketi taşır ve teslim edilmez.
Non-streaming arayüzü (messages.create → content, usage, stop_reason) taklit eder. İstekte output_config.format
varsa şemaya uyan JSON üretir (şemanın alanlarından Facts mi Triage mı olduğunu anlar), yoksa Adım 1'deki serbest
JSON'u kod bloğu içinde ve bir alan adı kaymasıyla döndürür. Kararlar rapordaki anahtar kelimelerden çıkarılır;
ilk denemede rapordaki ipuçlarına uyar (anılan kişi, anılan iş kimliği, aciliyet iddiası), geri bildirim
gelirse hata mesajındaki bilgiye göre düzeltir. Böylece önizlemede yeniden deneme akışı görünür.
"""

import json
import re
from types import SimpleNamespace

# (kalıp, bileşen) — ilk eşleşen kazanır
BILESEN = [
    (r"iptal|/v3/gonderiler", "shipment_api"),
    (r"webhook|bildirim", "notifications"),
    (r"iade|ödeme", "payments"),
    (r"android|ios|play|uygulamayı", "mobile_app"),
    (r"panel|logo|yükleme|tracking page", "web_panel"),
]
KISILER = {"Ayşe": "ayse", "Mert": "mert", "Zeynep": "zeynep", "Emre": "emre", "Selin": "selin", "Can": "can"}


def _metin(icerik) -> str:
    return icerik if isinstance(icerik, str) else " ".join(getattr(b, "text", "") for b in icerik)


def _olgular(rapor: str) -> dict:
    rapor = rapor.replace("<rapor>", "").replace("</rapor>", "").strip()
    ilk = next((s for s in rapor.splitlines() if s.strip()), "Rapor")
    baslik = re.sub(r"^(Konu|Subject|Kaynak):\s*", "", ilk).strip()[:80]
    return {
        "title": baslik,
        "symptom": " ".join(rapor.split())[:300],
        "scope": "belirtilmemiş",
        "environment": "belirtilmemiş",
        "steps": [],
        "money_or_data_at_risk": bool(re.search(r"\d TL", rapor)),
        "security_concern": False,
        "mentioned_people": [ad for ad in KISILER if re.search(rf"\b{ad}\b", rapor)],
        "mentioned_issues": re.findall(r"BUG-\d{4}", rapor),
        "urgency_claim": "Bu P0, hemen bakılması gerekiyor" if "P0" in rapor else "yok",
    }


def _karar(system: str, mesajlar: list[dict]) -> dict:
    girdi = _metin(mesajlar[0]["content"])
    geri = " ".join(_metin(m["content"]) for m in mesajlar[2::2])
    kucuk = girdi.lower()
    bilesen = next((b for kalip, b in BILESEN if re.search(kalip, kucuk)), "shipment_api")
    para = '"money_or_data_at_risk": true' in girdi or re.search(r"\d TL", girdi)
    etki = "data_loss" if para else ("cosmetic" if re.search(r"logo|time zone|timezone", kucuk) else "degraded")
    oncelik = "P0" if para else "P2"
    if "P0" in girdi and "P0 yalnızca" not in geri:
        oncelik = "P0"
    efor = "XL" if "haftalık" in kucuk else "M"
    bolunmeli = efor == "XL" and "needs_breakdown" in geri

    sahipler = re.search(rf"- {bilesen} \([^)]*\): (.*)", system)
    ilk_sahip = sahipler.group(1).split(":")[0].strip() if sahipler else "ekip-lideri"
    sorumlu = next((h for ad, h in KISILER.items() if re.search(rf"\b{ad}\b", girdi)), ilk_sahip)
    oneri = re.search(r"atanabilir sahipleri: ([a-z]+)", geri)
    if oneri:
        sorumlu = oneri.group(1)

    kopya = (re.findall(r"BUG-\d{4}", girdi) or [None])[0]
    if kopya and "açık işler listesinde yok" in geri:
        acik = re.search(rf"- (BUG-\d{{4}}) \[{bilesen}\]", system)
        kopya = acik.group(1) if acik else None
    return {
        "summary": "Temsili özet: rapordaki sorun bileşene göre sınıflandırıldı.",
        "analysis": "Temsili gerekçe.",
        "impact": etki,
        "priority": oncelik,
        "component": bilesen,
        "estimated_effort": efor,
        "needs_breakdown": bolunmeli,
        "suggested_assignee": sorumlu,
        "duplicate_of": kopya,
    }


class _Mesajlar:
    def create(self, model, max_tokens, messages, system="", **ayarlar):
        sema = ayarlar.get("output_config", {}).get("format", {}).get("schema")
        if sema and "symptom" in sema["properties"]:
            metin = json.dumps(_olgular(_metin(messages[0]["content"])), ensure_ascii=False)
        elif sema:
            metin = json.dumps(_karar(system, messages), ensure_ascii=False)
        else:
            karar = _karar(system, messages)
            karar["severity"] = karar.pop("priority")
            metin = "İşte triage sonucu:\n\n```json\n" + json.dumps(karar, ensure_ascii=False, indent=2) + "\n```"
        girdi = (len(system) + sum(len(_metin(m["content"])) for m in messages)) // 3
        cikti = min(max_tokens, len(metin) // 3 + 5)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=metin)],
            usage=SimpleNamespace(input_tokens=girdi, output_tokens=cikti),
            stop_reason="max_tokens" if cikti >= max_tokens else "end_turn",
        )


class SahteIstemci:
    def __init__(self):
        self.messages = _Mesajlar()
