"""Bug triage asistanı — Adım 2: Pydantic şeması ve structured outputs.

Karar, Triage modelinden üretilen JSON şemasına bağlı gelir (output_config.format) ve Pydantic ile yeniden
doğrulanır; schema komutu modele giden şemayı gösterir.

Kullanım:
    python calisma/triage.py schema
    python calisma/triage.py triage raporlar/01_iptal_hatasi.md
"""

import argparse
import json
import math
import os
import sys
import textwrap
from pathlib import Path
from typing import Literal

import anthropic
import yaml
from anthropic import transform_schema
from pydantic import BaseModel, Field

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PRICING_PATH = PROJECT_DIR / "pricing.yaml"

REQUIRED_MODEL_FIELDS = ("key", "name", "id", "input_per_mtok", "output_per_mtok")

# Tek çağrının çıktı sınırı. Sınırda kesilen JSON şemaya uymaz; aynı sınırla yeniden denemek işe yaramaz.
MAX_TOKENS = 2000

# Bir raporun en fazla uzunluğu (karakter). Daha uzun bir metin büyük olasılıkla rapor değil, log dökümüdür.
MAX_REPORT_CHARS = 20000

# Şemadaki enum değerleri (İngilizce) ve ekrandaki Türkçe etiketleri.
IMPACT_LABELS = {"data_loss": "veri ya da para kaybı", "security": "güvenlik", "outage": "kesinti",
                 "degraded": "kısmi bozulma", "cosmetic": "görsel"}
COMPONENT_LABELS = {"mobile_app": "mobil uygulama", "web_panel": "web paneli", "shipment_api": "gönderi API'si",
                    "notifications": "bildirim ve webhook", "payments": "ödeme ve iade"}


# ---------------------------------------------------------------------------
# Şemalar
# ---------------------------------------------------------------------------

# Triage kararının şeması. Alan sırası düşünme sırasıdır: analysis kararlardan önce gelir (Ders 2.2 §3.3).
class Triage(BaseModel):
    summary: str = Field(max_length=120, description="Sorunun tek cümlelik özeti.")
    analysis: str = Field(description="Kararlardan önce kısa gerekçe: etki, kapsam, bileşen ve sorumlu seçimi.")
    impact: Literal["data_loss", "security", "outage", "degraded", "cosmetic"] = Field(
        description="Sorunun etkisi.")
    priority: Literal["P0", "P1", "P2", "P3"] = Field(description="Öncelik; politika system prompt'ta.")
    component: Literal["mobile_app", "web_panel", "shipment_api", "notifications", "payments"] = Field(
        description="Sorunun ait olduğu bileşen.")
    estimated_effort: Literal["XS", "S", "M", "L", "XL"] = Field(description="Tahmini düzeltme eforu.")
    needs_breakdown: bool = Field(description="İş atanmadan önce daha küçük işlere bölünmeli mi?")
    suggested_assignee: str = Field(description="Önerilen sorumlunun ekip listesindeki kullanıcı adı.")
    duplicate_of: str | None = Field(description="Aynı sorunu anlatan açık işin kimliği; yoksa null.")


# schema komutunun gösterdiği şemalar.
SCHEMAS = [("Karar", Triage)]


# ---------------------------------------------------------------------------
# Prompt'lar
# ---------------------------------------------------------------------------

# Karar adımının system prompt'u (Ders 2.1 §3 katmanlarının kısa hâli). Çıktının yapısını API'deki şema belirler.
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

# Kurallar
- Yanıtın, API'de tanımlı JSON şemasına uyar; her alanın talimatı şemadaki açıklamada."""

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

def call_model(client, model: dict, system: str, messages: list[dict], max_tokens: int,
               schema: dict | None = None) -> dict:
    """Tek bir non-streaming çağrı yapar; metni, token sayılarını ve durma nedenini döndürür.

    Modelin `cagri_ayarlari` sözlüğü (pricing.yaml) isteğe eklenir. Şema verilirse output_config.format
    olarak gönderilir; output_config altındaki diğer ayarlar (ör. effort) korunur.
    """
    kwargs = {"model": model["id"], "max_tokens": max_tokens, "system": system, "messages": messages}
    settings = dict(model.get("cagri_ayarlari") or {})
    if schema:
        settings["output_config"] = {**settings.get("output_config", {}),
                                     "format": {"type": "json_schema", "schema": schema}}
    kwargs.update(settings)
    message = client.messages.create(**kwargs)
    text = "".join(block.text for block in message.content if getattr(block, "type", "") == "text")
    return {
        "text": text.strip(),
        "input_tokens": message.usage.input_tokens,
        "output_tokens": message.usage.output_tokens,
        "stop_reason": message.stop_reason,
    }


# ---------------------------------------------------------------------------
# Doğrulama
# ---------------------------------------------------------------------------

# Yeniden denemenin işe yaramayacağı durma nedenleri: model reddetti ya da yanıt sınırda kesildi.
STOP_REASONS = {"refusal": "Model yanıt vermeyi reddetti (stop_reason: refusal).",
                "max_tokens": f"Yanıt {MAX_TOKENS} token sınırında kesildi; JSON eksik."}


class StepStopped(ValueError):
    """Yeniden denenmeyecek yanıt. ValueError'dan türer: yakalanmazsa main tek satırlık hata olarak basar."""

    def __init__(self, reason: str):
        super().__init__(STOP_REASONS[reason])
        self.reason = reason


def parse_reply(result: dict, schema_cls, context: dict | None = None):
    """Şemaya bağlı yanıtı Pydantic modeliyle çözer ve doğrular (Ders 2.4 §3.2).

    API şemayı uygulasa da yerel doğrulama iki şeyi yakalar: API'nin desteklemediği için açıklamaya taşınan
    kısıtlar (ör. max_length) ve bağlam verilmişse iş kuralları. Geçemezse ValidationError fırlatır.
    """
    if result["stop_reason"] in STOP_REASONS:
        raise StepStopped(result["stop_reason"])
    return schema_cls.model_validate_json(result["text"], context=context)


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


def wrap_text(text: str, indent: str = "", width: int = 100) -> str:
    """Metni terminalde okunur satırlara böler."""
    return "\n".join(textwrap.fill(line, width, initial_indent=indent, subsequent_indent=indent) if line.strip() else ""
                     for line in text.strip().splitlines())


def print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [max(len(str(cell)) for cell in column) for column in zip(headers, *rows)]
    for cells in [headers, ["-" * w for w in widths], *rows]:
        print("  ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(cells)).rstrip())


def schema_rows(schema: dict) -> list[list[str]]:
    """API'ye giden şemanın alanlarını tablo satırlarına çevirir: alan, tür, değerler ya da yerel kısıt."""
    kinds = {"string": "metin", "boolean": "evet/hayır", "integer": "tam sayı", "null": "null"}
    rows = []
    for name, prop in schema["properties"].items():
        if "enum" in prop:
            rows.append([name, "enum", ", ".join(str(v) for v in prop["enum"])])
            continue
        if "anyOf" in prop:
            kind = " ya da ".join(kinds.get(p.get("type"), p.get("type")) for p in prop["anyOf"])
        elif prop.get("type") == "array":
            kind = f"liste ({kinds.get(prop['items'].get('type'), '?')})"
        else:
            kind = kinds.get(prop.get("type"), prop.get("type"))
        # transform_schema, API'nin desteklemediği kısıtları açıklamanın sonuna {maxLength: 80} biçiminde taşır
        description = prop.get("description", "")
        note = description[description.rfind("{") + 1:-1] + " (yerelde doğrulanır)" if description.endswith("}") else ""
        rows.append([name, kind, note])
    return rows


def print_triage(triage: dict) -> None:
    print("Karar")
    print(f"  Özet       : {triage['summary']}")
    print(f"  Etki       : {IMPACT_LABELS[triage['impact']]} ({triage['impact']})")
    print(f"  Öncelik    : {triage['priority']}")
    print(f"  Bileşen    : {COMPONENT_LABELS[triage['component']]} ({triage['component']})")
    print(f"  Efor       : {triage['estimated_effort']}  |  bölünmeli: {'evet' if triage['needs_breakdown'] else 'hayır'}")
    print(f"  Sorumlu    : {triage['suggested_assignee']}")
    print(f"  Kopya      : {triage['duplicate_of'] or '—'}")
    print(wrap_text(f"Gerekçe    : {triage['analysis']}", indent="  ", width=110))
    print()


# ---------------------------------------------------------------------------
# Komutlar
# ---------------------------------------------------------------------------

def cmd_schema(args) -> int:
    for title, schema_cls in SCHEMAS:
        schema = transform_schema(schema_cls)
        print(f"{title} ({schema_cls.__name__}): output_config.format ile gönderilir, tüm alanlar zorunlu")
        if args.json:
            print(json.dumps(schema, ensure_ascii=False, indent=2))
        else:
            print_table(["Alan", "Tür", "Değerler / kısıt"], schema_rows(schema))
        print()
    return 0


def cmd_triage(args, client, pricing: dict) -> int:
    model = select_model(pricing, args.model)
    user = REPORT_REQUEST.replace("{report}", read_report(args.report))
    result = call_model(client, model, TRIAGE_SYSTEM, [{"role": "user", "content": user}], MAX_TOKENS,
                        transform_schema(Triage))
    print_triage(parse_reply(result, Triage).model_dump())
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

    p_schema = sub.add_parser("schema", help="Modele giden şemaları ve iş kurallarını göster (çağrı yapmaz)")
    p_schema.add_argument("--json", action="store_true", help="Şemaları API'ye gittiği hâliyle JSON olarak bas")

    p_triage = sub.add_parser("triage", help="Tek bir raporu önceliklendir (ücretli)")
    p_triage.add_argument("report", help="Hata raporu (metin ya da Markdown); '-' verilirse standart girdiden okunur")
    add_run_options(p_triage)
    return parser


def main(argv: list[str] | None = None, client=None) -> int:
    args = build_parser().parse_args(argv)

    try:
        offline = {"schema": cmd_schema}
        if args.command in offline:
            return offline[args.command](args)

        pricing = load_pricing(Path(args.pricing))
        if client is None:
            if not os.environ.get("ANTHROPIC_API_KEY"):
                print("Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.", file=sys.stderr)
                return 2
            client = anthropic.Anthropic()
        paid = {"triage": cmd_triage}
        return paid[args.command](args, client, pricing)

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
