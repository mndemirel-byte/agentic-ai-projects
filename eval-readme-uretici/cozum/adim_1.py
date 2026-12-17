"""Eval'li README üretici — Adım 1: tek çağrılı README üretimi.

generate komutu bir deponun metin dosyalarını okur, prompt dosyasını system prompt olarak kullanır ve Claude'un
yazdığı README'yi ekrana basar.

Kullanım:
    python calisma/readmegen.py generate repolar/desi-hesap
"""

import argparse
import hashlib
import math
import os
import sys
from pathlib import Path

import anthropic
import yaml

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PRICING_PATH = PROJECT_DIR / "pricing.yaml"
DEFAULT_PROMPT_PATH = PROJECT_DIR / "promptlar" / "v1.md"

REQUIRED_MODEL_FIELDS = ("key", "name", "id", "input_per_mtok", "output_per_mtok")

# README çağrısının çıktı sınırı. Türkçe bir README birkaç yüz satıra çıkmadan 1.500 token'ı geçmez.
MAX_TOKENS = 3000

# Depo okuma sınırları (karakter). Daha büyük bir depo tek çağrıya sığdırılmaz; dosya seçmek gerekir.
MAX_FILE_CHARS = 20000
MAX_REPO_CHARS = 60000

# Modele hiç gitmeyen klasörler ve dosyalar. .env gerçek gizli değerleri taşır; README'ye sızmasın diye okunmaz.
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv"}
SKIP_FILES = {".env"}


# ---------------------------------------------------------------------------
# Prompt'lar
# ---------------------------------------------------------------------------

# README üreticinin user mesajı: yalnızca depo. Üreticinin system prompt'u promptlar/ klasöründeki dosyadan gelir;
# prompt değişikliği kod değişikliği değil, sürümlenen bir veri değişikliğidir (Ders 2.6 §2).
README_REQUEST = "Depo:\n\n{repo}"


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
    for role in ("uretici", "hakem"):
        if (data.get("roller") or {}).get(role) not in keys:
            raise ValueError(f"pricing.yaml: 'roller' altında '{role}' tanımlı modellerden biri olmalı.")
    return data


def select_model(pricing: dict, key: str | None, role: str) -> dict:
    """Komut satırında verilen anahtarı, verilmediyse pricing.yaml'da o rolün modelini seçer."""
    key = key or pricing["roller"][role]
    by_key = {m["key"]: m for m in pricing["models"]}
    if key not in by_key:
        raise ValueError(f"Bilinmeyen model anahtarı: '{key}'. Geçerli anahtarlar: {', '.join(by_key)}")
    return by_key[key]


def load_prompt(path: str) -> dict:
    """Prompt dosyasını okur. Sürüm kimliği dosya adı ve içeriğin kısa özetidir: aynı adla değişen prompt ayırt edilir."""
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"{path}: prompt dosyası boş.")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:7]
    return {"path": Path(path).as_posix(), "version": f"{Path(path).stem}@{digest}", "text": text}


# ---------------------------------------------------------------------------
# Depo okuma
# ---------------------------------------------------------------------------

def collect_files(repo: Path) -> tuple[list[tuple[str, str]], list[str]]:
    """Depodaki metin dosyalarını ad sırasıyla okur. Atlanan dosyaları nedeniyle birlikte ayrıca döndürür."""
    if not repo.is_dir():
        raise ValueError(f"{repo}: klasör bulunamadı.")
    files, skipped, total = [], [], 0
    for path in sorted(p for p in repo.rglob("*") if p.is_file()):
        rel = path.relative_to(repo)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.name in SKIP_FILES:
            skipped.append(f"{rel.as_posix()}: gizli değerler taşıyabilir, okunmadı")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            skipped.append(f"{rel.as_posix()}: UTF-8 değil, okunmadı")
            continue
        if len(text) > MAX_FILE_CHARS:
            skipped.append(f"{rel.as_posix()}: {MAX_FILE_CHARS} karakterden uzun, okunmadı")
            continue
        files.append((rel.as_posix(), text))
        total += len(text)
    if not files:
        raise ValueError(f"{repo}: okunabilir dosya yok.")
    if total > MAX_REPO_CHARS:
        raise ValueError(f"{repo}: dosyalar toplam {total} karakter; tek çağrı için sınır {MAX_REPO_CHARS}.")
    return files, skipped


def pack_repo(name: str, files: list[tuple[str, str]], skipped: list[str]) -> str:
    """Dosyaları modele gidecek tek metne paketler; her dosya yolunu taşıyan bir etiketin içinde durur."""
    parts = [f'<depo ad="{name}">']
    for path, text in files:
        parts.append(f'<dosya yol="{path}">\n{text.rstrip()}\n</dosya>')
    for line in skipped:
        parts.append(f"<atlanan>{line}</atlanan>")
    parts.append("</depo>")
    return "\n".join(parts)


def read_repo(path: str) -> dict:
    """Depoyu okur ve paketler: ad, dosyalar, atlananlar ve modele gidecek metin."""
    repo = Path(path)
    if not repo.is_dir() and not repo.is_absolute():
        repo = PROJECT_DIR / path  # dataset'teki depo yolları proje klasörüne göredir
    files, skipped = collect_files(repo)
    name = repo.resolve().name
    return {"name": name, "files": files, "skipped": skipped, "packed": pack_repo(name, files, skipped)}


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


def generate_readme(client, model: dict, prompt: dict, repo: dict) -> dict:
    """README üretir. Prompt dosyası system prompt olur; depo user mesajında gider. README serbest metindir:
    insan okuyacağı için şemaya bağlanmaz (Ders 2.3 §5.1)."""
    user = README_REQUEST.replace("{repo}", repo["packed"])
    return call_model(client, model, prompt["text"], [{"role": "user", "content": user}], MAX_TOKENS)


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
# Kayıt
# ---------------------------------------------------------------------------

def shown(path: Path) -> str:
    """Yolu proje klasörüne göre, ters bölü kullanmadan yazar."""
    path = path.resolve()
    return (path.relative_to(PROJECT_DIR) if path.is_relative_to(PROJECT_DIR) else path).as_posix()


# ---------------------------------------------------------------------------
# Komutlar
# ---------------------------------------------------------------------------

def cmd_generate(args, client, pricing: dict) -> int:
    model = select_model(pricing, args.model, "uretici")
    prompt = load_prompt(args.prompt)
    repo = read_repo(args.repo)
    result = generate_readme(client, model, prompt, repo)
    print(result["text"])
    print()
    if result["stop_reason"] == "max_tokens":
        print(f"Uyarı: yanıt {MAX_TOKENS} token sınırında kesildi.")
    for line in repo["skipped"]:
        print(f"Atlanan: {line}")
    print(f"Prompt {prompt['version']}  |  {len(repo['files'])} dosya  |  {fmt_usage(usage(model, result))}")
    if args.out:
        Path(args.out).write_text(result["text"] + "\n", encoding="utf-8")
        print(f"Kaydedildi: {shown(Path(args.out))}")
    return 0


# ---------------------------------------------------------------------------
# Giriş noktası
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="readmegen", description="Kod deposundan README üreten ve kalitesini ölçen araç.")
    parser.add_argument("--pricing", default=str(DEFAULT_PRICING_PATH), help="Model, fiyat ve rol dosyası (varsayılan: pricing.yaml)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_generate = sub.add_parser("generate", help="Tek bir depo için README üret (ücretli)")
    p_generate.add_argument("repo", help="Depo klasörü (ör. repolar/desi-hesap)")
    p_generate.add_argument("--prompt", default=str(DEFAULT_PROMPT_PATH), help="System prompt dosyası (varsayılan: promptlar/v1.md)")
    p_generate.add_argument("--model", help="Üretici model anahtarı (varsayılan: pricing.yaml > roller > uretici)")
    p_generate.add_argument("--out", help="README'nin yazılacağı dosya; verilmezse yalnızca ekrana basılır")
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
        paid = {"generate": cmd_generate}
        return paid[args.command](args, client, pricing)

    except FileNotFoundError as e:
        print(f"Hata: dosya bulunamadı: {e.filename}", file=sys.stderr)
        return 2
    except (ValueError, yaml.YAMLError) as e:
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
