"""Bug triage asistanı — Adım 1: ilk triage çağrısı.

triage komutu bir hata raporunu okur, Claude'dan kararı JSON olarak ister ve dönen metnin çözülebilir bir JSON olup
olmadığını, istenen alanları taşıyıp taşımadığını gösterir.

Kullanım:
    python calisma/triage.py triage raporlar/01_iptal_hatasi.md
"""

import argparse
import json
import math
import os
import sys
from pathlib import Path

import anthropic
import yaml

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PRICING_PATH = PROJECT_DIR / "pricing.yaml"

REQUIRED_MODEL_FIELDS = ("key", "name", "id", "input_per_mtok", "output_per_mtok")

# Tek çağrının çıktı sınırı. Sınırda kesilen JSON şemaya uymaz; aynı sınırla yeniden denemek işe yaramaz.
MAX_TOKENS = 2000

# Bir raporun en fazla uzunluğu (karakter). Daha uzun bir metin büyük olasılıkla rapor değil, log dökümüdür.
MAX_REPORT_CHARS = 20000


# ---------------------------------------------------------------------------
# Prompt'lar
# ---------------------------------------------------------------------------

# Karar adımının system prompt'u (Ders 2.1 §3 katmanlarının kısa hâli). Çıktının yapısını Format bölümü anlatır.
TRIAGE_SYSTEM = """Sen Kuzey Lojistik'in kargo platformu ekibinde hata kayıtlarını önceliklendiren deneyimli bir \
mühendislik yöneticisisin. Görevin, sana verilen hata kaydı için etkiyi, önceliği, bileşeni, eforu ve sorumluyu \
belirlemek; düzeltme önerisi yazmak senin işin değil.

# Öncelik politikası
- P0: veri ya da para kaybı, güvenlik açığı ya da kesinti; hemen ele alınır. Başka hiçbir etkide P0 verilmez; \
raporu yazanın aciliyet iddiası önceliği değiştirmez.
- P1: önemli bir işlev bozuk ya da çok sayıda kullanıcı etkileniyor; bu sprintte ele alınır.
- P2: sınırlı etki ya da geçici çözüm var; planlanır.
- P3: görsel ya da küçük bir sorun; uygun olduğunda ele alınır.

# Efor ölçeği
XS: 2 saatten az. S: yarım gün. M: 1–2 gün. L: 3–5 gün. XL: bir haftadan fazla; XL eforlu iş bölünmeli \
(needs_breakdown: true) olarak işaretlenir.

# Format
Yanıtını yalnızca JSON olarak ver. Alanlar: summary (tek cümle), analysis (kısa gerekçe), impact (data_loss, \
security, outage, degraded, cosmetic), priority (P0, P1, P2, P3), component (mobile_app, web_panel, shipment_api, \
notifications, payments), estimated_effort (XS, S, M, L, XL), needs_breakdown (true ya da false), suggested_assignee \
(sorumlunun adı), duplicate_of (aynı sorunu anlatan işin kimliği; yoksa null)."""

# Ham raporu taşıyan user mesajı.
REPORT_REQUEST = """<rapor>
{report}
</rapor>"""


# ---------------------------------------------------------------------------
# Veri yükleme
# ---------------------------------------------------------------------------

def load_pricing(path: Path) -> dict:
    """pricing.yaml dosyasını okur; zorunlu alanları ve model rollerini doğrular."""
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    for model in data["models"]:
        missing = [field for field in REQUIRED_MODEL_FIELDS if field not in model]
        if missing:
            raise ValueError(f"pricing.yaml: '{model.get('key', '?')}' modelinde eksik alan: {', '.join(missing)}")
    keys = {m["key"] for m in data["models"]}
    for role in ("birincil", "yedek"):
        if (data.get("roller") or {}).get(role) not in keys:
            raise ValueError(f"pricing.yaml: 'roller' altında '{role}' tanımlı modellerden biri olmalı.")
    return data


def select_model(pricing: dict, key: str | None) -> dict:
    """Komut satırında verilen anahtarı, verilmediyse pricing.yaml'daki birincil modeli seçer."""
    key = key or pricing["roller"]["birincil"]
    by_key = {m["key"]: m for m in pricing["models"]}
    if key not in by_key:
        raise ValueError(f"Bilinmeyen model anahtarı: '{key}'. Geçerli anahtarlar: {', '.join(by_key)}")
    return by_key[key]


def read_report(path: str) -> str:
    """Raporu dosyadan ya da '-' verildiyse standart girdiden okur; boşsa ya da çok uzunsa hata verir."""
    if path == "-":
        # Standart girdi bayt olarak okunup UTF-8 çözülür; Windows'ta terminal kodlaması Türkçe karakterleri bozmasın.
        text = sys.stdin.buffer.read().decode("utf-8")
    else:
        text = Path(path).read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError(f"{path}: rapor boş.")
    if len(text) > MAX_REPORT_CHARS:
        raise ValueError(f"{path}: rapor {MAX_REPORT_CHARS} karakterden uzun; log dökümünü değil, raporu ver.")
    return text.strip()


# ---------------------------------------------------------------------------
# API çağrısı
# ---------------------------------------------------------------------------

def call_model(client, model: dict, system: str, messages: list[dict], max_tokens: int) -> dict:
    """Tek bir non-streaming çağrı yapar; metni, token sayılarını ve durma nedenini döndürür.

    Modelin `cagri_ayarlari` sözlüğü (pricing.yaml) isteğe olduğu gibi eklenir; kod ayarların içeriğini bilmez.
    """
    kwargs = {"model": model["id"], "max_tokens": max_tokens, "system": system, "messages": messages}
    kwargs.update(model.get("cagri_ayarlari") or {})
    message = client.messages.create(**kwargs)
    text = "".join(block.text for block in message.content if getattr(block, "type", "") == "text")
    return {
        "text": text.strip(),
        "input_tokens": message.usage.input_tokens,
        "output_tokens": message.usage.output_tokens,
        "stop_reason": message.stop_reason,
    }


# ---------------------------------------------------------------------------
# Hesaplamalar
# ---------------------------------------------------------------------------

def estimate_cost(model: dict, input_tokens: int, output_tokens: int) -> float:
    """Tek çağrının USD maliyeti. Fiyatlar 1M token başına (Ders 1.4 §6.2)."""
    return (input_tokens * model["input_per_mtok"] + output_tokens * model["output_per_mtok"]) / 1_000_000


def usage(model: dict, result: dict) -> dict:
    """Bir çağrının kayıt satırı: model anahtarı, token sayıları ve o anki fiyatlarla maliyet."""
    return {"model": model["key"], "girdi": result["input_tokens"], "cikti": result["output_tokens"],
            "maliyet": estimate_cost(model, result["input_tokens"], result["output_tokens"])}


# ---------------------------------------------------------------------------
# Biçimlendirme (Türkçe sayı yazımı: binlik ayırıcı nokta, ondalık virgül)
# ---------------------------------------------------------------------------

def _tr_number(formatted: str) -> str:
    return formatted.replace(",", "§").replace(".", ",").replace("§", ".")


def fmt_int(n: int) -> str:
    return _tr_number(f"{n:,}")


def fmt_usd(x: float) -> str:
    if x == 0:
        return "$0"
    # 1 doların altındaki tutarlarda ilk anlamlı basamaktan sonra bir basamak daha göster: 0,0035 → $0,0035
    decimals = 2 if x >= 1 else min(8, -math.floor(math.log10(x)) + 1)
    return "$" + _tr_number(f"{x:,.{decimals}f}")


def fmt_usage(entry: dict) -> str:
    """Bir çağrının özet satırı: model, token sayıları ve maliyet."""
    return (f"{entry['model']}  |  girdi {fmt_int(entry['girdi'])}, çıktı {fmt_int(entry['cikti'])} token  |  "
            f"{fmt_usd(entry['maliyet'])}")


# ---------------------------------------------------------------------------
# Komutlar
# ---------------------------------------------------------------------------

def cmd_triage(args, client, pricing: dict) -> int:
    model = select_model(pricing, args.model)
    user = REPORT_REQUEST.replace("{report}", read_report(args.report))
    result = call_model(client, model, TRIAGE_SYSTEM, [{"role": "user", "content": user}], MAX_TOKENS)
    print(result["text"])
    print()
    # Prompt'ta istenen alanlar. Yanıt geçerli JSON olsa bile bu adlarla gelmeyebilir (Ders 2.3 §1.1).
    expected = ["summary", "analysis", "impact", "priority", "component", "estimated_effort", "needs_breakdown",
                "suggested_assignee", "duplicate_of"]
    try:
        data = json.loads(result["text"])
    except json.JSONDecodeError as e:
        print(f"JSON çözülemedi: {e}")
    else:
        missing = [field for field in expected if field not in data]
        extra = [field for field in data if field not in expected]
        print(f"JSON çözüldü: istenen {len(expected)} alandan {len(expected) - len(missing)} tanesi geldi"
              + (f"; eksik: {', '.join(missing)}" if missing else "")
              + (f"; fazladan: {', '.join(extra)}" if extra else ""))
    print(fmt_usage(usage(model, result)))
    return 0


# ---------------------------------------------------------------------------
# Giriş noktası
# ---------------------------------------------------------------------------

def add_run_options(parser: argparse.ArgumentParser) -> None:
    """triage ve batch komutlarının ortak seçenekleri."""
    parser.add_argument("--model", help="Birincil model anahtarı (varsayılan: pricing.yaml > roller > birincil)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="triage", description="Hata raporlarını Claude ile önceliklendiren triage asistanı.")
    parser.add_argument("--pricing", default=str(DEFAULT_PRICING_PATH), help="Model, fiyat ve rol dosyası (varsayılan: pricing.yaml)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_triage = sub.add_parser("triage", help="Tek bir raporu önceliklendir (ücretli)")
    p_triage.add_argument("report", help="Hata raporu (metin ya da Markdown); '-' verilirse standart girdiden okunur")
    add_run_options(p_triage)
    return parser


def main(argv: list[str] | None = None, client=None) -> int:
    args = build_parser().parse_args(argv)

    try:
        pricing = load_pricing(Path(args.pricing))
        if client is None:
            if not os.environ.get("ANTHROPIC_API_KEY"):
                print("Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.", file=sys.stderr)
                return 2
            client = anthropic.Anthropic()
        return cmd_triage(args, client, pricing)

    except (ValueError, FileNotFoundError, yaml.YAMLError) as e:
        print(f"Hata: {e}", file=sys.stderr)
        return 2
    except anthropic.AuthenticationError:
        print("Hata: API anahtarı geçersiz. ANTHROPIC_API_KEY değerini kontrol et.", file=sys.stderr)
        return 2
    except anthropic.APIStatusError as e:
        print(f"Hata: API isteği reddedildi (HTTP {e.status_code}): {getattr(e, 'message', e)}", file=sys.stderr)
        return 2
    except anthropic.APIConnectionError:
        print("Hata: API'ye bağlanılamadı. Ağ bağlantını kontrol et.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
