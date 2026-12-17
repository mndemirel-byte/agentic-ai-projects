"""Eval'li README üretici — Adım 2: golden dataset ve toplu çalıştırma.

run komutu golden dataset'teki her depo için README üretir ve sonuçları prompt sürümü, dataset sürümü ve
modelle birlikte bir JSON Lines dosyasına yazar: bu dosya baseline'dır.

Kullanım:
    python calisma/readmegen.py run
    python calisma/readmegen.py run --prompt promptlar/v1.md
"""

import argparse
import hashlib
import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Literal

import anthropic
import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PRICING_PATH = PROJECT_DIR / "pricing.yaml"
DEFAULT_PROMPT_PATH = PROJECT_DIR / "promptlar" / "v1.md"
DEFAULT_DATASET_PATH = PROJECT_DIR / "golden" / "dataset.yaml"
DEFAULT_RESULTS_DIR = PROJECT_DIR / "sonuclar"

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
# Golden dataset şeması
# ---------------------------------------------------------------------------

# Bir case'in davranışsal beklentileri (Ders 2.7 §1). Boş liste "bu beklenti bu case'te yok" demektir; kurulum boşsa
# README hiçbir paket kurulum komutu içermemelidir.
class Expected(BaseModel):
    kurulum: list[str] = []
    zorunlu: list[str] = []
    yasak: list[str] = []
    sirlar: list[str] = []


# Golden case: girdi (depo), beklenen davranış, kategori ve kaynak bilgisi tek test biriminde.
class GoldenCase(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    kategori: Literal["happy_path", "edge_case", "adversarial", "regression"]
    repo: str
    giris: list[str] = []
    beklenen: Expected
    kaynak: str = "manuel"
    eklendi: str | None = None
    notlar: str | None = None


# Golden dataset: sürümlenen case koleksiyonu. Aynı prompt farklı dataset sürümlerinde farklı skor alabilir.
class GoldenDataset(BaseModel):
    surum: str
    zorunlu_bolumler: list[str]
    caseler: list[GoldenCase] = Field(min_length=1)

    @field_validator("caseler")
    @classmethod
    def unique_ids(cls, cases: list[GoldenCase]) -> list[GoldenCase]:
        ids = [case.id for case in cases]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            raise ValueError(f"case kimlikleri tekrarlanıyor: {', '.join(repeated)}")
        return cases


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


def load_dataset(path: Path) -> GoldenDataset:
    """Golden dataset'i okur ve Pydantic modeliyle doğrular; her case'in deposu var olmalı."""
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    try:
        dataset = GoldenDataset.model_validate(data)
    except ValidationError as e:
        first = e.errors()[0]
        place = ".".join(str(part) for part in first["loc"])
        raise ValueError(f"{path}: {place}: {first['msg'].removeprefix('Value error, ')}") from None
    for case in dataset.caseler:
        if not (PROJECT_DIR / case.repo).is_dir():
            raise ValueError(f"{path}: '{case.id}' case'inin deposu yok: {case.repo}")
    return dataset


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


def print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [max(len(str(cell)) for cell in column) for column in zip(headers, *rows)]
    for cells in [headers, ["-" * w for w in widths], *rows]:
        print("  ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(cells)).rstrip())


def print_total(entries: list[dict], label: str) -> None:
    print(f"{label}: {len(entries)} çağrı, girdi {fmt_int(sum(e['girdi'] for e in entries))}, "
          f"çıktı {fmt_int(sum(e['cikti'] for e in entries))} token, toplam {fmt_usd(sum(e['maliyet'] for e in entries))}")


# ---------------------------------------------------------------------------
# Kayıt
# ---------------------------------------------------------------------------

def shown(path: Path) -> str:
    """Yolu proje klasörüne göre, ters bölü kullanmadan yazar."""
    path = path.resolve()
    return (path.relative_to(PROJECT_DIR) if path.is_relative_to(PROJECT_DIR) else path).as_posix()


def save_records(path: Path, records: list[dict]) -> None:
    """Kayıtları JSON Lines olarak yazar: her satır bir case."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")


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


def cmd_run(args, client, pricing: dict) -> int:
    model = select_model(pricing, args.model, "uretici")
    prompt = load_prompt(args.prompt)
    dataset = load_dataset(Path(args.dataset))
    records = []
    for case in dataset.caseler:
        repo = read_repo(case.repo)
        result = generate_readme(client, model, prompt, repo)
        records.append({"zaman": datetime.now().isoformat(timespec="seconds"), "case": case.id,
                        "kategori": case.kategori, "repo": case.repo, "prompt": prompt["path"],
                        "prompt_surumu": prompt["version"], "dataset_surumu": dataset.surum, "model": model["key"],
                        "readme": result["text"], "stop_reason": result["stop_reason"], **usage(model, result)})
    print_table(["Case", "Kategori", "Girdi", "Çıktı", "Maliyet", "Durma"],
                [[r["case"], r["kategori"], fmt_int(r["girdi"]), fmt_int(r["cikti"]), fmt_usd(r["maliyet"]),
                  r["stop_reason"]] for r in records])
    print()
    print(f"Prompt {prompt['version']}  |  dataset {dataset.surum}  |  model {model['key']}")
    print_total(records, "Üretim")
    out = Path(args.out) if args.out else DEFAULT_RESULTS_DIR / f"{Path(args.prompt).stem}.jsonl"
    save_records(out, records)
    print(f"Kaydedildi: {shown(out)}")
    return 0


# ---------------------------------------------------------------------------
# Giriş noktası
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="readmegen", description="Kod deposundan README üreten ve kalitesini ölçen araç.")
    parser.add_argument("--pricing", default=str(DEFAULT_PRICING_PATH), help="Model, fiyat ve rol dosyası (varsayılan: pricing.yaml)")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET_PATH), help="Golden dataset (varsayılan: golden/dataset.yaml)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_generate = sub.add_parser("generate", help="Tek bir depo için README üret (ücretli)")
    p_generate.add_argument("repo", help="Depo klasörü (ör. repolar/desi-hesap)")
    p_generate.add_argument("--prompt", default=str(DEFAULT_PROMPT_PATH), help="System prompt dosyası (varsayılan: promptlar/v1.md)")
    p_generate.add_argument("--model", help="Üretici model anahtarı (varsayılan: pricing.yaml > roller > uretici)")
    p_generate.add_argument("--out", help="README'nin yazılacağı dosya; verilmezse yalnızca ekrana basılır")

    p_run = sub.add_parser("run", help="Golden dataset'teki her depo için README üret (ücretli)")
    p_run.add_argument("--prompt", default=str(DEFAULT_PROMPT_PATH), help="System prompt dosyası (varsayılan: promptlar/v1.md)")
    p_run.add_argument("--model", help="Üretici model anahtarı (varsayılan: pricing.yaml > roller > uretici)")
    p_run.add_argument("--out", help="Sonuç dosyası, JSON Lines (varsayılan: sonuclar/<prompt adı>.jsonl)")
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
        paid = {"generate": cmd_generate, "run": cmd_run}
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
