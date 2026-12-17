"""Bug triage asistanı.

Serbest metin hata raporlarını iki adımlı bir zincirle önceliklendirir. Adım A rapordaki olguları çıkarır,
Adım B bu olgulara bakarak etki, öncelik, bileşen, efor ve sorumlu önerir. İki adımın çıktısı da Pydantic
modellerinden üretilen JSON şemasına bağlı gelir (structured outputs) ve yerelde yeniden doğrulanır; Adım B
ayrıca ekip verisine (ekip.yaml) karşı iş kurallarından geçer. Doğrulamadan geçemeyen yanıtın hataları modele
geri beslenir ve adım yeniden denenir; denemeler tükenirse yedek model devreye girer, o da geçemezse rapor bir
insana devredilir.

Kullanım:
    python cozum/triage.py schema
    python cozum/triage.py triage raporlar/01_iptal_hatasi.md
    python cozum/triage.py triage raporlar/01_iptal_hatasi.md --no-rules
    python cozum/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0 --no-fallback
    python cozum/triage.py batch raporlar
    python cozum/triage.py report sonuclar/batch.jsonl --labels etiketler.yaml
"""

import argparse
import json
import math
import os
import sys
import textwrap
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Literal

import anthropic
import yaml
from anthropic import transform_schema
from pydantic import BaseModel, Field, ValidationError, ValidationInfo, field_validator

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PRICING_PATH = PROJECT_DIR / "pricing.yaml"
DEFAULT_TEAM_PATH = PROJECT_DIR / "ekip.yaml"
DEFAULT_RESULTS_DIR = PROJECT_DIR / "sonuclar"

REQUIRED_MODEL_FIELDS = ("key", "name", "id", "input_per_mtok", "output_per_mtok")

# Tek çağrının çıktı sınırı. Sınırda kesilen JSON şemaya uymaz; aynı sınırla yeniden denemek işe yaramaz.
MAX_TOKENS = 2000

# Bir raporun en fazla uzunluğu (karakter). Daha uzun bir metin büyük olasılıkla rapor değil, log dökümüdür.
MAX_REPORT_CHARS = 20000

# Varsayılan yeniden deneme sayısı (Ders 2.4 §5.3: 2–3'ü geçme). Bir adımın toplam denemesi 1 + bu sayıdır.
DEFAULT_MAX_RETRIES = 2

# Rapor bir insana devredildiğinde komutun çıkış kodu. Kullanıcı hataları 2 ile biter.
EXIT_NEEDS_HUMAN = 3

# Şemadaki enum değerleri (İngilizce) ve ekrandaki Türkçe etiketleri.
IMPACT_LABELS = {"data_loss": "veri ya da para kaybı", "security": "güvenlik", "outage": "kesinti",
                 "degraded": "kısmi bozulma", "cosmetic": "görsel"}
COMPONENT_LABELS = {"mobile_app": "mobil uygulama", "web_panel": "web paneli", "shipment_api": "gönderi API'si",
                    "notifications": "bildirim ve webhook", "payments": "ödeme ve iade"}

# P0 yalnızca bu etkilerde verilebilir. Kural karar prompt'unda yazılı ve Triage şemasında denetlenir.
P0_IMPACTS = ("data_loss", "security", "outage")


# ---------------------------------------------------------------------------
# Şemalar
# ---------------------------------------------------------------------------

# Adım A'nın çıktısı: rapordaki olgular. Bu nesne Adım B'nin tek girdisidir (ara artifact, Ders 2.5 §2.1);
# ham rapor Adım B'ye taşınmaz. Olgularda iş kuralı yoktur; kapı yalnızca şemadır.
class Facts(BaseModel):
    title: str = Field(max_length=80, description="Sorunu anlatan kısa başlık.")
    symptom: str = Field(description="Kullanıcının gördüğü belirti, raporda yazdığı kadarıyla.")
    scope: str = Field(description="Kimler ve ne kadar etkileniyor; raporda yoksa 'belirtilmemiş'.")
    environment: str = Field(description="Platform, sürüm, tarayıcı ya da uç nokta; raporda yoksa 'belirtilmemiş'.")
    steps: list[str] = Field(description="Hatayı yeniden üretme adımları; raporda yoksa boş liste.")
    money_or_data_at_risk: bool = Field(description="Raporda para kaybı, yanlış tahsilat ya da veri kaybı anlatılıyor mu?")
    security_concern: bool = Field(description="Raporda yetkisiz erişim ya da veri sızıntısı anlatılıyor mu?")
    mentioned_people: list[str] = Field(description="Raporda adı geçen çalışanlar, yazıldığı gibi.")
    mentioned_issues: list[str] = Field(description="Raporda geçen iş kimlikleri (BUG-1234 gibi), yazıldığı gibi.")
    urgency_claim: str = Field(description="Raporu yazanın aciliyet iddiası, kısa alıntı; yoksa 'yok'.")


# Triage kararının şeması. Alan sırası düşünme sırasıdır: analysis kararlardan önce gelir (Ders 2.2 §3.3) ve her
# kural kendinden önce doğrulanan alana bakar (impact → priority, component → suggested_assignee). İş kuralları
# ekip verisini doğrulama bağlamından (context) alır; bağlam verilmezse yalnızca şema doğrulanır (Ders 2.4 §4.4).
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

    @field_validator("priority")
    @classmethod
    def p0_needs_severe_impact(cls, value: str, info: ValidationInfo) -> str:
        impact = info.data.get("impact")
        if rules_team(info) is not None and value == "P0" and impact not in P0_IMPACTS:
            raise ValueError(f"P0 yalnızca veri ya da para kaybı, güvenlik ya da kesinti etkisinde verilir; etki "
                             f"'{impact}'. Etkiyi yeniden değerlendir ya da P1 veya daha düşük bir öncelik seç.")
        return value

    @field_validator("needs_breakdown")
    @classmethod
    def xl_needs_breakdown(cls, value: bool, info: ValidationInfo) -> bool:
        if rules_team(info) is not None and info.data.get("estimated_effort") == "XL" and not value:
            raise ValueError("XL eforlu bir iş bölünmeden atanmaz; needs_breakdown true olmalı.")
        return value

    @field_validator("suggested_assignee")
    @classmethod
    def assignee_must_be_available_owner(cls, value: str, info: ValidationInfo) -> str:
        team, component = rules_team(info), info.data.get("component")
        if team is None or component is None:
            return value
        person = team["people"].get(value)
        if person is None:
            raise ValueError(f"'{value}' ekip listesinde yok. Geçerli kullanıcı adları: {', '.join(team['people'])}.")
        label = COMPONENT_LABELS[component]
        if component not in person["bilesenler"]:
            raise ValueError(f"{person['ad']} ({value}) {label} bileşeninin sahibi değil. "
                             f"Bu bileşenin sahipleri: {', '.join(owners(team, component))}.")
        problem = availability_problem(person)
        if problem:
            available = ", ".join(available_owners(team, component)) or "yok"
            raise ValueError(f"{person['ad']} ({value}) {problem}. Bu bileşenin ({label}) şu an atanabilir "
                             f"sahipleri: {available}.")
        return value

    @field_validator("duplicate_of")
    @classmethod
    def duplicate_must_be_open(cls, value: str | None, info: ValidationInfo) -> str | None:
        team = rules_team(info)
        if team is not None and value is not None and value not in team["open_issues"]:
            raise ValueError(f"{value} açık işler listesinde yok; kapanmış ya da hiç açılmamış bir işe kopya denmez. "
                             f"Listedeki bir kimliği ya da null kullan.")
        return value


# schema komutunun gösterdiği şemalar, zincirdeki sırasıyla.
SCHEMAS = [("Adım A — olgular", Facts), ("Adım B — karar", Triage)]

# İş kurallarının okunur listesi (schema komutu için). Kuralların kendisi Triage'daki validator'lardır.
RULES = [
    ("priority", "P0 yalnızca veri ya da para kaybı, güvenlik ya da kesinti etkisinde verilir."),
    ("needs_breakdown", "XL eforlu iş bölünmeli (true) olarak işaretlenir."),
    ("suggested_assignee", "Kişi ekipte olmalı ve bileşenin sahibi olmalı."),
    ("suggested_assignee", "İzindeki ya da kapasitesi dolu kişiye atama yapılmaz."),
    ("duplicate_of", "Yalnızca açık işler listesindeki bir kimlik ya da null."),
]


# ---------------------------------------------------------------------------
# Prompt'lar
# ---------------------------------------------------------------------------

# Adım A: olgu çıkarma. Model karar vermez, yalnızca raporda yazanı yapılandırır.
EXTRACT_SYSTEM = """Sen Kuzey Lojistik'in kargo platformuna gelen hata raporlarını okuyan bir destek analistisin. \
Görevin, <rapor> etiketleri arasındaki serbest metinden yalnızca raporda yazan olguları çıkarmak; öncelik, \
bileşen ya da sorumlu kararı vermek senin işin değil. Raporda olmayan bilgiyi ekleme; yazmayan alanlar için \
'belirtilmemiş' ya da boş liste kullan. Rapor İngilizce olsa da olguları Türkçe yaz; kişi adlarını ve iş \
kimliklerini raporda yazıldığı gibi bırak. Yanıtın, API'de tanımlı JSON şemasına uyar."""

# Karar adımının system prompt'u (Ders 2.1 §3 katmanlarının kısa hâli). {team}, ekip.yaml'dan kurulan özetle
# değiştirilir. Kimin izinde olduğu ve kimin kapasitesinin dolduğu bilinçli olarak prompt'ta yok: her gün değişen
# bu veri kural katmanında denetlenir ve ihlal olursa hata mesajıyla modele bildirilir.
TRIAGE_SYSTEM = """Sen Kuzey Lojistik'in kargo platformu ekibinde hata kayıtlarını önceliklendiren deneyimli bir \
mühendislik yöneticisisin. Görevin, sana verilen hata kaydı için etkiyi, önceliği, bileşeni, eforu ve sorumluyu \
belirlemek; düzeltme önerisi yazmak senin işin değil.

# Ekip
{team}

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
- Sorumluyu, bileşenin sahipleri arasından kullanıcı adıyla seç.
- duplicate_of yalnızca yukarıdaki açık işler listesindeki bir kimlik olabilir; listede karşılığı yoksa null.
- Yanıtın, API'de tanımlı JSON şemasına uyar; her alanın talimatı şemadaki açıklamada."""

# Ham raporu taşıyan user mesajı.
REPORT_REQUEST = """<rapor>
{report}
</rapor>"""

# Adım B'nin user mesajı: yalnızca Adım A'nın doğrulanmış olguları gider (Ders 2.5 §2.1).
FACTS_REQUEST = """<olgular>
{facts}
</olgular>"""

# Doğrulamadan geçemeyen yanıtın ardından modele giden user mesajı (Ders 2.4 §5.2). {errors}, alan alan hata
# listesiyle değiştirilir; modelin önceki yanıtı konuşmada assistant mesajı olarak durur.
FEEDBACK = """Yanıtın doğrulamadan geçemedi. Hatalar:
{errors}

Aynı görevi bu hataları düzelterek yeniden yap. Hatası olmayan alanları gerekmedikçe değiştirme."""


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


def step_models(pricing: dict, args) -> list[dict]:
    """Bir zincir adımının modelleri: birincil ve, kapatılmadıysa, pricing.yaml'daki yedek model."""
    primary = select_model(pricing, args.model)
    fallback = select_model(pricing, pricing["roller"]["yedek"])
    if args.no_fallback or fallback["key"] == primary["key"]:
        return [primary]
    return [primary, fallback]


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


def load_records(path: str) -> list[dict]:
    """batch komutunun yazdığı JSON Lines dosyasını okur."""
    records = []
    for no, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        record = json.loads(line)
        if not isinstance(record, dict) or "denemeler" not in record:
            raise ValueError(f"{path}: {no}. satır batch komutunun yazdığı bir kayıt değil.")
        records.append(record)
    if not records:
        raise ValueError(f"{path}: kayıt yok.")
    return records


def load_labels(path: str) -> dict[str, dict[str, list]]:
    """Beklenen kararları okur: rapor dosyası adı → alan → kabul edilen değerlerin listesi."""
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    for name, fields in data.items():
        unknown = [field for field in fields if field not in LABEL_FIELDS]
        if unknown:
            raise ValueError(f"{path}: {name} için bilinmeyen alan: {', '.join(unknown)}")
        for field, values in fields.items():
            if not isinstance(values, list) or not values:
                raise ValueError(f"{path}: {name} > {field} kabul edilen değerlerin listesi olmalı.")
    return data


# ---------------------------------------------------------------------------
# Ekip verisi
# ---------------------------------------------------------------------------

def load_team(path: Path) -> dict:
    """ekip.yaml dosyasını okur; kişilerin ve açık işlerin bileşenlerini doğrular."""
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    people, issues = data.get("kisiler") or {}, data.get("acik_isler") or {}
    if not people:
        raise ValueError(f"{path}: 'kisiler' listesi boş ya da yok.")
    for handle, person in people.items():
        for field in ("ad", "bilesenler", "kapasite", "acik_is"):
            if field not in person:
                raise ValueError(f"{path}: '{handle}' kişisinde eksik alan: {field}")
        unknown = [c for c in person["bilesenler"] if c not in COMPONENT_LABELS]
        if unknown:
            raise ValueError(f"{path}: '{handle}' kişisinde bilinmeyen bileşen: {', '.join(unknown)}")
    for issue_id, issue in issues.items():
        if issue.get("bilesen") not in COMPONENT_LABELS:
            raise ValueError(f"{path}: {issue_id} işinin bileşeni tanımlı bileşenlerden biri olmalı.")
    return {"people": people, "open_issues": issues}


def rules_team(info: ValidationInfo) -> dict | None:
    """Doğrulama bağlamındaki ekip verisi. İş kuralları kapalıysa bağlam boştur ve None döner."""
    return (info.context or {}).get("team")


def owners(team: dict, component: str) -> list[str]:
    """Bileşenin sahiplerinin kullanıcı adları."""
    return [handle for handle, person in team["people"].items() if component in person["bilesenler"]]


def availability_problem(person: dict) -> str | None:
    """Kişi şu an atanamıyorsa nedeni (izin ya da dolu kapasite), atanabiliyorsa None."""
    if person.get("izin"):
        return person["izin"]
    if person["acik_is"] >= person["kapasite"]:
        return f"kapasitesi dolu ({person['acik_is']}/{person['kapasite']} açık iş)"
    return None


def available_owners(team: dict, component: str) -> list[str]:
    """Bileşenin şu an atanabilir sahipleri."""
    return [handle for handle in owners(team, component) if availability_problem(team["people"][handle]) is None]


def team_summary(team: dict) -> str:
    """Prompt'a giren ekip özeti: bileşen sahipleri ve açık işler. İzin ve kapasite bilinçli olarak yok."""
    lines = ["Bileşenler ve sahipleri (kullanıcı adı: ad):"]
    for component, label in COMPONENT_LABELS.items():
        names = ", ".join(f"{h}: {team['people'][h]['ad']}" for h in owners(team, component)) or "sahibi yok"
        lines.append(f"- {component} ({label}): {names}")
    lines += ["", "Açık işler:"]
    lines += [f"- {issue_id} [{issue['bilesen']}] {issue['baslik']}" for issue_id, issue in team["open_issues"].items()]
    return "\n".join(lines)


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
# Doğrulama ve yeniden deneme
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


def format_errors(error: ValidationError) -> list[str]:
    """Pydantic hatalarını 'alan: mesaj' satırlarına çevirir; modele geri beslenen ve loglanan biçim budur."""
    lines = []
    for item in error.errors():
        field = ".".join(str(part) for part in item["loc"]) or "yanıt"
        lines.append(f"{field}: {item['msg'].removeprefix('Value error, ')}")
    return lines


def run_step(client, step: str, models: list[dict], system: str, user: str, schema_cls, context: dict | None,
             max_retries: int) -> dict:
    """Bir zincir adımını kapısıyla çalıştırır: çağır → doğrula → hatayı geri besle → yeniden dene (Ders 2.4 §5).

    models[0] birincil modeldir ve 1 + max_retries kez denenir. Denemeler tükenirse sıradaki model (yedek)
    aynı konuşmayla, yani önceki hatalar ve geri bildirimlerle birlikte, bir kez denenir. Dönen sözlükte
    doğrulanmış nesne ya da durma nedeni ve her denemenin kaydı (gate logu, Ders 2.5 §4.2) bulunur.
    """
    schema = transform_schema(schema_cls)
    messages = [{"role": "user", "content": user}]
    attempts, errors = [], []
    for index, model in enumerate(models):
        for _ in range(1 + max_retries if index == 0 else 1):
            result = call_model(client, model, system, messages, MAX_TOKENS, schema)
            attempt = {"adim": step, "deneme": len(attempts) + 1, **usage(model, result)}
            attempts.append(attempt)
            try:
                value = parse_reply(result, schema_cls, context)
            except StepStopped as e:
                attempt.update(durum="durdu", hatalar=[str(e)])
                return {"ok": False, "reason": e.reason, "errors": [str(e)], "attempts": attempts}
            except ValidationError as e:
                errors = format_errors(e)
                attempt.update(durum="reddedildi", hatalar=errors)
                feedback = FEEDBACK.replace("{errors}", "\n".join(f"- {line}" for line in errors))
                messages = messages + [{"role": "assistant", "content": result["text"]},
                                       {"role": "user", "content": feedback}]
                continue
            attempt["durum"] = "gecti"
            return {"ok": True, "value": value, "attempts": attempts}
    return {"ok": False, "reason": "validation_failed", "errors": errors, "attempts": attempts}


def failure(step: str, outcome: dict) -> dict:
    """Zincir bir adımda durduğunda dönen sözleşme (Ders 2.5 §4.3).

    retryable: doğrulama hatasında zinciri daha sonra yeniden çalıştırmak anlamlıdır (ör. izin bitince); model
    reddettiyse ya da yanıt kesildiyse aynı istek aynı sonucu verir.
    """
    return {"status": "needs_human", "failed_step": step, "reason": outcome["reason"],
            "violations": outcome["errors"],
            "safe_message": "Rapor otomatik önceliklendirilemedi; bir ekip liderinin bakması gerekiyor.",
            "retryable": outcome["reason"] == "validation_failed"}


# ---------------------------------------------------------------------------
# Zincir
# ---------------------------------------------------------------------------

def extract_facts(client, models: list[dict], report: str, max_retries: int) -> dict:
    """Adım A: rapordaki olguları çıkarır."""
    user = REPORT_REQUEST.replace("{report}", report)
    return run_step(client, "extract", models, EXTRACT_SYSTEM, user, Facts, None, max_retries)


def decide(client, models: list[dict], team: dict, facts: Facts, max_retries: int, rules: bool) -> dict:
    """Adım B: olgulardan kararı üretir; rules açıksa ekip verisine karşı iş kurallarından geçirir."""
    system = TRIAGE_SYSTEM.replace("{team}", team_summary(team))
    user = FACTS_REQUEST.replace("{facts}", facts.model_dump_json(indent=2))
    return run_step(client, "decide", models, system, user, Triage, {"team": team} if rules else None, max_retries)


def triage_report(client, models: list[dict], team: dict, report: str, max_retries: int, rules: bool) -> dict:
    """Zinciri çalıştırır. Bir adım kapıdan geçemezse zincir durur ve rapor insana devredilir."""
    found = extract_facts(client, models, report, max_retries)
    outcome = {"durum": "insana_devredildi", "olgular": None, "karar": None, "hata": None,
               "denemeler": found["attempts"]}
    if not found["ok"]:
        outcome["hata"] = failure("extract", found)
        return outcome
    outcome["olgular"] = found["value"].model_dump()
    decision = decide(client, models, team, found["value"], max_retries, rules)
    outcome["denemeler"] = found["attempts"] + decision["attempts"]
    if not decision["ok"]:
        outcome["hata"] = failure("decide", decision)
        return outcome
    outcome.update(durum="tamam", karar=decision["value"].model_dump())
    return outcome


# ---------------------------------------------------------------------------
# Metrikler
# ---------------------------------------------------------------------------

# Etiket dosyasında karşılaştırılabilen alanlar.
LABEL_FIELDS = ("impact", "priority", "component", "suggested_assignee", "duplicate_of")


def step_runs(records: list[dict], step: str) -> list[list[dict]]:
    """Her kayıttan bir adımın denemelerini çıkarır; adım hiç çalışmadıysa o kayıt atlanır."""
    runs = [[a for a in record["denemeler"] if a["adim"] == step] for record in records]
    return [run for run in runs if run]


def summarize(records: list[dict]) -> dict:
    """Gate loglarından metrikler: ilk denemede geçme, ortalama deneme, yedek model, ihlaller, maliyet."""
    steps = {}
    for step in STEP_TITLES:
        runs = step_runs(records, step)
        steps[step] = {
            "calisti": len(runs),
            "ilk_denemede": sum(1 for run in runs if run[0]["durum"] == "gecti"),
            "deneme": sum(len(run) for run in runs),
            "yedek": sum(1 for run in runs if any(a["model"] != run[0]["model"] for a in run)),
        }
    attempts = [a for record in records for a in record["denemeler"]]
    violations = Counter(line.split(":")[0] for a in attempts if a["durum"] == "reddedildi" for line in a["hatalar"])
    total = sum(a["maliyet"] for a in attempts)
    retry = sum(a["maliyet"] for a in attempts if a["deneme"] > 1)
    return {"rapor": len(records), "tamam": sum(1 for r in records if r["durum"] == "tamam"),
            "adimlar": steps, "ihlaller": violations, "cagri": len(attempts), "maliyet": total,
            "retry_payi": retry / total if total else 0.0}


def label_agreement(records: list[dict], labels: dict) -> tuple[dict, list[str]]:
    """Kararları etiketlerle karşılaştırır: alan → (uyan, toplam) ve uyuşmayanların listesi."""
    scores = {field: [0, 0] for field in LABEL_FIELDS}
    misses = []
    for record in records:
        name = Path(record["rapor"]).name
        if name not in labels:
            continue
        decision = record["karar"] or {}
        for field, accepted in labels[name].items():
            scores[field][1] += 1
            value = decision.get(field, "karar yok") if record["karar"] else "karar yok"
            if value in accepted:
                scores[field][0] += 1
            else:
                shown_values = " | ".join("null" if v is None else str(v) for v in accepted)
                misses.append(f"{name}  {field}: {'null' if value is None else value} (beklenen: {shown_values})")
    return {field: tuple(score) for field, score in scores.items() if score[1]}, misses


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

# Gate logundaki deneme durumlarının ekrandaki yazılışı.
STATUS_LABELS = {"gecti": "geçti", "reddedildi": "REDDEDİLDİ", "durdu": "DURDU"}

# Gate logundaki adım anahtarları ve ekrandaki başlıkları, zincirdeki sırasıyla.
STEP_TITLES = {"extract": "Adım A — olgu çıkarma", "decide": "Adım B — karar"}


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


def print_attempts(title: str, attempts: list[dict]) -> None:
    """Bir adımın gate logu: her deneme, durumu, kullanımı ve varsa hataları."""
    print(title)
    for a in attempts:
        print(f"  {a['deneme']}. deneme  {STATUS_LABELS[a['durum']]:<10}  {fmt_usage(a)}")
        for line in a.get("hatalar", []):
            print(wrap_text(f"- {line}", indent="     ", width=110))
    print()


def print_facts(facts: dict) -> None:
    yes = {True: "evet", False: "hayır"}
    print("Olgular")
    print(f"  Başlık     : {facts['title']}")
    print(wrap_text(f"Belirti    : {facts['symptom']}", indent="  ", width=110))
    print(wrap_text(f"Kapsam     : {facts['scope']}", indent="  ", width=110))
    print(f"  Ortam      : {facts['environment']}")
    print(f"  Adımlar    : {len(facts['steps'])} adım")
    print(f"  Risk       : para ya da veri {yes[facts['money_or_data_at_risk']]}, "
          f"güvenlik {yes[facts['security_concern']]}")
    mentioned = facts["mentioned_people"] + facts["mentioned_issues"]
    print(f"  Anılanlar  : {', '.join(mentioned) or '—'}")
    print(f"  Aciliyet   : {facts['urgency_claim']}")
    print()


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


def print_failure(contract: dict) -> None:
    print(f"İnsana devredildi (çıkış kodu {EXIT_NEEDS_HUMAN})")
    print(json.dumps(contract, ensure_ascii=False, indent=2))
    print()


def print_total(attempts: list[dict]) -> None:
    print(f"{len(attempts)} çağrı, toplam {fmt_usd(sum(a['maliyet'] for a in attempts))}")


def print_record(record: dict) -> None:
    """Bir raporun zincir kaydını basar: adım adım gate logu, olgular, karar ya da devir sözleşmesi."""
    print(f"Rapor: {record['rapor']}" + ("" if record["kurallar"] else "  |  iş kuralları kapalı (--no-rules)"))
    print()
    for step, title in STEP_TITLES.items():
        attempts = [a for a in record["denemeler"] if a["adim"] == step]
        if attempts:
            print_attempts(title, attempts)
        if step == "extract" and record["olgular"]:
            print_facts(record["olgular"])
    if record["karar"]:
        print_triage(record["karar"])
    if record["hata"]:
        print_failure(record["hata"])
    print_total(record["denemeler"])


def batch_row(record: dict) -> list[str]:
    """batch tablosunun satırı: rapor, durum, karar alanları ve adım başına deneme sayısı."""
    decision = record["karar"] or {}
    tries = []
    for step in STEP_TITLES:
        attempts = [a for a in record["denemeler"] if a["adim"] == step]
        primary = sum(1 for a in attempts if a["model"] == attempts[0]["model"]) if attempts else 0
        fallback = len(attempts) - primary
        tries.append((f"{primary}+{fallback}" if fallback else str(primary)) if attempts else "—")
    return [Path(record["rapor"]).name, "tamam" if record["durum"] == "tamam" else "İNSAN",
            decision.get("priority", "—"), decision.get("component", "—"), decision.get("suggested_assignee", "—"),
            decision.get("duplicate_of") or "—", *tries, fmt_usd(sum(a["maliyet"] for a in record["denemeler"]))]


def print_summary(summary: dict) -> None:
    print(f"{summary['rapor']} rapor: {summary['tamam']} tamam, {summary['rapor'] - summary['tamam']} insana devredildi")
    print()
    rows = []
    for step, s in summary["adimlar"].items():
        if not s["calisti"]:
            continue
        rows.append([STEP_TITLES[step], str(s["calisti"]),
                     f"{s['ilk_denemede']} ({fmt_pct(s['ilk_denemede'] / s['calisti'])})",
                     _tr_number(f"{s['deneme'] / s['calisti']:.1f}"), str(s["yedek"])])
    print_table(["Adım", "Çalıştı", "İlk denemede geçti", "Ort. deneme", "Yedek model"], rows)
    print()
    if summary["ihlaller"]:
        print("Reddedilen denemelerde hata veren alanlar:")
        for field, count in summary["ihlaller"].most_common():
            print(f"  {field:<20} {count}")
    else:
        print("Reddedilen deneme yok.")
    print()
    print(f"Çağrı: {summary['cagri']}  |  Toplam: {fmt_usd(summary['maliyet'])}  |  "
          f"Yeniden denemelerin payı: {fmt_pct(summary['retry_payi'])}")


def print_agreement(path: str, scores: dict, misses: list[str]) -> None:
    print()
    print(f"Etiketlerle uyum ({path})")
    print_table(["Alan", "Uyum"], [[field, f"{ok}/{total} ({fmt_pct(ok / total)})"]
                                   for field, (ok, total) in scores.items()])
    if misses:
        print()
        print("Uyuşmayanlar:")
        for line in misses:
            print(f"  {line}")


# ---------------------------------------------------------------------------
# Kayıt
# ---------------------------------------------------------------------------

def new_record(report_path: str, outcome: dict, rules: bool) -> dict:
    """Bir raporun kaydı: zaman, rapor yolu, iş kurallarının açık olup olmadığı ve zincirin sonucu."""
    return {"zaman": datetime.now().isoformat(timespec="seconds"), "rapor": report_path, "kurallar": rules,
            **outcome}


def result_path(report_path: str) -> Path:
    """Varsayılan sonuç dosyası: sonuclar/<rapor dosyasının adı>.json; standart girdi için sonuclar/stdin.json."""
    stem = "stdin" if report_path == "-" else Path(report_path).stem
    return DEFAULT_RESULTS_DIR / f"{stem}.json"


def save_record(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def save_records(path: Path, records: list[dict]) -> None:
    """Kayıtları JSON Lines olarak yazar: her satır bir rapor."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")


def shown(path: Path) -> str:
    """Yolu proje klasörüne göre, ters bölü kullanmadan yazar."""
    return (path.relative_to(PROJECT_DIR) if path.is_relative_to(PROJECT_DIR) else path).as_posix()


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
    print("İş kuralları (Triage validator'ları, ekip.yaml'a karşı; --no-rules ile kapanır):")
    for i, (field, rule) in enumerate(RULES, start=1):
        print(f"  R{i}  {field}: {rule}")
    return 0


def cmd_triage(args, client, pricing: dict, team: dict) -> int:
    if args.max_retries < 0:
        raise ValueError("--max-retries 0 ya da daha büyük olmalı.")
    report = read_report(args.report)
    outcome = triage_report(client, step_models(pricing, args), team, report, args.max_retries, not args.no_rules)
    record = new_record(args.report, outcome, not args.no_rules)
    print_record(record)
    out = Path(args.out) if args.out else result_path(args.report)
    save_record(out, record)
    print(f"Kaydedildi: {shown(out)}")
    return 0 if record["durum"] == "tamam" else EXIT_NEEDS_HUMAN


def cmd_batch(args, client, pricing: dict, team: dict) -> int:
    if args.max_retries < 0:
        raise ValueError("--max-retries 0 ya da daha büyük olmalı.")
    paths = sorted(Path(args.folder).glob("*.md"))
    if not paths:
        raise ValueError(f"{args.folder}: .md uzantılı rapor yok.")
    models = step_models(pricing, args)
    records = []
    for path in paths:
        outcome = triage_report(client, models, team, read_report(str(path)), args.max_retries, not args.no_rules)
        records.append(new_record(shown(path.resolve()), outcome, not args.no_rules))
    print_table(["Rapor", "Durum", "Öncelik", "Bileşen", "Sorumlu", "Kopya", "A", "B", "Maliyet"],
                [batch_row(record) for record in records])
    print()
    print("A ve B: adım başına deneme sayısı. 3+1, birincil modelin üç denemesinden sonra yedek modelin bir kez denediğini gösterir.")
    print_total([a for record in records for a in record["denemeler"]])
    out = Path(args.out) if args.out else DEFAULT_RESULTS_DIR / "batch.jsonl"
    save_records(out, records)
    print(f"Kaydedildi: {shown(out)}")
    return 0


def cmd_report(args) -> int:
    records = load_records(args.results)
    print_summary(summarize(records))
    if args.labels:
        print_agreement(args.labels, *label_agreement(records, load_labels(args.labels)))
    return 0


# ---------------------------------------------------------------------------
# Giriş noktası
# ---------------------------------------------------------------------------

def add_run_options(parser: argparse.ArgumentParser) -> None:
    """triage ve batch komutlarının ortak seçenekleri."""
    parser.add_argument("--model", help="Birincil model anahtarı (varsayılan: pricing.yaml > roller > birincil)")
    parser.add_argument("--max-retries", type=int, default=DEFAULT_MAX_RETRIES, help="Doğrulamadan geçemeyen yanıt için yeniden deneme sayısı (varsayılan: 2)")
    parser.add_argument("--no-rules", action="store_true", help="İş kurallarını kapat; yalnızca şema doğrulanır")
    parser.add_argument("--no-fallback", action="store_true", help="Denemeler tükenince yedek modele geçme")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="triage", description="Hata raporlarını Claude ile önceliklendiren triage asistanı.")
    parser.add_argument("--pricing", default=str(DEFAULT_PRICING_PATH), help="Model, fiyat ve rol dosyası (varsayılan: pricing.yaml)")
    parser.add_argument("--team", default=str(DEFAULT_TEAM_PATH), help="Ekip, bileşen sahipleri ve açık işler (varsayılan: ekip.yaml)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_schema = sub.add_parser("schema", help="Modele giden şemaları ve iş kurallarını göster (çağrı yapmaz)")
    p_schema.add_argument("--json", action="store_true", help="Şemaları API'ye gittiği hâliyle JSON olarak bas")

    p_triage = sub.add_parser("triage", help="Tek bir raporu önceliklendir (ücretli)")
    p_triage.add_argument("report", help="Hata raporu (metin ya da Markdown); '-' verilirse standart girdiden okunur")
    add_run_options(p_triage)
    p_triage.add_argument("--out", help="Sonuç dosyası (varsayılan: sonuclar/<rapor adı>.json)")

    p_batch = sub.add_parser("batch", help="Bir klasördeki tüm raporları önceliklendir (ücretli)")
    p_batch.add_argument("folder", help="Raporların bulunduğu klasör (.md dosyaları)")
    add_run_options(p_batch)
    p_batch.add_argument("--out", help="Sonuç dosyası, JSON Lines (varsayılan: sonuclar/batch.jsonl)")

    p_report = sub.add_parser("report", help="batch sonuçlarından deneme, ihlal, maliyet ve etiket uyumu raporu (çağrı yapmaz)")
    p_report.add_argument("results", help="batch komutunun yazdığı JSON Lines dosyası")
    p_report.add_argument("--labels", help="Beklenen kararlar (ör. etiketler.yaml); verilirse alan bazında uyum hesaplanır")
    return parser


def main(argv: list[str] | None = None, client=None) -> int:
    args = build_parser().parse_args(argv)

    try:
        offline = {"schema": cmd_schema, "report": cmd_report}
        if args.command in offline:
            return offline[args.command](args)

        pricing = load_pricing(Path(args.pricing))
        team = load_team(Path(args.team))
        if client is None:
            if not os.environ.get("ANTHROPIC_API_KEY"):
                print("Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.", file=sys.stderr)
                return 2
            client = anthropic.Anthropic()
        paid = {"triage": cmd_triage, "batch": cmd_batch}
        return paid[args.command](args, client, pricing, team)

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
