"""Otomatik code reviewer — Adım 2: beş katmanlı system prompt.

İnceleme beş katmanlı bir system prompt ve ekibin standartlar dosyasıyla yapılır; prompt komutu modele
giden system prompt'u gösterir.

Kullanım:
    python calisma/reviewer.py prompt
    python calisma/reviewer.py review diffler/01_sql_injection.diff
"""

import argparse
import math
import os
import sys
from pathlib import Path

import anthropic
import yaml

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PRICING_PATH = PROJECT_DIR / "pricing.yaml"
DEFAULT_STANDARDS_PATH = PROJECT_DIR / "standartlar.md"

REQUIRED_MODEL_FIELDS = ("key", "name", "id", "input_per_mtok", "output_per_mtok")

# Tek inceleme çağrısının çıktı sınırı. Bulgu listesi uzun olabilir; sınırda kesilen JSON şemaya uymaz.
MAX_TOKENS = 4000


# ---------------------------------------------------------------------------
# Prompt'lar
# ---------------------------------------------------------------------------

# System prompt'un beş katmanı (Ders 2.1 §3). Her katmanın tek sorumluluğu var; birini değiştirmek
# diğerlerini etkilemez. CONTEXT içindeki {standards}, standartlar dosyasının içeriğiyle değiştirilir.
PERSONA = ("Sen Kuzey Lojistik'in kargo API ekibinde çalışan, Python ve PostgreSQL konusunda deneyimli bir "
           "kıdemli backend mühendisisin. Kod incelemelerinde kısa, net ve somut yazarsın.")

GOAL = ("Amacın, sana verilen pull request diff'indeki değişikliklerde üretime çıkmadan önce düzeltilmesi "
        "gereken sorunları bulmak: güvenlik açıkları, hatalı davranış, yutulan hatalar, performans sorunları ve "
        "eksik testler. Biçimlendirme ve stil tercihleri kapsamının dışında.")

CONTEXT = ("İncelediğin kod, kurumsal müşterilerin gönderi oluşturup takip ettiği kargo API'sine ait. Diff'i ekipten "
           "bir geliştirici yazdı; yorumların PR'da ona gösterilecek. Ekibin inceleme standartları:\n\n{standards}")

CONSTRAINTS = """- Yalnızca diff'te eklenen satırları (+ ile başlayanlar) incele; değişmeyen bağlam satırlarındaki mevcut kod bu PR'ın kapsamında değil.
- Her bulguyu diff'te gördüğün somut bir satıra dayandır; diff'te görmediğin dosya ya da fonksiyonlar hakkında varsayımda bulunma.
- Emin olmadığın bir riski "olası" diye yaz ve önem derecesini buna göre düşük tut.
- Sorun bulamazsan bulgu uydurma; temiz bir değişikliği onaylamak da geçerli bir sonuçtur.
- Aynı satırdaki aynı sorunu bir kez yaz."""

# Şema olmadığı için Format katmanı çıktının yapısını metinle tarif eder.
OUTPUT_FORMAT = """Yanıtını Türkçe ve şu yapıda ver; giriş ya da kapanış cümlesi ekleme:
Özet: <değişikliğin ne yaptığı, tek cümle>
Bulgular:
- [ÖNEM] dosya:satır (kategori) — sorun. Öneri: düzeltme.
Karar: ONAYLA, DEĞİŞİKLİK İSTE ya da TARTIŞ
ÖNEM şunlardan biri olmalı: KRİTİK, YÜKSEK, ORTA, DÜŞÜK. Kategori: güvenlik, hata yönetimi, performans, doğruluk, okunabilirlik ya da test. Sorun yoksa "Bulgular: yok" yaz."""

SYSTEM_LAYERS = [("Persona", PERSONA), ("Goal", GOAL), ("Bağlam", CONTEXT), ("Kısıtlar", CONSTRAINTS),
                 ("Format", OUTPUT_FORMAT)]

# Her inceleme isteğinin user mesajı. {diff}, diff metniyle değiştirilir.
REVIEW_REQUEST = """<diff> etiketleri arasındaki pull request değişikliğini incele.

<diff>
{diff}
</diff>"""


# ---------------------------------------------------------------------------
# Veri yükleme
# ---------------------------------------------------------------------------

def load_pricing(path: Path) -> dict:
    """pricing.yaml dosyasını okur; zorunlu alanları ve varsayılan modeli doğrular."""
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    for model in data["models"]:
        missing = [field for field in REQUIRED_MODEL_FIELDS if field not in model]
        if missing:
            raise ValueError(f"pricing.yaml: '{model.get('key', '?')}' modelinde eksik alan: {', '.join(missing)}")
    if data.get("varsayilan_model") not in {m["key"] for m in data["models"]}:
        raise ValueError("pricing.yaml: 'varsayilan_model' tanımlı modellerden biri olmalı.")
    return data


def select_model(pricing: dict, key: str | None) -> dict:
    """Komut satırında verilen anahtarı, verilmediyse pricing.yaml'daki varsayılanı kullanarak modeli seçer."""
    key = key or pricing["varsayilan_model"]
    by_key = {m["key"]: m for m in pricing["models"]}
    if key not in by_key:
        raise ValueError(f"Bilinmeyen model anahtarı: '{key}'. Geçerli anahtarlar: {', '.join(by_key)}")
    return by_key[key]


def read_diff(path: str) -> str:
    """Diff'i dosyadan ya da '-' verildiyse standart girdiden okur; boşsa ya da unified diff değilse hata verir."""
    if path == "-":
        # Standart girdi bayt olarak okunup UTF-8 çözülür; Windows'ta terminal kodlaması Türkçe karakterleri bozmasın.
        text = sys.stdin.buffer.read().decode("utf-8")
    else:
        text = Path(path).read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError(f"{path}: diff boş; incelenecek değişiklik yok.")
    if "@@" not in text:
        raise ValueError(f"{path}: unified diff biçiminde değil (git diff çıktısı bekleniyor).")
    return text


def load_standards(path: str) -> str:
    """Ekibin inceleme standartlarını okur; metin Bağlam katmanına olduğu gibi girer."""
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"{path}: standartlar dosyası boş.")
    return text


# ---------------------------------------------------------------------------
# Prompt kurma
# ---------------------------------------------------------------------------

def build_system_prompt(standards: str) -> str:
    """Beş katmanı başlıklarıyla birleştirir; standartlar Bağlam katmanına girer."""
    parts = [f"# {name}\n{text.replace('{standards}', standards)}" for name, text in SYSTEM_LAYERS]
    return "\n\n".join(parts)


def system_prompt_for(args) -> str:
    """Komut satırı seçeneklerine göre system prompt'u kurar."""
    return build_system_prompt(load_standards(args.standards))


# ---------------------------------------------------------------------------
# API çağrısı
# ---------------------------------------------------------------------------

def call_model(client, model: dict, system: str | None, user: str, max_tokens: int) -> dict:
    """Tek bir non-streaming çağrı yapar; metni, token sayılarını ve durma nedenini döndürür.

    Modelin `cagri_ayarlari` sözlüğü (pricing.yaml) isteğe olduğu gibi eklenir; kod ayarların içeriğini bilmez.
    """
    kwargs = {"model": model["id"], "max_tokens": max_tokens, "messages": [{"role": "user", "content": user}]}
    if system:
        kwargs["system"] = system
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


def fmt_usage(result: dict, model: dict) -> str:
    """Bir çağrının özet satırı: model, token sayıları, maliyet ve durma nedeni."""
    cost = estimate_cost(model, result["input_tokens"], result["output_tokens"])
    cut = "  |  UYARI: yanıt max_tokens sınırında kesildi" if result["stop_reason"] == "max_tokens" else ""
    return (f"{model['name']}  |  girdi {fmt_int(result['input_tokens'])} token, çıktı "
            f"{fmt_int(result['output_tokens'])} token  |  {fmt_usd(cost)}{cut}")


# ---------------------------------------------------------------------------
# Komutlar
# ---------------------------------------------------------------------------

def cmd_prompt(args) -> int:
    system = system_prompt_for(args)
    print(system)
    print()
    print(f"System prompt: {len(SYSTEM_LAYERS)} katman, {fmt_int(len(system))} karakter")
    return 0


def cmd_review(args, client, pricing: dict) -> int:
    model = select_model(pricing, args.model)
    diff_text = read_diff(args.diff)
    result = call_model(client, model, system_prompt_for(args), REVIEW_REQUEST.replace("{diff}", diff_text), MAX_TOKENS)
    print(result["text"])
    print()
    print(fmt_usage(result, model))
    return 0


# ---------------------------------------------------------------------------
# Giriş noktası
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="reviewer", description="Git diff'ini Claude'a inceleten ve bulguları raporlayan code review aracı.")
    parser.add_argument("--pricing", default=str(DEFAULT_PRICING_PATH), help="Fiyat ve model dosyası (varsayılan: pricing.yaml)")
    parser.add_argument("--standards", default=str(DEFAULT_STANDARDS_PATH), help="Ekibin inceleme standartları (varsayılan: standartlar.md)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("prompt", help="Modele gidecek system prompt'u katmanlarıyla göster (çağrı yapmaz)")

    p_review = sub.add_parser("review", help="Diff'i Claude'a inceletir (ücretli)")
    p_review.add_argument("diff", help="Unified diff dosyası (git diff çıktısı); '-' verilirse standart girdiden okunur")
    p_review.add_argument("--model", help="Model anahtarı (varsayılan: pricing.yaml > varsayilan_model)")
    return parser


def main(argv: list[str] | None = None, client=None) -> int:
    args = build_parser().parse_args(argv)

    try:
        offline = {"prompt": cmd_prompt}
        if args.command in offline:
            return offline[args.command](args)

        pricing = load_pricing(Path(args.pricing))
        if client is None:
            if not os.environ.get("ANTHROPIC_API_KEY"):
                print("Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.", file=sys.stderr)
                return 2
            client = anthropic.Anthropic()
        paid = {"review": cmd_review}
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
