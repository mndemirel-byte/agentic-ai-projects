"""Otomatik code reviewer.

Bir git diff'ini beş katmanlı bir system prompt ve few-shot örneklerle Claude'a inceletir. Model bulguları
API seviyesinde tanımlı bir JSON şemasına uyarak döndürür (structured outputs). Araç bulguları diff'e karşı
doğrular, diff dışına taşanları eler ve sonucu terminalde, PR yorumu (Markdown) ya da JSON olarak verir.

Kullanım:
    python cozum/reviewer.py prompt
    python cozum/reviewer.py prompt --diff diffler/01_sql_injection.diff
    python cozum/reviewer.py review diffler/01_sql_injection.diff
    git diff | python cozum/reviewer.py review -
    python cozum/reviewer.py report sonuclar/01_sql_injection.json --format md
    python cozum/reviewer.py report sonuclar/01_sql_injection.json --fail-on high
    python cozum/reviewer.py consistency diffler/03_karisik.diff --repeat 3 --model haiku-5-5
"""

import argparse
import json
import math
import os
import re
import sys
import textwrap
from datetime import datetime
from pathlib import Path

import anthropic
import yaml

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PRICING_PATH = PROJECT_DIR / "pricing.yaml"
DEFAULT_STANDARDS_PATH = PROJECT_DIR / "standartlar.md"
DEFAULT_EXAMPLES_PATH = PROJECT_DIR / "ornekler" / "inceleme_ornekleri.yaml"
DEFAULT_RESULTS_DIR = PROJECT_DIR / "sonuclar"

REQUIRED_MODEL_FIELDS = ("key", "name", "id", "input_per_mtok", "output_per_mtok")

# Tek inceleme çağrısının çıktı sınırı. Bulgu listesi uzun olabilir; sınırda kesilen JSON şemaya uymaz.
MAX_TOKENS = 4000

# Şemadaki enum değerleri (İngilizce) ve ekrandaki Türkçe etiketleri. Önem sırası: kritikten düşüğe.
CATEGORY_LABELS = {"security": "güvenlik", "error_handling": "hata yönetimi", "performance": "performans",
                   "correctness": "doğruluk", "readability": "okunabilirlik", "testing": "test"}
SEVERITY_LABELS = {"critical": "KRİTİK", "high": "YÜKSEK", "medium": "ORTA", "low": "DÜŞÜK"}
VERDICT_LABELS = {"approve": "ONAYLA", "request_changes": "DEĞİŞİKLİK İSTE", "needs_discussion": "TARTIŞ"}

# Unified diff hunk başlığı: @@ -eski_baş,eski_uzunluk +yeni_baş,yeni_uzunluk @@
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


# ---------------------------------------------------------------------------
# Prompt'lar ve şema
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

# Çıktının yapısını API'deki şema belirler; bu katman yalnızca şemanın söyleyemediklerini anlatır.
OUTPUT_FORMAT = """Yanıtın, API'de tanımlı JSON şemasına uyar; her alanın talimatı şemadaki açıklamada. Ek olarak:
- Metin alanlarını Türkçe yaz; kod parçalarını olduğu gibi bırak.
- Her bulguda önce analysis alanını doldur, önem derecesine ona göre karar ver.
- Sorun yoksa findings boş bir liste olsun.
- verdict: kritik ya da yüksek bulgu varsa request_changes; yalnızca orta ve düşük bulgular varsa approve ya da needs_discussion; bulgu yoksa approve."""

SYSTEM_LAYERS = [("Persona", PERSONA), ("Goal", GOAL), ("Bağlam", CONTEXT), ("Kısıtlar", CONSTRAINTS),
                 ("Format", OUTPUT_FORMAT)]

# Tek bir bulgunun şeması. Alan sırası düşünme sırasıdır: analysis, severity'den önce gelir; böylece model
# önem derecesine gerekçesini yazdıktan sonra karar verir (Ders 2.2 §3.3). Tüm alanlar zorunlu olduğu için
# structured outputs sırayı korur.
FINDING_SCHEMA = {
    "type": "object",
    "properties": {
        "file": {"type": "string", "description": "Diff başlığındaki dosya yolu, b/ öneki olmadan (ör. kargo/webhook.py)."},
        "line": {"type": "integer", "description": "Sorunun bulunduğu satırın yeni dosyadaki numarası; diff'te eklenen bir satır olmalı."},
        "category": {"type": "string", "enum": list(CATEGORY_LABELS), "description": "Sorunun türü."},
        "analysis": {"type": "string", "description": "Sorun neden sorun, hangi durumda ortaya çıkar, etkisi ne? 1-3 cümle."},
        "severity": {"type": "string", "enum": list(SEVERITY_LABELS), "description": "Analize göre önem derecesi; tanımlar ekip standartlarında."},
        "message": {"type": "string", "description": "PR yorumunda görünecek tek cümlelik sorun tanımı."},
        "suggestion": {"type": "string", "description": "Somut düzeltme önerisi; gerekiyorsa kısa kod."},
    },
    "required": ["file", "line", "category", "analysis", "severity", "message", "suggestion"],
    "additionalProperties": False,
}

# İncelemenin tamamı (Ders 2.3 §3–§4). output_config.format ile gönderilir; model yalnızca bu şemaya uyan
# JSON üretebilir. additionalProperties: false, şemada olmayan alanların çıktıya sızmasını engeller.
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "Değişikliğin ne yaptığını tek cümleyle yaz."},
        "findings": {"type": "array", "items": FINDING_SCHEMA, "description": "Bulunan sorunlar; sorun yoksa boş liste."},
        "verdict": {"type": "string", "enum": list(VERDICT_LABELS), "description": "Bulgulara göre genel karar."},
    },
    "required": ["summary", "findings", "verdict"],
    "additionalProperties": False,
}

# Her inceleme isteğinin user mesajı. {diff}, satır numaralı diff'le değiştirilir.
REVIEW_REQUEST = """<diff> etiketleri arasındaki pull request değişikliğini incele. Her satırın başındaki sayı, \
satırın yeni dosyadaki numarasıdır; + eklenen, - silinen satırı gösterir. Bulgularda bu numarayı kullan.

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


def load_examples(path: str) -> list[dict]:
    """Few-shot örneklerini okur; her örneğin şemaya ve iş kurallarına uyduğunu doğrular.

    Örnekteki bir hata modele doğrudan öğretilir (Ders 2.2 §2). Bu yüzden örnekler, canlı yanıtın geçtiği
    kontrollerden geçer: alanlar şemadaki sırayla yazılmış olmalı, her bulgu diff'te eklenen bir satırı göstermeli.
    """
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    examples = data.get("ornekler") or []
    if not examples:
        raise ValueError(f"{path}: 'ornekler' listesi boş ya da yok.")
    for i, example in enumerate(examples, start=1):
        if "diff" not in example or "output" not in example:
            raise ValueError(f"{path}: {i}. örnekte 'diff' ve 'output' alanları olmalı.")
        example["diff"] = read_diff(str(Path(path).parent / example["diff"]))
        output = example["output"]
        if list(output) != REVIEW_SCHEMA["required"]:
            raise ValueError(f"{path}: {i}. örneğin çıktı alanları şu sırada olmalı: {', '.join(REVIEW_SCHEMA['required'])}")
        for finding in output["findings"]:
            if list(finding) != FINDING_SCHEMA["required"]:
                raise ValueError(f"{path}: {i}. örnekteki bulgu alanları şu sırada olmalı: "
                                 f"{', '.join(FINDING_SCHEMA['required'])}")
        _, rejected = apply_rules(output["findings"], parse_diff(example["diff"]))
        if rejected:
            raise ValueError(f"{path}: {i}. örnekteki bir bulgu iş kurallarına uymuyor: {rejected[0]['reason']}")
    return examples


def load_record(path: str) -> dict:
    """review komutunun kaydettiği JSON dosyasını okur."""
    with open(path, encoding="utf-8") as f:
        record = json.load(f)
    if not isinstance(record, dict) or "inceleme" not in record:
        raise ValueError(f"{path}: review komutunun yazdığı bir sonuç dosyası değil.")
    return record


# ---------------------------------------------------------------------------
# Diff ayrıştırma
# ---------------------------------------------------------------------------

def walk_diff(diff_text: str):
    """Diff'i satır satır yürür; her satır için (tür, dosya, yeni satır no, metin) üretir.

    Tür: header, hunk, added, context, removed ya da meta. Yeni satır numarası yalnızca yeni dosyada
    var olan satırlarda (added, context) bulunur; silinen satırın yeni dosyada numarası yoktur.
    """
    path, new_no, in_hunk = None, 0, False
    for line in diff_text.splitlines():
        if line.startswith("diff --git"):
            path, in_hunk = None, False
            yield "header", None, None, line
        elif not in_hunk and line.startswith("+++ "):
            target = line[4:].strip()
            path = None if target == "/dev/null" else target.removeprefix("b/")
            yield "header", path, None, line
        elif line.startswith("@@"):
            match = HUNK_RE.match(line)
            if not match:
                raise ValueError(f"Hatalı hunk başlığı: {line[:60]}")
            new_no, in_hunk = int(match.group(1)), True
            yield "hunk", path, None, line
        elif not in_hunk:
            yield "header", path, None, line
        elif line.startswith("+"):
            yield "added", path, new_no, line
            new_no += 1
        elif line.startswith("-"):
            yield "removed", path, None, line
        elif line.startswith("\\"):
            yield "meta", path, None, line
        else:
            yield "context", path, new_no, line
            new_no += 1


def number_diff(diff_text: str) -> str:
    """Diff'i modele gönderilecek biçime çevirir: yeni dosyada var olan her satırın başına numarasını yazar."""
    lines = []
    for kind, _, number, line in walk_diff(diff_text):
        if kind in ("added", "context"):
            lines.append(f"{number:>4} {line}")
        elif kind in ("removed", "meta"):
            lines.append(f"     {line}")
        else:
            lines.append(line)
    return "\n".join(lines)


def parse_diff(diff_text: str) -> dict[str, set[int]]:
    """Her dosya için yeni sürümde eklenen satır numaralarını döndürür: {dosya: {satır, ...}}."""
    files = {}
    for kind, path, number, _ in walk_diff(diff_text):
        if path is not None:
            files.setdefault(path, set())
        if kind == "added" and path is not None:
            files[path].add(number)
    if not files:
        raise ValueError("Diff'te değişen dosya bulunamadı.")
    return files


# ---------------------------------------------------------------------------
# Prompt kurma
# ---------------------------------------------------------------------------

def build_system_prompt(standards: str, examples: list[dict] | None = None) -> str:
    """Beş katmanı başlıklarıyla birleştirir; varsa few-shot örneklerini en sona ekler."""
    parts = [f"# {name}\n{text.replace('{standards}', standards)}" for name, text in SYSTEM_LAYERS]
    if examples:
        parts.append("# Örnekler\n" + format_examples(examples))
    return "\n\n".join(parts)


def format_examples(examples: list[dict]) -> str:
    """Few-shot örneklerini <examples> bloğuna çevirir (Ders 2.2 §1). Diff'ler canlı girdiyle aynı biçimde numaralanır."""
    blocks = []
    for example in examples:
        output = json.dumps(example["output"], ensure_ascii=False, indent=2)
        blocks.append(f"<example>\n<diff>\n{number_diff(example['diff'])}\n</diff>\n<output>\n{output}\n</output>\n</example>")
    return "<examples>\n" + "\n".join(blocks) + "\n</examples>"


def system_prompt_for(args) -> str:
    """Komut satırı seçeneklerine göre system prompt'u kurar: standartlar ve (istenmediyse) örnekler."""
    examples = None if args.no_examples else load_examples(args.examples)
    return build_system_prompt(load_standards(args.standards), examples)


# ---------------------------------------------------------------------------
# API çağrısı
# ---------------------------------------------------------------------------

def call_model(client, model: dict, system: str | None, user: str, max_tokens: int, schema: dict | None = None) -> dict:
    """Tek bir non-streaming çağrı yapar; metni, token sayılarını ve durma nedenini döndürür.

    Modelin `cagri_ayarlari` sözlüğü (pricing.yaml) isteğe eklenir. Şema verilirse output_config.format
    olarak gönderilir; output_config altındaki diğer ayarlar (ör. effort) korunur.
    """
    kwargs = {"model": model["id"], "max_tokens": max_tokens, "messages": [{"role": "user", "content": user}]}
    if system:
        kwargs["system"] = system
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


def request_review(client, model: dict, system: str, diff_text: str) -> tuple[dict, dict]:
    """İncelemeyi şemaya bağlı JSON olarak ister; çözülmüş incelemeyi ve çağrı bilgisini döndürür."""
    user = REVIEW_REQUEST.replace("{diff}", number_diff(diff_text))
    result = call_model(client, model, system, user, MAX_TOKENS, REVIEW_SCHEMA)
    return parse_review(result), result


def parse_review(result: dict) -> dict:
    """Şemaya bağlı yanıtı çözer ve enum değerlerini denetler (Ders 2.3 §3).

    Şema biçimi garanti eder ama iki durumda yanıt şemaya uymayabilir: model reddederse (refusal) ve
    yanıt max_tokens sınırında kesilirse. Enum değerleri farklı büyük/küçük harfle gelebilir; küçük harfe çevrilir.
    """
    if result["stop_reason"] == "refusal":
        raise ValueError("Model incelemeyi reddetti (stop_reason: refusal); yanıt şemaya uymayabilir.")
    if result["stop_reason"] == "max_tokens":
        raise ValueError(f"Yanıt {MAX_TOKENS} token sınırında kesildi; JSON eksik. Diff'i küçültüp yeniden dene.")
    review = json.loads(result["text"])
    review["verdict"] = review["verdict"].lower()
    for finding in review["findings"]:
        finding["category"] = finding["category"].lower()
        finding["severity"] = finding["severity"].lower()
        if finding["category"] not in CATEGORY_LABELS or finding["severity"] not in SEVERITY_LABELS:
            raise ValueError(f"Şemada olmayan değer: {finding['category']} / {finding['severity']}")
    if review["verdict"] not in VERDICT_LABELS:
        raise ValueError(f"Şemada olmayan karar: {review['verdict']}")
    return review


# ---------------------------------------------------------------------------
# İş kuralları
# ---------------------------------------------------------------------------

def apply_rules(findings: list[dict], files: dict[str, set[int]]) -> tuple[list[dict], list[dict]]:
    """İş kuralı kapısı (Ders 2.4 §1, 3. katman): şemaya uyan ama diff'e uymayan bulguları eler.

    Şema bir satır numarasının tam sayı olduğunu garanti eder, o satırın bu diff'te eklenmiş olduğunu
    bilemez. Elenen her bulgu nedeniyle birlikte döner; sessizce kaybolmaz.
    """
    kept, rejected, seen = [], [], set()
    for finding in findings:
        path = finding["file"].removeprefix("b/").removeprefix("./")
        key = (path, finding["line"], finding["category"])
        if path not in files:
            reason = "dosya bu diff'te yok"
        elif finding["line"] not in files[path]:
            reason = f"{finding['line']}. satır bu diff'te eklenmiş bir satır değil"
        elif key in seen:
            reason = "aynı satır ve kategoride tekrar eden bulgu"
        else:
            seen.add(key)
            kept.append({**finding, "file": path})
            continue
        rejected.append({"finding": finding, "reason": reason})
    return kept, rejected


def enforce_verdict(review: dict) -> str | None:
    """Alanlar arası kural: kritik ya da yüksek bulgu varken inceleme onaylanamaz. Düzeltme yapılırsa uyarı döner."""
    serious = [f for f in review["findings"] if f["severity"] in ("critical", "high")]
    if review["verdict"] == "approve" and serious:
        review["verdict"] = "request_changes"
        return f"Model onay verdi ama {len(serious)} kritik/yüksek bulgu var; karar DEĞİŞİKLİK İSTE yapıldı."
    return None


def severity_rank(severity: str) -> int:
    """Önem derecesinin sırası: 0 = critical, 3 = low."""
    return list(SEVERITY_LABELS).index(severity)


def sort_findings(findings: list[dict]) -> list[dict]:
    """Bulguları önem derecesine, sonra dosya ve satıra göre sıralar."""
    return sorted(findings, key=lambda f: (severity_rank(f["severity"]), f["file"], f["line"]))


def blocking_findings(findings: list[dict], threshold: str) -> list[dict]:
    """Eşik önem derecesinde ya da daha ciddi olan bulgular (report --fail-on)."""
    return [f for f in findings if severity_rank(f["severity"]) <= severity_rank(threshold)]


def group_findings(runs: list[dict]) -> list[tuple[tuple[str, int, str], dict]]:
    """Birden fazla incelemenin bulgularını kimliğe (dosya, satır, kategori) göre gruplar.

    Kimlik, iş kuralı kapısındaki tekrar kuralıyla aynıdır. Her bulgu için kaç çalıştırmada bulunduğu ve
    hangi önem derecelerinin verildiği döner; en sık bulunanlar önce gelir.
    """
    groups = {}
    for review in runs:
        for finding in review["findings"]:
            key = (finding["file"], finding["line"], finding["category"])
            group = groups.setdefault(key, {"count": 0, "severities": []})
            group["count"] += 1
            group["severities"].append(finding["severity"])
    return sorted(groups.items(), key=lambda item: (-item[1]["count"], item[0]))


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


def fmt_pct(ratio: float) -> str:
    return f"%{round(ratio * 100)}"


def fmt_usage(result: dict, model: dict) -> str:
    """Bir çağrının özet satırı: model, token sayıları, maliyet ve durma nedeni."""
    cost = estimate_cost(model, result["input_tokens"], result["output_tokens"])
    cut = "  |  UYARI: yanıt max_tokens sınırında kesildi" if result["stop_reason"] == "max_tokens" else ""
    return (f"{model['name']}  |  girdi {fmt_int(result['input_tokens'])} token, çıktı "
            f"{fmt_int(result['output_tokens'])} token  |  {fmt_usd(cost)}{cut}")


def wrap_text(text: str, indent: str = "", width: int = 100) -> str:
    """Metni terminalde okunur satırlara böler; kod satırlarının girintisi korunur."""
    return "\n".join(textwrap.fill(line, width, initial_indent=indent, subsequent_indent=indent) if line.strip() else ""
                     for line in text.strip().splitlines())


def print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [max(len(str(cell)) for cell in column) for column in zip(headers, *rows)]
    for cells in [headers, ["-" * w for w in widths], *rows]:
        print("  ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(cells)).rstrip())


def print_review(record: dict) -> None:
    """Kaydedilmiş ya da yeni yapılmış bir incelemeyi terminale basar."""
    review = record["inceleme"]
    findings = sort_findings(review["findings"])
    print(f"Diff: {record['diff']}  |  Model: {record['model']['name']}")
    print()
    print(wrap_text("Özet: " + review["summary"]))
    print()
    for i, finding in enumerate(findings, start=1):
        print(f"{i}. [{SEVERITY_LABELS[finding['severity']]}] {CATEGORY_LABELS[finding['category']]}  ·  "
              f"{finding['file']}:{finding['line']}")
        print(wrap_text(finding["message"], indent="   "))
        print(wrap_text("Öneri: " + finding["suggestion"], indent="   "))
        print()
    counts = [f"{sum(f['severity'] == s for f in findings)} {label}" for s, label in SEVERITY_LABELS.items()
              if any(f["severity"] == s for f in findings)]
    print(f"Karar: {VERDICT_LABELS[review['verdict']]}  |  "
          + (f"{len(findings)} bulgu: {', '.join(counts)}" if findings else "bulgu yok"))
    rejected = record.get("elenen", [])
    print(f"İş kuralları: {len(rejected)} bulgu elendi" if rejected else "İş kuralları: elenen bulgu yok")
    for row in rejected:
        finding = row["finding"]
        print(f"  - {finding['file']}:{finding['line']} ({CATEGORY_LABELS[finding['category']]}): {row['reason']}")
    if record.get("uyari"):
        print(f"Uyarı: {record['uyari']}")
    print(fmt_usage(record["kullanim"], record["model"]))


def render_markdown(record: dict) -> str:
    """İncelemeyi bir PR'a yorum olarak yapıştırılabilecek Markdown'a çevirir."""
    review = record["inceleme"]
    lines = [f"### Otomatik code review: {VERDICT_LABELS[review['verdict']]}", "", review["summary"], ""]
    for i, finding in enumerate(sort_findings(review["findings"]), start=1):
        lines += [f"**{i}. {SEVERITY_LABELS[finding['severity']]} · {CATEGORY_LABELS[finding['category']]}** · "
                  f"`{finding['file']}:{finding['line']}`", "", finding["message"], "",
                  f"Öneri: {finding['suggestion']}", ""]
    if not review["findings"]:
        lines += ["Bulgu yok.", ""]
    usage = record["kullanim"]
    cost = estimate_cost(record["model"], usage["input_tokens"], usage["output_tokens"])
    lines.append(f"<sub>{record['model']['name']} · {fmt_usd(cost)} · iş kurallarıyla elenen bulgu: "
                 f"{len(record.get('elenen', []))}</sub>")
    return "\n".join(lines)


def print_consistency(runs: list[dict]) -> None:
    """Tutarlılık tablosu: her bulgu kaç çalıştırmada bulundu, önem derecesi değişti mi?"""
    groups = group_findings(runs)
    rows = []
    for (path, line, category), group in groups:
        severities = " / ".join(SEVERITY_LABELS[s] for s in sorted(set(group["severities"]), key=severity_rank))
        rows.append([f"{path}:{line}", CATEGORY_LABELS[category], f"{group['count']}/{len(runs)}", severities])
    if rows:
        print_table(["Konum", "Kategori", "Bulundu", "Önem"], rows)
        print()
        stable = sum(1 for _, g in groups if g["count"] == len(runs))
        drift = sum(1 for _, g in groups if len(set(g["severities"])) > 1)
        print(f"Kararlı bulgu: {stable}/{len(groups)} ({fmt_pct(stable / len(groups))}) her çalıştırmada bulundu  |  "
              f"önem derecesi değişen bulgu: {drift}")
    verdicts = [VERDICT_LABELS[r["verdict"]] for r in runs]
    print("Karar: " + ", ".join(f"{v} {verdicts.count(v)}/{len(runs)}" for v in dict.fromkeys(verdicts)))


# ---------------------------------------------------------------------------
# Kayıt
# ---------------------------------------------------------------------------

def result_path(diff_path: str) -> Path:
    """Varsayılan sonuç dosyası: sonuclar/<diff dosyasının adı>.json; standart girdi için sonuclar/stdin.json."""
    stem = "stdin" if diff_path == "-" else Path(diff_path).stem
    return DEFAULT_RESULTS_DIR / f"{stem}.json"


def save_record(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def shown(path: Path) -> str:
    """Yolu proje klasörüne göre, ters bölü kullanmadan yazar."""
    return (path.relative_to(PROJECT_DIR) if path.is_relative_to(PROJECT_DIR) else path).as_posix()


# ---------------------------------------------------------------------------
# Komutlar
# ---------------------------------------------------------------------------

def cmd_prompt(args) -> int:
    system = system_prompt_for(args)
    print(system)
    if args.diff:
        print()
        print("-" * 30 + " user mesajı " + "-" * 30)
        print(REVIEW_REQUEST.replace("{diff}", number_diff(read_diff(args.diff))))
    print()
    print(f"System prompt: {len(SYSTEM_LAYERS)} katman, {system.count('<example>')} few-shot örneği, "
          f"{fmt_int(len(system))} karakter")
    return 0


def cmd_review(args, client, pricing: dict) -> int:
    model = select_model(pricing, args.model)
    diff_text = read_diff(args.diff)
    files = parse_diff(diff_text)
    review, result = request_review(client, model, system_prompt_for(args), diff_text)
    review["findings"], rejected = apply_rules(review["findings"], files)
    warning = enforce_verdict(review)
    record = {
        "zaman": datetime.now().isoformat(timespec="seconds"),
        "diff": args.diff,
        "model": {field: model[field] for field in REQUIRED_MODEL_FIELDS},
        "inceleme": review,
        "elenen": rejected,
        "uyari": warning,
        "kullanim": {k: result[k] for k in ("input_tokens", "output_tokens", "stop_reason")},
    }
    print_review(record)
    out = Path(args.out) if args.out else result_path(args.diff)
    save_record(out, record)
    print(f"Kaydedildi: {shown(out)}")
    return 0


def cmd_report(args) -> int:
    record = load_record(args.result)
    if args.format == "md":
        print(render_markdown(record))
    elif args.format == "json":
        print(json.dumps(record["inceleme"], ensure_ascii=False, indent=2))
    else:
        print_review(record)
    if not args.fail_on:
        return 0
    blocking = blocking_findings(record["inceleme"]["findings"], args.fail_on)
    code = 1 if blocking else 0
    # Kapı satırı stderr'e yazılır; --format json çıktısı başka bir araca borulanabilir.
    print(f"Kalite kapısı (--fail-on {args.fail_on}): {len(blocking)} bulgu bu eşikte ya da üstünde, "
          f"çıkış kodu {code}", file=sys.stderr)
    return code


def cmd_consistency(args, client, pricing: dict) -> int:
    if args.repeat < 2:
        raise ValueError("--repeat en az 2 olmalı; tutarlılık aynı diff'in birden fazla incelenmesiyle ölçülür.")
    model = select_model(pricing, args.model)
    diff_text = read_diff(args.diff)
    files = parse_diff(diff_text)
    system = system_prompt_for(args)
    print(f"Diff: {args.diff}  |  Model: {model['name']}  |  {args.repeat} çalıştırma")
    print()
    runs, cost = [], 0.0
    for i in range(1, args.repeat + 1):
        review, result = request_review(client, model, system, diff_text)
        review["findings"], _ = apply_rules(review["findings"], files)
        enforce_verdict(review)
        runs.append(review)
        cost += estimate_cost(model, result["input_tokens"], result["output_tokens"])
        print(f"Çalıştırma {i}: {len(review['findings'])} bulgu, karar {VERDICT_LABELS[review['verdict']]}")
    print()
    print_consistency(runs)
    print(f"{args.repeat} çağrı, toplam {fmt_usd(cost)}")
    return 0


# ---------------------------------------------------------------------------
# Giriş noktası
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="reviewer", description="Git diff'ini Claude'a inceleten ve bulguları raporlayan code review aracı.")
    parser.add_argument("--pricing", default=str(DEFAULT_PRICING_PATH), help="Fiyat ve model dosyası (varsayılan: pricing.yaml)")
    parser.add_argument("--standards", default=str(DEFAULT_STANDARDS_PATH), help="Ekibin inceleme standartları (varsayılan: standartlar.md)")
    parser.add_argument("--examples", default=str(DEFAULT_EXAMPLES_PATH), help="Few-shot örnek dosyası (varsayılan: ornekler/inceleme_ornekleri.yaml)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prompt = sub.add_parser("prompt", help="Modele gidecek system prompt'u katmanlarıyla göster (çağrı yapmaz)")
    p_prompt.add_argument("--diff", help="Verilirse user mesajını da satır numaralı diff'le göster")
    p_prompt.add_argument("--no-examples", action="store_true", help="Few-shot örneklerini system prompt'a ekleme")

    p_review = sub.add_parser("review", help="Diff'i Claude'a inceletir (ücretli)")
    p_review.add_argument("diff", help="Unified diff dosyası (git diff çıktısı); '-' verilirse standart girdiden okunur")
    p_review.add_argument("--model", help="Model anahtarı (varsayılan: pricing.yaml > varsayilan_model)")
    p_review.add_argument("--no-examples", action="store_true", help="Few-shot örneklerini system prompt'a ekleme")
    p_review.add_argument("--out", help="Sonuç dosyası (varsayılan: sonuclar/<diff adı>.json)")

    p_report = sub.add_parser("report", help="Kayıtlı incelemeyi terminal, PR yorumu ya da JSON olarak göster (çağrı yapmaz)")
    p_report.add_argument("result", help="review komutunun yazdığı JSON dosyası")
    p_report.add_argument("--format", choices=["text", "md", "json"], default="text", help="Çıktı biçimi (varsayılan: text)")
    p_report.add_argument("--fail-on", choices=list(SEVERITY_LABELS), help="Bu önem derecesinde ya da üstünde bulgu varsa çıkış kodu 1")

    p_consistency = sub.add_parser("consistency", help="Aynı diff'i birkaç kez inceleyip bulguların kararlılığını ölç (ücretli)")
    p_consistency.add_argument("diff", help="Unified diff dosyası")
    p_consistency.add_argument("--repeat", type=int, default=3, help="İnceleme sayısı (varsayılan: 3)")
    p_consistency.add_argument("--model", help="Model anahtarı (varsayılan: pricing.yaml > varsayilan_model)")
    p_consistency.add_argument("--no-examples", action="store_true", help="Few-shot örneklerini system prompt'a ekleme")
    return parser


def main(argv: list[str] | None = None, client=None) -> int:
    args = build_parser().parse_args(argv)

    try:
        offline = {"prompt": cmd_prompt, "report": cmd_report}
        if args.command in offline:
            return offline[args.command](args)

        pricing = load_pricing(Path(args.pricing))
        if client is None:
            if not os.environ.get("ANTHROPIC_API_KEY"):
                print("Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.", file=sys.stderr)
                return 2
            client = anthropic.Anthropic()
        paid = {"review": cmd_review, "consistency": cmd_consistency}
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
