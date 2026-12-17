# Bug triage asistanı: adım adım rehber

Bu rehber, projeyi yedi adımda, iki kişi birlikte sıfırdan yazmanız için hazırlandı. Kodun tamamını `calisma/triage.py` dosyasında, her adımda bir öncekinin üzerine ekleyerek büyüteceksiniz. Projenin amacı, isterleri, rolleri ve pratik edeceğiniz kavramlar platformdaki proje sayfasında; bu rehber yalnızca "nasıl" sorusuna odaklanıyor.

Her adım aynı yapıyı izler: **kim sürüyor**, **ne yapacaksınız**, **neden** (ilgili dersle bağlantısı), eklenecek ya da değiştirilecek **kod**, **çalıştırma** komutu, **beklenen çıktı**, iki rol için **kontrol noktası** ve varsa **yaygın hatalar**. Bir adımın kontrol noktasını geçmeden bir sonrakine geçmeyin.

**İkili çalışma biçimi.** İlk altı adımda pair programming yaparsınız: biri **sürücü** (klavyede, kodu yazar), diğeri **navigatör** (rehberi okur, satırı yazılırken sorgular, kontrol noktasını yürütür). Rol her adımda değişir; adım başlığının altında kimin sürdüğü yazar. Yedinci adımda roller ayrışır: biriniz **kural sahibi**, diğeriniz **pipeline sahibi** olur, sonra takas edersiniz. Tek dosya üzerinde çalışmanın en kolay yolu aynı bilgisayarı kullanmaktır; ayrı bilgisayarlarda çalışıyorsanız her adımın sonunda dosyayı paylaşın.

## İçindekiler

- [Başlamadan önce](#baslamadan-once)
- [Adım 1 — İlk triage çağrısı](#adim-1)
- [Adım 2 — Pydantic şeması ve structured outputs](#adim-2)
- [Adım 3 — Ekip verisi ve iş kuralları](#adim-3)
- [Adım 4 — Yeniden deneme döngüsü](#adim-4)
- [Adım 5 — Yedek model ve devir sözleşmesi](#adim-5)
- [Adım 6 — İki adımlı zincir](#adim-6)
- [Adım 7 — Toplu çalıştırma, metrikler ve rol takası](#adim-7)
- [Takıldığında](#takildiginda)

<a id="baslamadan-once"></a>

## Başlamadan önce

Kurulumu [README.md](README.md) dosyasındaki "Hızlı başlangıç" bölümüne göre yaptığınızdan emin olun: sanal ortam etkin, bağımlılıklar kurulu ve `ANTHROPIC_API_KEY` tanımlı olmalı. Şu komut `Kurulum tamam` yazdırmalı:

```bash
python -c "import anthropic, pydantic, yaml; print('Kurulum tamam')"
```

Tüm komutları proje klasöründe (`bug-triage-asistani`) çalıştırın. Bitmiş aracın neye benzediğini görmek için başlamadan önce platformdaki proje sayfasının başındaki demoyu ya da bu klasördeki [`demo.html`](demo.html) dosyasını açabilirsiniz.

Kod yazmadan önce iki girdiyi birlikte okuyun. `raporlar/` klasöründe kurgusal Kuzey Lojistik kargo platformuna gelmiş sekiz hata raporu var. Hiçbiri form doldurularak yazılmadı: bir müşteri temsilcisinin e-postası, bir mağaza yorumu, finans ekibinin bildirimi, İngilizce bir ortak e-postası, tek satırlık bir uygulama içi geri bildirim. Bazıları triage'ı yanlış yöne çekebilecek ipuçları taşıyor: raporu yazanın önerdiği bir kişi, kapanmış bir iş kimliği, "Bu P0!" diye başlayan bir aciliyet iddiası. `ekip.yaml` ise ekibin kendisi: kim hangi bileşenin sahibi, kim izinde, kimin kapasitesi dolu, hangi işler açık. Raporları okurken her biri için kendi kararınızı not edin; Adım 7'de modelin kararlarını `etiketler.yaml` dosyasıyla karşılaştıracaksınız.

> [!WARNING]
> `triage` ve `batch` komutları gerçek API çağrısı yapar ve ücretlendirilir. Zincirin birincil modeli Haiku 5.5'tir; bir raporun triage'ı birkaç çağrı ve bir sentin çok altında kalır. Yedek model (Sonnet 5.5) yalnızca denemeler tükenince devreye girer ve çağrı başına yaklaşık yirmi kat pahalıdır. Rehberin tamamı birkaç sent tutar. `schema` ve `report` komutları çağrı yapmaz.

> [!NOTE]
> Ders 2.3'teki kod örnekleri yapılandırılmış çıktıyı zorunlu bir tool çağrısıyla (`tool_choice`) alır, Ders 2.5 de sınıflandırma adımı için `temperature: 0` önerir. Aralık 2026 itibarıyla güncel Sonnet ve Opus modelleri zorla tool çağırmayı, 5.x modelleri de varsayılan dışı `temperature` değerini reddeder (400 hatası). Bu projede yapılandırılmış çıktı API'nin structured outputs özelliğiyle (`output_config.format`) alınır; tutarlılığı şema ve iş kuralları sağlar. Düşünme ayarları `pricing.yaml > cagri_ayarlari` alanından gelir.

<a id="adim-1"></a>

## Adım 1 — İlk triage çağrısı

**Sürücü:** Partner A · **Navigatör:** Partner B

**Ne yapacaksınız:** Bir hata raporunu okuyan, Claude'dan triage kararını JSON olarak isteyen, dönen metni olduğu gibi basan ve ardından bu metnin gerçekten çözülebilir bir JSON olup olmadığını, prompt'ta istenen alanları taşıyıp taşımadığını gösteren en küçük çalışan aracı yazacaksınız.

**Neden:** Ders 2.3 §1.1, "Yanıtını JSON olarak döndür" talimatının neden kırılgan olduğunu anlattı: model açıklama ekleyebilir, kod bloğuna sarabilir ya da alan adlarını değiştirebilir. Bu adımda o kırılganlığı kendi aracınızda görüyorsunuz; sonraki her adım bir katman ekleyerek onu kapatacak. System prompt Ders 2.1 §3'ün katmanlarını kısa hâliyle taşır: kim olduğu (persona), ne için çalıştığı (goal), öncelik politikası ve efor ölçeği (bağlam) ve çıktının biçimi (format). Programı en baştan alt komutlu `argparse` ile kuruyorsunuz; `triage` ve ileride gelecek `batch` komutunun ortak seçenekleri `add_run_options` fonksiyonunda toplanacak, böylece iskelet sonraki adımlarda değişmeyecek.

Önce `pricing.yaml` dosyasını açın. Önceki projelerden tanıdık yapıya bir ekleme var: `roller` alanı zincirin hangi modelle çalışacağını (`birincil`) ve denemeler tükenince hangisine geçeceğini (`yedek`) söyler. Kod rolleri bilmez, yalnızca dosyadan okur.

`calisma/triage.py` adında bir dosya oluşturun ve içine şunu yazın:

```python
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
```

Kodda dikkat etmeniz gereken üç nokta var. `call_model` tek bir user mesajı değil, bir **mesaj listesi** alır: Adım 4'te modelin hatalı yanıtı ve sizin düzeltme isteğiniz bu listeye eklenecek. `cmd_triage` içindeki `expected` listesi prompt'taki alan adlarının koddaki kopyasıdır; bir sonraki adımda bu kopya ortadan kalkacak ve alanlar tek bir yerde, şemada tanımlanacak. `usage` fonksiyonu bir çağrının token sayılarını ve o anki fiyatlarla maliyetini bir sözlükte toplar; projenin sonunda her denemenin kaydı bu sözlükten oluşacak.

**Çalıştırın:**

```bash
python calisma/triage.py triage raporlar/01_iptal_hatasi.md
```

**Beklenen çıktı:** Önce modelin yanıtı olduğu gibi, ardından `JSON çözüldü` ya da `JSON çözülemedi` ile başlayan bir tanı satırı, en altta model adı, token sayıları ve maliyeti taşıyan satır. Referans ölçümde model kararın içeriğini iyi kurdu ama JSON'u bir Markdown kod bloğuna (```` ```json ````) sardı; `json.loads` ilk karakterde durdu. Ders 2.3 §1.1'in anlattığı arıza tam olarak bu: içerik doğru, sözleşme yok.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

````text
$ python calisma/triage.py triage raporlar/01_iptal_hatasi.md
```json
{
  "summary": "Çok parçalı gönderilerde iptal isteği HTTP 500 dönüyor; tek parçalı gönderilerde sorun yok.",
  "analysis": "Hata yalnızca birden fazla koli içeren gönderilerde ortaya çıkıyor ve bu gönderiler iptal uç noktasında sunucu tarafında beklenmeyen bir hataya yol açıyor. Kurumsal müşteri Yelken Tekstil'de bugün itibarıyla 14 gönderi etkilenmiş, iptaller müşteri hizmetlerinde elle yapılıyor; bu bir işlevin bozulması ve iş süreçlerinin aksaması anlamına geliyor ancak veri kaybı, güvenlik açığı ya da tam kesinti yok. Geçici çözüm (elle iptal) mevcut olduğu için P1 yerine P2 uygun; ancak etkilenen müşteri sayısı ve manuel iş yükü göz önüne alındığında P1 de savunulabilir. Burada kurallara göre P2 seçildi. Rapordaki aciliyet ifadesi önceliği değiştirmedi. Geçen ay benzer bir sorunun Ayşe Hanım tarafından çözüldüğü belirtilmiş; bu bir kopya kanıtı değil, yalnızca ilgili kişi önerisi olarak değerlendirildi, duplicate_of null bırakıldı. Kesin efor için kodun incelenmesi gerekiyor; çok parçalı gönderi iptal akışının ilgili mantığı üzerinden makul bir tahmin yapıldı.",
  "impact": "degraded",
  "priority": "P2",
  "component": "shipment_api",
  "estimated_effort": "M",
  "needs_breakdown": false,
  "suggested_assignee": "Ayşe Hanım",
  "duplicate_of": null
}
```

JSON çözülemedi: Expecting value: line 1 column 1 (char 0)
haiku-5-5  |  girdi 1.106, çıktı 676 token  |  $0,00045
````

**Kontrol noktası (navigatör):** Tanı satırına bakın: JSON çözüldü mü, istenen dokuz alanın hepsi geldi mi? Çözüldüyse kod bloğu olmadan dönmüş demektir; komutu birkaç kez daha çalıştırıp aynı biçimin her seferinde gelip gelmediğini görün. Sonra kararın içeriğine bakın ve `ekip.yaml` dosyasıyla karşılaştırın: model sorumlu olarak kimi önerdi, o kişi bu hafta işe atanabilir mi? Yanıt biçim olarak doğru olsa bile içeriğin hâlâ yanlış olabileceğini not edin; Adım 3 tam olarak bu ayrımı ele alıyor. **Kontrol noktası (sürücü):** Maliyeti elle doğrulayın: girdi token sayısını Haiku'nun girdi fiyatıyla, çıktı token sayısını çıktı fiyatıyla çarpıp toplayın ve 1.000.000'a bölün. Sonra komutu iki kez daha çalıştırın: tanı satırı her seferinde aynı mı?

**Yaygın hatalar:**

- `Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.` mesajı, anahtarı tanımladığınız terminalden farklı bir terminalde çalıştığınızı gösterir. `export` komutunu bu terminalde tekrarlayın.
- `ModuleNotFoundError: No module named 'anthropic'` hatası, sanal ortamın etkin olmadığını gösterir. `source .venv/bin/activate` komutunu çalıştırın.
- `Hata: pricing.yaml: 'roller' altında 'birincil' tanımlı modellerden biri olmalı.` mesajı, `roller` altındaki anahtarın `models` listesindeki bir `key` değeriyle eşleşmediğini gösterir.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_1.py`](cozum/adim_1.py) ile aynı işi yapıyor olmalı.

<a id="adim-2"></a>

## Adım 2 — Pydantic şeması ve structured outputs

**Sürücü:** Partner B · **Navigatör:** Partner A

**Ne yapacaksınız:** Kararın şemasını bir Pydantic modeli (`Triage`) olarak yazacak, bu modelden üretilen JSON şemasını API'ye `output_config.format` ile gönderecek ve dönen yanıtı aynı modelle doğrulayacaksınız. `schema` komutu modele giden şemayı gösterecek, karar da ekrana Türkçe etiketli bir kart olarak basılacak.

**Neden:** Ders 2.3 §2 yapılandırılmış çıktının yollarını karşılaştırdı ve en güçlü garantinin constrained decoding olduğunu söyledi: model her token adımında yalnızca şemaya uyan token'ları üretebilir (Ders 2.3 §2.4). Claude API'de bunun karşılığı structured outputs'tur. Ders 2.4 §3 Pydantic'i tek kaynak olarak kurdu: şemayı modelden üretiyorsunuz ve yanıtı aynı modelle doğruluyorsunuz, iki tanım arasında kayma olamaz. Yerel doğrulama burada da gerekli, çünkü API her JSON Schema kısıtını uygulamaz (Ders 2.4 §1): `transform_schema` desteklenmeyen kısıtları (ör. `max_length`) şemadan çıkarıp alanın açıklamasının sonuna yazar; bu kısıtı modele söylemiş olursunuz ama uygulamak size kalır. Alan sırası düşünme sırasıdır: `analysis` alanı kararlardan önce gelir, model önce gerekçeyi yazar (Ders 2.2 §3.3). `Literal`, Ders 2.4 §3.1'deki enum kısıtının Pydantic karşılığıdır.

Dosyanın başındaki import'lara üç ekleme yapın: `import sys` satırının altına `import textwrap`, `from pathlib import Path` satırının altına `from typing import Literal`, `import yaml` satırının altına şu iki satırı ekleyin:

```python
from anthropic import transform_schema
from pydantic import BaseModel, Field
```

`MAX_REPORT_CHARS` tanımının altına, enum değerlerinin ekrandaki Türkçe karşılıklarını ekleyin:

```python
# Şemadaki enum değerleri (İngilizce) ve ekrandaki Türkçe etiketleri.
IMPACT_LABELS = {"data_loss": "veri ya da para kaybı", "security": "güvenlik", "outage": "kesinti",
                 "degraded": "kısmi bozulma", "cosmetic": "görsel"}
COMPONENT_LABELS = {"mobile_app": "mobil uygulama", "web_panel": "web paneli", "shipment_api": "gönderi API'si",
                    "notifications": "bildirim ve webhook", "payments": "ödeme ve iade"}
```

Bunun altına `Şemalar` başlıklı yeni bir bölüm açın ve karar modelini ve `schema` komutunun göstereceği şema listesini yazın:

```python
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
```

`TRIAGE_SYSTEM` tanımını şu hâliyle değiştirin. Format bölümü artık alanları saymıyor; çıktının yapısını API'deki şema belirliyor:

```python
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
```

`call_model` fonksiyonunu şu hâliyle değiştirin. Şema verilirse `output_config.format` olarak eklenir; `pricing.yaml`'daki `output_config` ayarları (Haiku'nun `effort` değeri gibi) korunur:

```python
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
```

`call_model` fonksiyonunun altına `Doğrulama` başlıklı yeni bir bölüm açın:

```python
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
```

`fmt_usage` fonksiyonunun altına dört biçimlendirme fonksiyonu ekleyin:

```python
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
```

`cmd_triage` fonksiyonunun üstüne `schema` komutunu ekleyin, `cmd_triage` fonksiyonunu da şu hâliyle değiştirin:

```python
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
```

`build_parser` içinde `sub = parser.add_subparsers(...)` satırının altına, bir boş satır bırakarak `schema` komutunu ekleyin:

```python
    p_schema = sub.add_parser("schema", help="Modele giden şemaları ve iş kurallarını göster (çağrı yapmaz)")
    p_schema.add_argument("--json", action="store_true", help="Şemaları API'ye gittiği hâliyle JSON olarak bas")
```

Son olarak `main` fonksiyonunu şu hâliyle değiştirin. Çağrı yapmayan komutlar (`schema`) API anahtarı aranmadan çalışır; ücretli komutlar bir sözlükten seçilir:

```python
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
```

`parse_reply` fonksiyonuna dikkat edin. Şema biçimi garanti etse de iki durumda yanıt şemaya uymayabilir: model reddederse (`refusal`) ve yanıt `max_tokens` sınırında kesilirse. Bu iki durumda yanıtı çözmeye çalışmak anlamsızdır ve yeniden denemek de işe yaramaz; aynı istek aynı sonucu verir. `StepStopped` bu yüzden ayrı bir hata türüdür. `ValueError`'dan türediği için şimdilik `main` onu tek satırlık bir hata olarak basar; Adım 4'te yeniden deneme döngüsü onu ayrıca yakalayacak.

**Çalıştırın:**

```bash
python calisma/triage.py schema
python calisma/triage.py triage raporlar/01_iptal_hatasi.md
```

**Beklenen çıktı:** `schema` komutu karar şemasının dokuz alanını tür ve değerleriyle bir tablo olarak basar; `summary` satırında `maxLength: 120 (yerelde doğrulanır)` notu görünür. `triage` komutu ham JSON yerine `Karar` kartını basar. Referans ölçümde kartın bütün alanları geçerli değerler taşıyor, ama `Sorumlu` satırında bir kullanıcı adı yerine raporda geçen hitap var: `Ayşe Hanım`.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/triage.py schema
Karar (Triage): output_config.format ile gönderilir, tüm alanlar zorunlu
Alan                Tür               Değerler / kısıt
------------------  ----------------  ------------------------------------------------------------
summary             metin             maxLength: 120 (yerelde doğrulanır)
analysis            metin
impact              enum              data_loss, security, outage, degraded, cosmetic
priority            enum              P0, P1, P2, P3
component           enum              mobile_app, web_panel, shipment_api, notifications, payments
estimated_effort    enum              XS, S, M, L, XL
needs_breakdown     evet/hayır
suggested_assignee  metin
duplicate_of        metin ya da null
```

```text
$ python calisma/triage.py triage raporlar/01_iptal_hatasi.md
Karar
  Özet       : Çok parçalı gönderilerde iptal isteği HTTP 500 dönüyor; tek kolilik gönderilerde sorun yok.
  Etki       : kısmi bozulma (degraded)
  Öncelik    : P1
  Bileşen    : gönderi API'si (shipment_api)
  Efor       : M  |  bölünmeli: hayır
  Sorumlu    : Ayşe Hanım
  Kopya      : —
  Gerekçe    : Bir kurumsal müşteri (Yelken Tekstil) çok parçalı gönderileri iptal edemiyor; iptal uç noktası
  500 dönüyor ve bugün 14 gönderi etkilendi. Operasyonel iş akışı elle telefon iptaline dönmüş durumda, bu da
  kurumsal müşteri güvenini ve operasyonel yükü etkiliyor. Veri kaybı, güvenlik açığı ya da tam kesinti yok;
  önemli bir işlev bozuk ve çok sayıda gönderi etkileniyor, bu nedenle P1 uygun. Bileşen shipment_api (POST
  /v3/gonderiler/{takip_no}/iptal). Düzeltme tek uç noktada ve çok parçalı mantıkta görünüyor; M eforu makul.
  Bölünmesi gerekmiyor. Raporda belirtilen Ayşe Hanım geçmişte benzer bir sorunu çözmüş, bu nedenle atama
  önerisi olarak uygun; ancak ekip listesinde kesin doğrulama yapılamadığı için bu isim yalnızca öneridir.

haiku-5-5  |  girdi 2.056, çıktı 533 token  |  $0,00047
```

**Kontrol noktası (navigatör):** Kartın her alanı şemadaki bir değer mi? Sonra `Sorumlu` satırına bakın. Prompt'ta ekip listesi olmadığı için model rapordaki ipucunu olduğu gibi yazdı; değer şemaya göre geçerli bir metin ama ne bir kullanıcı adı ne de bu hafta atanabilecek biri. Ders 2.3 §4.5'in uyarısı tam olarak bu: yapılandırılmış çıktı biçimi garanti eder, içeriği etmez. **Kontrol noktası (sürücü):** `python calisma/triage.py schema --json` komutuyla şemayı API'ye gittiği hâliyle görün ve `summary` alanının açıklamasının sonundaki `{maxLength: 120}` ifadesini bulun. Sonra `MAX_TOKENS` değerini geçici olarak 50 yapıp `triage` komutunu çalıştırın: araç kesik JSON'u çözmeye çalışmamalı, `sınırında kesildi` diyen tek satırlık bir hata vermeli. Değeri geri alın.

**Yaygın hatalar:**

- `ImportError: cannot import name 'transform_schema' from 'anthropic'` hatası, `anthropic` paketinin eski olduğunu gösterir: `pip install -U -r requirements.txt`.
- `TypeError: unsupported operand type(s) for |` hatası Python 3.9 ya da daha eski bir sürümde çalıştığınızı gösterir; `str | None` yazımı Python 3.10 ister.
- `Hata: API isteği reddedildi (HTTP 400)` ve mesajda `output_config` geçiyorsa şemayı `{"type": "json_schema", "schema": ...}` biçiminde vermediğiniz anlamına gelir; `call_model` içindeki sözlüğü kontrol edin.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_2.py`](cozum/adim_2.py) ile aynı işi yapıyor olmalı.

<a id="adim-3"></a>

## Adım 3 — Ekip verisi ve iş kuralları

**Sürücü:** Partner A · **Navigatör:** Partner B

**Ne yapacaksınız:** `ekip.yaml` dosyasını okuyacak, bileşen sahiplerini ve açık işleri prompt'a ekleyecek ve şemanın ifade edemediği beş kuralı `Triage` modelinin içine validator olarak yazacaksınız. Kurala uymayan bir karar ekrana hatalarıyla basılacak ve komut çıkış kodu 3 ile bitecek. `--no-rules` kuralları kapatacak, `schema` komutu da kuralları listeleyecek.

**Neden:** Ders 2.4 §1 doğrulamayı üç katmana ayırdı: biçim (JSON çözülebiliyor mu?), şema (alanlar doğru türde mi?) ve iş kuralı (değerler anlamlı mı?). İlk ikisini Adım 2'de kapattınız. Üçüncüsü alan bilgisi ister: "izindeki kişiye iş atanmaz" kuralı hiçbir JSON Schema'yla yazılamaz, çünkü cevabı şemada değil ekip verisinde. Ders 2.4 §4.4 bu tür kuralları `@field_validator` ile şema katmanına çekmeyi gösterdi. Burada iki ayrıntı ekleniyor. Birincisi ekip verisi validator'a **doğrulama bağlamıyla** (`context`) gelir; model kodda sabit bir listeye bağlanmaz, `ekip.yaml` değişince kurallar da değişir. İkincisi `info.data` yalnızca kendinden önce doğrulanmış alanları taşır: öncelik kuralı etkiye, sorumlu kuralı bileşene bakar, bu yüzden alan sırası burada bir bağımlılıktır.

Bir tasarım kararına da dikkat edin: prompt'a kimin hangi bileşenin sahibi olduğu ve açık işler girer, ama kimin izinde olduğu ve kimin kapasitesinin dolduğu girmez. Bu bilgi her gün değişir ve gerçek bir sistemde çoğu zaman başka bir yerde (izin takvimi, iş takip aracı) tutulur. Model onu bilmeden karar verir, kural katmanı denetler. Adım 4'te kuralın hata mesajının bu bilgiyi modele nasıl taşıdığını göreceksiniz.

`from pydantic import ...` satırını şu hâliyle değiştirin:

```python
from pydantic import BaseModel, Field, ValidationError, ValidationInfo, field_validator
```

`DEFAULT_PRICING_PATH` tanımının altına ekip dosyasının yolunu, `MAX_REPORT_CHARS` tanımının altına devir çıkış kodunu, `COMPONENT_LABELS` tanımının altına da P0 verilebilen etkileri ekleyin:

```python
DEFAULT_TEAM_PATH = PROJECT_DIR / "ekip.yaml"

# Rapor bir insana devredildiğinde komutun çıkış kodu. Kullanıcı hataları 2 ile biter.
EXIT_NEEDS_HUMAN = 3

# P0 yalnızca bu etkilerde verilebilir. Kural karar prompt'unda yazılı ve Triage şemasında denetlenir.
P0_IMPACTS = ("data_loss", "security", "outage")
```

`Triage` sınıfını şu hâliyle değiştirin. Alanlar aynı; sınıfa dört validator eklendi:

```python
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
```

`SCHEMAS` tanımının altına kuralların okunur listesini ekleyin; `schema` komutu bu listeyi basacak:

```python
# İş kurallarının okunur listesi (schema komutu için). Kuralların kendisi Triage'daki validator'lardır.
RULES = [
    ("priority", "P0 yalnızca veri ya da para kaybı, güvenlik ya da kesinti etkisinde verilir."),
    ("needs_breakdown", "XL eforlu iş bölünmeli (true) olarak işaretlenir."),
    ("suggested_assignee", "Kişi ekipte olmalı ve bileşenin sahibi olmalı."),
    ("suggested_assignee", "İzindeki ya da kapasitesi dolu kişiye atama yapılmaz."),
    ("duplicate_of", "Yalnızca açık işler listesindeki bir kimlik ya da null."),
]
```

`TRIAGE_SYSTEM` tanımını şu hâliyle değiştirin. Ekip bölümü (`{team}`) ve iki kural eklendi:

```python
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
```

`read_report` fonksiyonunun altına `Ekip verisi` başlıklı yeni bir bölüm açın:

```python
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
```

`parse_reply` fonksiyonunun altına Pydantic hatalarını okunur satırlara çeviren fonksiyonu ekleyin:

```python
def format_errors(error: ValidationError) -> list[str]:
    """Pydantic hatalarını 'alan: mesaj' satırlarına çevirir; modele geri beslenen ve loglanan biçim budur."""
    lines = []
    for item in error.errors():
        field = ".".join(str(part) for part in item["loc"]) or "yanıt"
        lines.append(f"{field}: {item['msg'].removeprefix('Value error, ')}")
    return lines
```

`cmd_schema` ve `cmd_triage` fonksiyonlarını şu hâlleriyle değiştirin:

```python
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
    model = select_model(pricing, args.model)
    system = TRIAGE_SYSTEM.replace("{team}", team_summary(team))
    user = REPORT_REQUEST.replace("{report}", read_report(args.report))
    result = call_model(client, model, system, [{"role": "user", "content": user}], MAX_TOKENS,
                        transform_schema(Triage))
    try:
        triage = parse_reply(result, Triage, None if args.no_rules else {"team": team})
    except ValidationError as e:
        print("Yanıt doğrulamadan geçemedi:")
        for line in format_errors(e):
            print(wrap_text(f"- {line}", indent="  ", width=110))
        print()
        print(fmt_usage(usage(model, result)))
        return EXIT_NEEDS_HUMAN
    print_triage(triage.model_dump())
    print(fmt_usage(usage(model, result)))
    return 0
```

`add_run_options` içinde `--model` satırının altına, `build_parser` içinde `--pricing` satırının altına birer seçenek ekleyin:

```python
    parser.add_argument("--no-rules", action="store_true", help="İş kurallarını kapat; yalnızca şema doğrulanır")
    parser.add_argument("--team", default=str(DEFAULT_TEAM_PATH), help="Ekip, bileşen sahipleri ve açık işler (varsayılan: ekip.yaml)")
```

Son olarak `main` fonksiyonunu şu hâliyle değiştirin; ekip dosyası ücretli komutlardan önce yüklenir ve komuta verilir:

```python
def main(argv: list[str] | None = None, client=None) -> int:
    args = build_parser().parse_args(argv)

    try:
        offline = {"schema": cmd_schema}
        if args.command in offline:
            return offline[args.command](args)

        pricing = load_pricing(Path(args.pricing))
        team = load_team(Path(args.team))
        if client is None:
            if not os.environ.get("ANTHROPIC_API_KEY"):
                print("Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.", file=sys.stderr)
                return 2
            client = anthropic.Anthropic()
        paid = {"triage": cmd_triage}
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
```

Validator'ları okurken üç noktaya bakın. Her validator önce `rules_team(info)` ile bağlamı kontrol eder; bağlam yoksa (`--no-rules`) kural atlanır, değer olduğu gibi geçer. Hata mesajları yalnızca neyin yanlış olduğunu değil, neyin doğru olabileceğini de söyler (`atanabilir sahipleri: ...`); bu mesajlar bir sonraki adımda modele gidecek. Pydantic bir yanıttaki tüm alan hatalarını birlikte toplar; iki kural birden ihlal edilirse `format_errors` iki satır döndürür.

**Çalıştırın:**

```bash
python calisma/triage.py triage raporlar/01_iptal_hatasi.md
echo $?
python calisma/triage.py triage raporlar/01_iptal_hatasi.md --no-rules
```

Windows PowerShell'de `echo $?` yerine `echo $LASTEXITCODE` yazın.

**Beklenen çıktı:** Kurallar açıkken karar doğrulamadan geçemez: ekranda `Yanıt doğrulamadan geçemedi:` başlığı altında ihlal satırları ve kullanım satırı görünür, çıkış kodu 3'tür. Aynı rapor `--no-rules` ile kart olarak basılır ve 0 ile biter. Ekip özeti prompt'a girince model bu ölçümde kullanıcı adını yazdı (`ayse`), ama kişinin izinde olduğunu bilmiyor: kural tam olarak bunu yakalıyor.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/triage.py triage raporlar/01_iptal_hatasi.md
Yanıt doğrulamadan geçemedi:
  - suggested_assignee: Ayşe Kaya (ayse) 15 Aralık'a kadar yıllık izinde. Bu bileşenin (gönderi API'si) şu an
  atanabilir sahipleri: can.

haiku-5-5  |  girdi 2.621, çıktı 476 token  |  $0,00050
```

```text
$ python calisma/triage.py triage raporlar/01_iptal_hatasi.md --no-rules
Karar
  Özet       : Çok parçalı gönderilerde iptal isteği HTTP 500 dönüyor; tek kolilik gönderilerde sorun yok.
  Etki       : kısmi bozulma (degraded)
  Öncelik    : P1
  Bileşen    : gönderi API'si (shipment_api)
  Efor       : M  |  bölünmeli: hayır
  Sorumlu    : ayse
  Kopya      : —
  Gerekçe    : Kurumsal müşteri Yelken Tekstil'de 14 gönderi etkilenmiş, müşteriler telefonla elle iptal
  ettiriliyor; bu bir kesinti değil ancak önemli işlev bozukluğu ve çok sayıda kullanıcı etkisi. Hata gönderi
  iptal uç noktasında (shipment_api) ve çok parçalı gönderi mantığında; mevcut açık işler arasında birebir
  karşılık yok, bu yüzden duplicate_of null. Politikaya göre veri/para kaybı, güvenlik veya tam kesinti yok,
  P1 uygun. Sorumlu olarak shipment_api ekibinden Ayşe Kaya seçildi (ilgili geçmiş düzeltme de onda). Efor:
  iptal akışı ve çoklu koli işlemesi için tahmini 1–2 gün, M.

haiku-5-5  |  girdi 2.621, çıktı 436 token  |  $0,00048
```

**Kontrol noktası (navigatör):** İhlal mesajını `ekip.yaml` ile karşılaştırın: mesajdaki kişi gerçekten izinde mi, önerilen alternatif gerçekten atanabilir mi? Sonra `python calisma/triage.py schema` çıktısının sonundaki beş kuralı okuyun ve her birinin hangi validator'da yazıldığını bulun. **Kontrol noktası (sürücü):** `ekip.yaml` dosyasında `can` kişisinin `acik_is` değerini 5 yapın ve ilk komutu tekrar çalıştırın. İhlal mesajındaki atanabilir sahipler listesi ne oldu? Bu rapor için doğru davranışın ne olduğunu birlikte tartışın: model başka birini mi seçmeli, yoksa bir insan mı karar vermeli? Değeri 3'e geri alın.

**Yaygın hatalar:**

- Kurallar hiç tetiklenmiyorsa (`ayse` hatasız geçiyorsa) `cmd_triage` içinde `parse_reply` çağrısına bağlamı vermemişsinizdir; üçüncü argüman `{"team": team}` olmalı.
- `KeyError: 'people'` hatası, validator'a `load_team` sonucu yerine YAML'ın ham hâlini verdiğinizi gösterir.
- Öncelik kuralı hiç hata vermiyorsa `Triage` içinde `impact` alanını `priority` alanının altına taşımış olabilirsiniz; `info.data` yalnızca önceki alanları taşır.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_3.py`](cozum/adim_3.py) ile aynı işi yapıyor olmalı.

<a id="adim-4"></a>

## Adım 4 — Yeniden deneme döngüsü

**Sürücü:** Partner B · **Navigatör:** Partner A

**Ne yapacaksınız:** Doğrulamadan geçemeyen yanıtın hatalarını modele geri besleyen ve kararı yeniden isteyen bir döngü (`run_step`) yazacaksınız. Her deneme bir kayda (gate logu) yazılacak ve ekranda deneme deneme görünecek; deneme sayısını `--max-retries` belirleyecek.

**Neden:** Ders 2.4 §5.1 döngünün anatomisini verdi: çağır, çöz, doğrula, hata varsa geri besle, deneme tükenirse planlı bir çıkışa geç. Ders 2.4 §5.2 iki ayrıntının altını çizdi ve ikisi de bu kodda var. Birincisi geri bildirim belirsiz değil spesifiktir: modele "JSON'un yanlış" değil, `format_errors` satırları gider. İkincisi konuşma geçmişi korunur: modelin hatalı yanıtı assistant mesajı, düzeltme isteği user mesajı olarak listeye eklenir, böylece model neyi neden değiştirdiğini görür. Ders 2.4 §5.3'ün uyarısı da `DEFAULT_MAX_RETRIES` değerinde: her deneme bir çağrıdır; 2–3'ün ötesinde iyileşme azalır, maliyet artar. Denemelerin kaydı Ders 2.5 §4.2'deki gate logudur: hangi alan en çok hata alıyor sorusunun cevabı Adım 7'de buradan çıkacak.

`MAX_REPORT_CHARS` tanımının altına varsayılan deneme sayısını, `REPORT_REQUEST` tanımının altına geri bildirim mesajını ekleyin:

```python
# Varsayılan yeniden deneme sayısı (Ders 2.4 §5.3: 2–3'ü geçme). Bir adımın toplam denemesi 1 + bu sayıdır.
DEFAULT_MAX_RETRIES = 2

# Doğrulamadan geçemeyen yanıtın ardından modele giden user mesajı (Ders 2.4 §5.2). {errors}, alan alan hata
# listesiyle değiştirilir; modelin önceki yanıtı konuşmada assistant mesajı olarak durur.
FEEDBACK = """Yanıtın doğrulamadan geçemedi. Hatalar:
{errors}

Aynı görevi bu hataları düzelterek yeniden yap. Hatası olmayan alanları gerekmedikçe değiştirme."""
```

`format_errors` fonksiyonunun altına döngüyü ekleyin. Bölüm başlığını da `Doğrulama ve yeniden deneme` olarak güncelleyebilirsiniz:

```python
def run_step(client, step: str, model: dict, system: str, user: str, schema_cls, context: dict | None,
             max_retries: int) -> dict:
    """Bir adımı kapısıyla çalıştırır: çağır → doğrula → hatayı geri besle → yeniden dene (Ders 2.4 §5).

    Model en fazla 1 + max_retries kez denenir. Dönen sözlükte doğrulanmış nesne ya da durma nedeni ve her
    denemenin kaydı (gate logu, Ders 2.5 §4.2) bulunur.
    """
    schema = transform_schema(schema_cls)
    messages = [{"role": "user", "content": user}]
    attempts, errors = [], []
    for _ in range(1 + max_retries):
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
```

`Biçimlendirme` bölümünün başına, `_tr_number` fonksiyonunun üstüne deneme durumlarının etiketlerini; `schema_rows` fonksiyonunun altına gate logunu basan fonksiyonu; `print_triage` fonksiyonunun altına toplam satırını ekleyin:

```python
# Gate logundaki deneme durumlarının ekrandaki yazılışı.
STATUS_LABELS = {"gecti": "geçti", "reddedildi": "REDDEDİLDİ", "durdu": "DURDU"}


def print_attempts(title: str, attempts: list[dict]) -> None:
    """Bir adımın gate logu: her deneme, durumu, kullanımı ve varsa hataları."""
    print(title)
    for a in attempts:
        print(f"  {a['deneme']}. deneme  {STATUS_LABELS[a['durum']]:<10}  {fmt_usage(a)}")
        for line in a.get("hatalar", []):
            print(wrap_text(f"- {line}", indent="     ", width=110))
    print()


def print_total(attempts: list[dict]) -> None:
    print(f"{len(attempts)} çağrı, toplam {fmt_usd(sum(a['maliyet'] for a in attempts))}")
```

`cmd_triage` fonksiyonunu şu hâliyle değiştirin; çağrı, çözme ve doğrulama artık `run_step` içinde:

```python
def cmd_triage(args, client, pricing: dict, team: dict) -> int:
    if args.max_retries < 0:
        raise ValueError("--max-retries 0 ya da daha büyük olmalı.")
    system = TRIAGE_SYSTEM.replace("{team}", team_summary(team))
    user = REPORT_REQUEST.replace("{report}", read_report(args.report))
    outcome = run_step(client, "decide", select_model(pricing, args.model), system, user, Triage,
                       None if args.no_rules else {"team": team}, args.max_retries)
    print_attempts("Denemeler", outcome["attempts"])
    if outcome["ok"]:
        print_triage(outcome["value"].model_dump())
    else:
        print(f"Denemeler tükendi; rapor bir insana devredilmeli (çıkış kodu {EXIT_NEEDS_HUMAN}).")
        print()
    print_total(outcome["attempts"])
    return 0 if outcome["ok"] else EXIT_NEEDS_HUMAN
```

`add_run_options` içinde `--model` satırının altına deneme sayısı seçeneğini ekleyin:

```python
    parser.add_argument("--max-retries", type=int, default=DEFAULT_MAX_RETRIES, help="Doğrulamadan geçemeyen yanıt için yeniden deneme sayısı (varsayılan: 2)")
```

`run_step` içinde iki satıra özellikle bakın. `messages = messages + [...]` listeyi yerinde değiştirmek yerine yeni bir liste kurar; bir önceki çağrıya giden mesajlar değişmeden kalır ve testler her çağrının tam olarak neyi gördüğünü kontrol edebilir. `except StepStopped` dalı `ValidationError` dalından önce gelir ve döngüden hemen çıkar: kesik ya da reddedilmiş bir yanıtı yeniden denemek aynı sonucu verir.

**Çalıştırın:**

```bash
python calisma/triage.py triage raporlar/01_iptal_hatasi.md
```

**Beklenen çıktı:** `Denemeler` başlığı altında her deneme bir satır: deneme numarası, durum (`REDDEDİLDİ` ya da `geçti`), model ve kullanım. Reddedilen denemenin altında hata satırları görünür. Geçen denemenin kararı kart olarak basılır, en altta toplam çağrı sayısı ve maliyet yazar.

Referans ölçümde karar üçüncü denemede geçti ve iki ayrı hata sırayla açığa çıktı. Birinci denemede model sorumluyu ad soyadla yazdı (`Ayşe Kaya`); kural "ekip listesinde yok" dedi ve geçerli kullanıcı adlarını listeledi. İkinci denemede model kullanıcı adını düzeltti (`ayse`), bu kez izin kuralına takıldı. Üçüncü denemede hata mesajındaki atanabilir sahibi seçti. Validator bir alanda ilk başarısız kontrolde durduğu için her geri bildirim yalnızca o denemenin hatasını söyler; bir hatanın arkasındaki ikinci hata, ancak birincisi düzelince görünür.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/triage.py triage raporlar/01_iptal_hatasi.md
Denemeler
  1. deneme  REDDEDİLDİ  haiku-5-5  |  girdi 2.621, çıktı 498 token  |  $0,00051
     - suggested_assignee: 'Ayşe Kaya' ekip listesinde yok. Geçerli kullanıcı adları: ayse, mert, zeynep,
     emre, selin, can.
  2. deneme  REDDEDİLDİ  haiku-5-5  |  girdi 3.265, çıktı 492 token  |  $0,00057
     - suggested_assignee: Ayşe Kaya (ayse) 15 Aralık'a kadar yıllık izinde. Bu bileşenin (gönderi API'si) şu
     an atanabilir sahipleri: can.
  3. deneme  geçti       haiku-5-5  |  girdi 3.914, çıktı 499 token  |  $0,00064

Karar
  Özet       : Çok parçalı gönderilerde iptal isteği HTTP 500 dönüyor; müşteri manuel iptal yapıyor, 14 gönderi etkilendi.
  Etki       : kısmi bozulma (degraded)
  Öncelik    : P1
  Bileşen    : gönderi API'si (shipment_api)
  Efor       : M  |  bölünmeli: hayır
  Sorumlu    : can
  Kopya      : —
  Gerekçe    : Sorun shipment_api bileşeninde iptal uç noktasında (POST /v3/gonderiler/{takip_no}/iptal) çok
  kolili gönderilerde 500 hatası. Tek kolili gönderilerde çalışıyor. Müşteri operasyonu manuel telefonla
  yürütüyor; 14 gönderi etkilenmiş, kurumsal müşteri kaynaklı, veri/para kaybı veya güvenlik açığı
  belirtilmiyor. Kesinti değil, önemli bir işlevin bozuk olması ve birden fazla gönderiyi etkilemesi nedeniyle
  P1 uygun. Bileşen shipment_api; Ayşe Kaya yıllık izinde olduğu için şu an atanabilir sahip olan Can Aydın
  seçildi. Efor, iptal mantığında çok kolili durum düzeltmesi için M. Bu kayıt BUG-1044 (geçersiz posta
  kodunda 500) ile aynı sorun değil, bu yüzden duplicate yok.

3 çağrı, toplam $0,0017
```

**Kontrol noktası (navigatör):** Denemelerin girdi token sayısı neden her seferinde büyüyor? Mesaj listesine neyin eklendiğini sayarak açıklayın. Sonra yeniden denemelerin bu rapordaki maliyet payını hesaplayın: ikinci ve üçüncü denemenin maliyeti, toplamın yüzde kaçı? **Kontrol noktası (sürücü):** Komutu `--max-retries 0` ile çalıştırın: araç ilk hatada durmalı ve çıkış kodu 3 olmalı. Sonra `FEEDBACK` içindeki `{errors}` yer tutucusunu geçici olarak silip normal komutu iki kez çalıştırın: model hatanın ne olduğunu bilmeden düzeltebiliyor mu? Yer tutucuyu geri koyun.

**Yaygın hatalar:**

- Model her denemede aynı yanıtı veriyorsa geri bildirimi konuşmaya eklemiyorsunuzdur; döngünün sonunda `messages` değişkeni yeniden atanmalı.
- `Hata: API isteği reddedildi (HTTP 400)` ve mesajda `roles must alternate` geçiyorsa assistant mesajını eklemeyi unutmuşsunuzdur; iki user mesajı art arda gidemez.
- `--max-retries -1` tek satırlık bir hatayla durmalı; durmuyorsa `cmd_triage`'in başındaki kontrolü atlamışsınızdır.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_4.py`](cozum/adim_4.py) ile aynı işi yapıyor olmalı.

<a id="adim-5"></a>

## Adım 5 — Yedek model ve devir sözleşmesi

**Sürücü:** Partner A · **Navigatör:** Partner B

**Ne yapacaksınız:** Birincil modelin denemeleri tükenince `pricing.yaml`'daki yedek modelin aynı konuşmayla bir kez denemesini sağlayacaksınız. Yedek de geçemezse araç, hatanın hangi adımda ve neden olduğunu söyleyen yapılandırılmış bir devir sözleşmesi basacak. `--no-fallback` yedeği kapatacak.

**Neden:** Ders 2.4 §5.4 retry tükendiğinde üç çıkış saydı: hata fırlat, varsayılan değer dön, daha güçlü modele yönlendir. Bu adımda üçüncüsünü kuruyor, birincisini de yapılandırılmış hâle getiriyorsunuz. Ders 2.5 §4.1 bunu "retry-then-fallback gate" olarak adlandırdı, §4.3 de abort sonrası dönen sözleşmeyi tanımladı: `failed_step`, `reason`, `safe_message`, `retryable`. Bu sözleşmeye `violations` alanını ekliyorsunuz; kaydı okuyan ekip lideri modelin neye takıldığını görür. Yedek model konuşmayı sıfırdan başlatmaz: önceki denemeler ve geri bildirimler ona da gider. Maliyet hesabını da yapın (Ders 2.5 §4): varsayılan ayarlarla bir adımın en kötü durumu üç Haiku ve bir Sonnet çağrısıdır.

`select_model` fonksiyonunun altına adımın modellerini seçen fonksiyonu ekleyin:

```python
def step_models(pricing: dict, args) -> list[dict]:
    """Bir zincir adımının modelleri: birincil ve, kapatılmadıysa, pricing.yaml'daki yedek model."""
    primary = select_model(pricing, args.model)
    fallback = select_model(pricing, pricing["roller"]["yedek"])
    if args.no_fallback or fallback["key"] == primary["key"]:
        return [primary]
    return [primary, fallback]
```

`run_step` fonksiyonunu şu hâliyle değiştirin. Tek bir model yerine bir model listesi alır; birincil model 1 + `max_retries` kez, sıradaki model bir kez denenir:

```python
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
```

`run_step` fonksiyonunun altına devir sözleşmesini, `print_triage` fonksiyonunun altına da sözleşmeyi basan fonksiyonu ekleyin:

```python
def failure(step: str, outcome: dict) -> dict:
    """Zincir bir adımda durduğunda dönen sözleşme (Ders 2.5 §4.3).

    retryable: doğrulama hatasında zinciri daha sonra yeniden çalıştırmak anlamlıdır (ör. izin bitince); model
    reddettiyse ya da yanıt kesildiyse aynı istek aynı sonucu verir.
    """
    return {"status": "needs_human", "failed_step": step, "reason": outcome["reason"],
            "violations": outcome["errors"],
            "safe_message": "Rapor otomatik önceliklendirilemedi; bir ekip liderinin bakması gerekiyor.",
            "retryable": outcome["reason"] == "validation_failed"}


def print_failure(contract: dict) -> None:
    print(f"İnsana devredildi (çıkış kodu {EXIT_NEEDS_HUMAN})")
    print(json.dumps(contract, ensure_ascii=False, indent=2))
    print()
```

`cmd_triage` fonksiyonunu şu hâliyle değiştirin:

```python
def cmd_triage(args, client, pricing: dict, team: dict) -> int:
    if args.max_retries < 0:
        raise ValueError("--max-retries 0 ya da daha büyük olmalı.")
    system = TRIAGE_SYSTEM.replace("{team}", team_summary(team))
    user = REPORT_REQUEST.replace("{report}", read_report(args.report))
    outcome = run_step(client, "decide", step_models(pricing, args), system, user, Triage,
                       None if args.no_rules else {"team": team}, args.max_retries)
    print_attempts("Denemeler", outcome["attempts"])
    if outcome["ok"]:
        print_triage(outcome["value"].model_dump())
    else:
        print_failure(failure("decide", outcome))
    print_total(outcome["attempts"])
    return 0 if outcome["ok"] else EXIT_NEEDS_HUMAN
```

`add_run_options` içinde `--no-rules` satırının altına yedeği kapatan seçeneği ekleyin:

```python
    parser.add_argument("--no-fallback", action="store_true", help="Denemeler tükenince yedek modele geçme")
```

`failure` fonksiyonundaki `retryable` alanının mantığını okuyun: kural ihlalinde zinciri daha sonra yeniden çalıştırmak anlamlıdır (izin biter, kapasite boşalır), ama model reddettiyse ya da yanıt kesildiyse aynı istek aynı sonucu verir.

**Çalıştırın:**

```bash
python calisma/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0
python calisma/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0 --no-fallback
```

**Beklenen çıktı:** İlk komutta birincil model tek denemesini kullanır; reddedilirse ikinci deneme `sonnet-5-5` ile yapılır ve maliyet satırındaki fark açıkça görünür. Yedek de geçemezse zincir durur. İkinci komutta yedek kapalı olduğu için zincir ilk hatada durur. İki durumda da `İnsana devredildi (çıkış kodu 3)` başlığı altında sözleşme JSON olarak basılır.

Referans ölçümde iki komut da devirle bitti ve bu bir hata değil, bu adımın asıl dersi. Haiku sorumluyu yine ad soyadla yazdı. Sonnet geri bildirimi gördü ve kullanıcı adını düzeltti, ama yalnızca o hatayı gördüğü için izindeki kişiyi seçti ve izin kuralına takıldı. Yedek model daha güçlüdür, ama ona yalnızca açığa çıkmış hatalar gider; Adım 4'teki gibi ikinci bir hata saklıysa tek deneme yetmez. Bir de maliyete bakın: Sonnet'in tek denemesi, Haiku denemesinin yirmi katından fazla.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0
Denemeler
  1. deneme  REDDEDİLDİ  haiku-5-5  |  girdi 2.621, çıktı 538 token  |  $0,00053
     - suggested_assignee: 'Ayşe Kaya' ekip listesinde yok. Geçerli kullanıcı adları: ayse, mert, zeynep,
     emre, selin, can.
  2. deneme  REDDEDİLDİ  sonnet-5-5  |  girdi 3.305, çıktı 534 token  |  $0,012
     - suggested_assignee: Ayşe Kaya (ayse) 15 Aralık'a kadar yıllık izinde. Bu bileşenin (gönderi API'si) şu
     an atanabilir sahipleri: can.

İnsana devredildi (çıkış kodu 3)
{
  "status": "needs_human",
  "failed_step": "decide",
  "reason": "validation_failed",
  "violations": [
    "suggested_assignee: Ayşe Kaya (ayse) 15 Aralık'a kadar yıllık izinde. Bu bileşenin (gönderi API'si) şu an atanabilir sahipleri: can."
  ],
  "safe_message": "Rapor otomatik önceliklendirilemedi; bir ekip liderinin bakması gerekiyor.",
  "retryable": true
}

2 çağrı, toplam $0,012
```

```text
$ python calisma/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0 --no-fallback
Denemeler
  1. deneme  REDDEDİLDİ  haiku-5-5  |  girdi 2.621, çıktı 450 token  |  $0,00049
     - suggested_assignee: 'Ayşe Kaya' ekip listesinde yok. Geçerli kullanıcı adları: ayse, mert, zeynep,
     emre, selin, can.

İnsana devredildi (çıkış kodu 3)
{
  "status": "needs_human",
  "failed_step": "decide",
  "reason": "validation_failed",
  "violations": [
    "suggested_assignee: 'Ayşe Kaya' ekip listesinde yok. Geçerli kullanıcı adları: ayse, mert, zeynep, emre, selin, can."
  ],
  "safe_message": "Rapor otomatik önceliklendirilemedi; bir ekip liderinin bakması gerekiyor.",
  "retryable": true
}

1 çağrı, toplam $0,00049
```

**Kontrol noktası (navigatör):** Haiku ve Sonnet denemelerinin maliyetini karşılaştırın: yedek model bir denemede kaç Haiku denemesine bedel? Sonra varsayılan ayarlarla (`--max-retries 2`) bir adımın en kötü durumdaki çağrı sayısını ve maliyetini hesaplayın. **Kontrol noktası (sürücü):** İkinci komuttan sonra `echo $?` ile çıkış kodunun 3 olduğunu doğrulayın ve sözleşmedeki `retryable` değerinin neden `true` olduğunu açıklayın. Sonra ilk komutu `--max-retries 1` ile çalıştırın: yedek modele sıra gelmeden kaç hata açığa çıkıyor, yedek model bu kez geçebiliyor mu? Son olarak `--model sonnet-5-5` ile çalıştırın: birincil ve yedek aynı model olduğunda yedeğe geçiş olmamalı.

**Yaygın hatalar:**

- Yedek model hiç devreye girmiyorsa `step_models` yalnızca birincil modeli döndürüyordur; `--no-fallback` değerini ve `pricing.yaml > roller > yedek` anahtarını kontrol edin.
- Yedek model ilk hatayı tekrarlıyorsa konuşmayı ona baştan başlatıyorsunuzdur; dış döngü aynı `messages` listesiyle devam etmeli.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_5.py`](cozum/adim_5.py) ile aynı işi yapıyor olmalı.

<a id="adim-6"></a>

## Adım 6 — İki adımlı zincir

**Sürücü:** Partner B · **Navigatör:** Partner A

**Ne yapacaksınız:** Kararı iki adıma böleceksiniz. Adım A (`extract`) ham rapordan yalnızca olguları çıkaracak: belirti, kapsam, ortam, yeniden üretme adımları, risk işaretleri, anılan kişiler ve iş kimlikleri. Adım B (`decide`) ham raporu hiç görmeden, yalnızca bu olgulara bakarak karar verecek. Her adım kendi kapısından geçecek; sonuç sonuclar/ klasörüne bir kayıt olarak yazılacak.

**Neden:** Ders 2.5 §1 tek prompt'un sınırını anlattı: farklı türde iki iş (metni yapılandırmak ve karar vermek) aynı çağrıda birbirinin kalitesini düşürür, hatanın hangi işte olduğu da görünmez. §2 zincirin dört parçasını tanımladı: step üretir, gate doğrular, policy karar verir, orchestrator sırayı yönetir. Kodunuzda bunların karşılığı `extract_facts` ile `decide` (step), `parse_reply` ve validator'lar (gate), `run_step` içindeki deneme ve yedek mantığı (policy) ve `triage_report` (orchestrator). §2.1'in kuralı da burada uygulanıyor: adımlar arasında konuşma geçmişi değil, doğrulanmış ara artifact taşınır. Raporlarınız bir müşteri e-postası, bir İngilizce ortak mesajı, tek satırlık bir şikâyet; Adım A hepsini aynı yapıya çevirir, Adım B'nin prompt'u ve kuralları da tek bir girdi biçimiyle çalışır. İki adımın kapısı farklıdır: olgularda iş kuralı yoktur, yalnızca şema doğrulanır.

Dosyanın başında `import textwrap` satırının altına `from datetime import datetime` ekleyin. `DEFAULT_TEAM_PATH` tanımının altına sonuç klasörünü ekleyin:

```python
DEFAULT_RESULTS_DIR = PROJECT_DIR / "sonuclar"
```

`Triage` sınıfının üstüne olguların modelini ekleyin, `SCHEMAS` tanımını da iki şemayı gösterecek şekilde değiştirin:

```python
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


# schema komutunun gösterdiği şemalar, zincirdeki sırasıyla.
SCHEMAS = [("Adım A — olgular", Facts), ("Adım B — karar", Triage)]
```

`TRIAGE_SYSTEM` tanımının üstüne Adım A'nın system prompt'unu, `REPORT_REQUEST` tanımının altına Adım B'nin user mesajını ekleyin:

```python
# Adım A: olgu çıkarma. Model karar vermez, yalnızca raporda yazanı yapılandırır.
EXTRACT_SYSTEM = """Sen Kuzey Lojistik'in kargo platformuna gelen hata raporlarını okuyan bir destek analistisin. \
Görevin, <rapor> etiketleri arasındaki serbest metinden yalnızca raporda yazan olguları çıkarmak; öncelik, \
bileşen ya da sorumlu kararı vermek senin işin değil. Raporda olmayan bilgiyi ekleme; yazmayan alanlar için \
'belirtilmemiş' ya da boş liste kullan. Rapor İngilizce olsa da olguları Türkçe yaz; kişi adlarını ve iş \
kimliklerini raporda yazıldığı gibi bırak. Yanıtın, API'de tanımlı JSON şemasına uyar."""

# Adım B'nin user mesajı: yalnızca Adım A'nın doğrulanmış olguları gider (Ders 2.5 §2.1).
FACTS_REQUEST = """<olgular>
{facts}
</olgular>"""
```

`failure` fonksiyonunun altına `Zincir` başlıklı yeni bir bölüm açın:

```python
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
```

`STATUS_LABELS` tanımının altına adım başlıklarını; `print_attempts` fonksiyonunun altına olguları basan fonksiyonu ekleyin:

```python
# Gate logundaki adım anahtarları ve ekrandaki başlıkları, zincirdeki sırasıyla.
STEP_TITLES = {"extract": "Adım A — olgu çıkarma", "decide": "Adım B — karar"}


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
```

`print_total` fonksiyonunun altına kaydı basan fonksiyonu ve `Kayıt` başlıklı yeni bir bölümü ekleyin:

```python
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


def shown(path: Path) -> str:
    """Yolu proje klasörüne göre, ters bölü kullanmadan yazar."""
    return (path.relative_to(PROJECT_DIR) if path.is_relative_to(PROJECT_DIR) else path).as_posix()
```

`cmd_triage` fonksiyonunu şu hâliyle değiştirin; zinciri `triage_report` yönetir, komut yalnızca kaydı kurar, basar ve yazar:

```python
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
```

`build_parser` içinde `add_run_options(p_triage)` satırının altına sonuç dosyası seçeneğini ekleyin:

```python
    p_triage.add_argument("--out", help="Sonuç dosyası (varsayılan: sonuclar/<rapor adı>.json)")
```

`decide` fonksiyonunda user mesajının nasıl kurulduğuna bakın: `facts.model_dump_json(indent=2)` doğrulanmış olgu nesnesini JSON'a çevirir. Ham rapor bu fonksiyona hiç gelmez; `triage_report` onu yalnızca `extract_facts`'e verir.

**Çalıştırın:**

```bash
python calisma/triage.py triage raporlar/05_webhook_tekrar.md
```

**Beklenen çıktı:** İki gate logu (`Adım A — olgu çıkarma` ve `Adım B — karar`), aralarında `Olgular` kartı, en altta karar ya da devir sözleşmesi, toplam ve `Kaydedildi: sonuclar/05_webhook_tekrar.json` satırı. Bu raporda İngilizce bir alıntı ve kapanmış bir iş kimliği var; olguların Türkçe çıktığını ve iş kimliğinin `Anılanlar` satırında göründüğünü kontrol edin.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/triage.py triage raporlar/05_webhook_tekrar.md
Rapor: raporlar/05_webhook_tekrar.md

Adım A — olgu çıkarma
  1. deneme  geçti       haiku-5-5  |  girdi 1.829, çıktı 336 token  |  $0,00035

Olgular
  Başlık     : Kumsal Market'e teslim webhook'u dakikada iki-üç kez tekrarlanıyor
  Belirti    : Aynı kargo için 'delivered' webhook'u bir dakika içinde iki ya da üç kez geliyor; ortağın
  sistemi her webhook için yeni fatura oluşturuyor ve bazı müşterilere mükerrer fatura gitti. Örnek takip
  numaraları KZ4471902 ve KZ4471977.
  Kapsam     : Pazaryeri ortağı Kumsal Market; bazı müşterilere mükerrer fatura gitmiş. Etkilenen diğer kargo
  sayısı belirtilmemiş.
  Ortam      : Pazaryeri webhook entegrasyonu; belirtilmemiş.
  Adımlar    : 0 adım
  Risk       : para ya da veri evet, güvenlik hayır
  Anılanlar  : BUG-0981
  Aciliyet   : yok

Adım B — karar
  1. deneme  REDDEDİLDİ  haiku-5-5  |  girdi 2.541, çıktı 410 token  |  $0,00046
     - suggested_assignee: Ayşe Kaya (ayse) 15 Aralık'a kadar yıllık izinde. Bu bileşenin (bildirim ve
     webhook) şu an atanabilir sahipleri: selin.
  2. deneme  geçti       haiku-5-5  |  girdi 3.111, çıktı 426 token  |  $0,00052

Karar
  Özet       : Teslim webhook'u aynı durum değişikliğini tekrar gönderiyor; ortak sistem mükerrer fatura oluşturuyor.
  Etki       : veri ya da para kaybı (data_loss)
  Öncelik    : P0
  Bileşen    : bildirim ve webhook (notifications)
  Efor       : M  |  bölünmeli: hayır
  Sorumlu    : selin
  Kopya      : —
  Gerekçe    : Olgu, BUG-1047 ile aynı kök sorunu (teslim webhook'unun aynı durum değişikliğini birden fazla
  kez göndermesi) tarif ediyor; BUG-0981 ise açık işler listesinde yok, bu yüzden duplicate_of null bırakıldı.
  Para ve veri riski mevcut (mükerrer fatura), bu nedenle politika gereği P0. Etki veri/para kaybı
  kategorisinde. Bileşen notifications. Düzeltme, webhook gönderim ve tekrar mekanizmasının incelenmesini
  gerektiriyor; kapsam tam bilinmediği için orta-büyük bir efor ve bölünme gerekmiyor. Ayşe Kaya yıllık izinde
  olduğu için bileşenin atanabilir sahibi Selin Öztürk seçildi.

3 çağrı, toplam $0,0013
Kaydedildi: sonuclar/05_webhook_tekrar.json
```

Bu çıktıda iki şeye dikkat edin; ikisi de bu adımın kontrol noktalarının konusu. Birincisi Adım A raporun son cümlesini kaybetti: ortak tekrarları kendi tarafında ayıkladığı için şu an yeni mükerrer fatura oluşmuyor. Olgularda bu bilgi yok, para riski `evet` olarak işaretlendi ve Adım B'nin bu bilgiyi görmesinin bir yolu kalmadı; karar `data_loss` ve P0 oldu. İkincisi kararın gerekçesi sorunun açık işlerdeki BUG-1047 ile aynı olduğunu söylüyor, ama `duplicate_of` alanı `null`. Kural yalnızca "kimlik listede olmalı" diyebilir, "gerekçen aynı diyorsa alanı doldur" diyemez: gerekçe ile alan arasındaki tutarsızlık şemanın ve kuralların görüş alanının dışında (Ders 2.3 §4.5).

**Kontrol noktası (navigatör):** `sonuclar/05_webhook_tekrar.json` dosyasını açın. `denemeler` listesinde her kaydın `adim` alanı var mı? Olguları raporla cümle cümle karşılaştırın: Adım A raporda olmayan bir şey ekledi mi, raporda olan bir şeyi kaçırdı mı? Kaçırdığı bir bilgiyi Adım B'nin artık hiçbir zaman göremeyeceğini not edin; zincirin bedeli bu. `Facts` şemasına hangi alan eklense (ör. "geçici çözüm ya da hafifletici durum") bu bilgi kaybolmazdı? **Kontrol noktası (sürücü):** `python calisma/triage.py schema` çıktısında iki şemanın da göründüğünü kontrol edin. Sonra `raporlar/08_tracking_timezone.md` raporunu çalıştırın: İngilizce rapordan çıkan olgular Türkçe mi, karar Adım B'nin kurallarından geçti mi?

**Yaygın hatalar:**

- `AttributeError: 'dict' object has no attribute 'model_dump_json'` hatası, `decide` fonksiyonuna `Facts` nesnesi yerine onun sözlük hâlini verdiğinizi gösterir; `triage_report` içinde `found["value"]` kullanın.
- Adım B'nin user mesajında ham rapor görünüyorsa `decide` içinde `REPORT_REQUEST` yerine `FACTS_REQUEST` kullanın.

**Bitirdiğinizde:** Dosyanız [`cozum/adim_6.py`](cozum/adim_6.py) ile aynı işi yapıyor olmalı.

<a id="adim-7"></a>

## Adım 7 — Toplu çalıştırma, metrikler ve rol takası

**Önce birlikte kodlayın, sonra roller:** Partner A kural sahibi, Partner B pipeline sahibi; ardından takas.

**Ne yapacaksınız:** `batch` komutu bir klasördeki tüm raporları zincirden geçirip kayıtları JSON Lines dosyasına yazacak. `report` komutu bu kayıtlardan metrik çıkaracak: adım başına ilk denemede geçme oranı, ortalama deneme, yedek model kullanımı, hata veren alanlar, maliyet ve yeniden denemelerin payı. `--labels` verilirse kararlar beklenen kararlarla alan alan karşılaştırılacak. Sonra roller ayrışacak: biriniz kuralları zorlayan yeni raporlar ve etiketler yazacak, diğeriniz onları çalıştırıp hangi kuralın neden tetiklendiğini tahmin edecek.

**Neden:** Ders 2.5 §4.2 gate loglarını "chain'in ilk ve en ucuz eval metriği" olarak tanımladı; Ders 2.4 §5.3 de retry oranının bir prompt kalitesi göstergesi olduğunu söyledi: başarısızlık oranı yüksekse sorun retry sayısında değil, prompt'ta ya da şemadadır. `report` komutu bu iki fikri sayıya çeviriyor. Etiket dosyası Ders 2.6'daki golden inputs setidir: elle seçilmiş, her çalıştırmada aynı kalan sekiz örnek; Ders 2.7 bunu metrikleriyle yönetilen bir golden dataset'e büyütür. Retry oranı kuralların ne kadar zorlandığını, etiket uyumu kararların ne kadar doğru olduğunu ölçer. İkisi farklı şeylerdir; bütün kurallardan geçen bir karar yine de yanlış öncelikte olabilir.

Dosyanın başında `import textwrap` satırının altına `from collections import Counter` ekleyin. `read_report` fonksiyonunun altına iki okuyucu ekleyin:

```python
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
```

`triage_report` fonksiyonunun altına `Metrikler` başlıklı yeni bir bölüm açın:

```python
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
```

`fmt_usd` fonksiyonunun altına yüzde biçimini; `print_record` fonksiyonunun altına üç tablo fonksiyonunu; `save_record` fonksiyonunun altına JSON Lines yazıcısını ekleyin:

```python
def fmt_pct(ratio: float) -> str:
    return f"%{round(ratio * 100)}"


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


def save_records(path: Path, records: list[dict]) -> None:
    """Kayıtları JSON Lines olarak yazar: her satır bir rapor."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
```

`cmd_triage` fonksiyonunun altına iki komutu ekleyin:

```python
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
```

`build_parser` içinde `return parser` satırının üstüne, birer boş satırla ayırarak iki komutun tanımını ekleyin. `batch` aynı ortak seçenekleri `add_run_options` ile alır:

```python
    p_batch = sub.add_parser("batch", help="Bir klasördeki tüm raporları önceliklendir (ücretli)")
    p_batch.add_argument("folder", help="Raporların bulunduğu klasör (.md dosyaları)")
    add_run_options(p_batch)
    p_batch.add_argument("--out", help="Sonuç dosyası, JSON Lines (varsayılan: sonuclar/batch.jsonl)")

    p_report = sub.add_parser("report", help="batch sonuçlarından deneme, ihlal, maliyet ve etiket uyumu raporu (çağrı yapmaz)")
    p_report.add_argument("results", help="batch komutunun yazdığı JSON Lines dosyası")
    p_report.add_argument("--labels", help="Beklenen kararlar (ör. etiketler.yaml); verilirse alan bazında uyum hesaplanır")
```

Son olarak `main` fonksiyonunu şu hâliyle değiştirin; `report` çağrı yapmayan komutlara, `batch` ücretli komutlara eklendi:

```python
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
```

`summarize` fonksiyonundaki `retry_payi` hesabına bakın: ikinci ve sonraki denemelerin maliyeti toplamın ne kadarı? Bu sayı, kurallarınızın ve prompt'unuzun bir arada ne kadar "sürtünme" ürettiğinin parasal karşılığıdır.

**Çalıştırın:**

```bash
python calisma/triage.py batch raporlar
python calisma/triage.py report sonuclar/batch.jsonl --labels etiketler.yaml
```

**Beklenen çıktı:** `batch` her rapor için bir satır basar: durum, öncelik, bileşen, sorumlu, kopya ve iki adımın deneme sayıları (`3+1`, yedek modelin devreye girdiğini gösterir). `report` önce adım tablosunu, sonra hata veren alanları, maliyet satırını ve etiket uyumunu basar.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/triage.py batch raporlar
Rapor                    Durum  Öncelik  Bileşen        Sorumlu  Kopya     A  B  Maliyet
-----------------------  -----  -------  -------------  -------  --------  -  -  --------
01_iptal_hatasi.md       tamam  P1       shipment_api   can      —         1  3  $0,0026
02_android_cokme.md      tamam  P0       mobile_app     zeynep   —         1  2  $0,0015
03_cift_iade.md          tamam  P0       payments       can      —         1  3  $0,0020
04_logo_acil.md          tamam  P3       web_panel      emre     —         1  1  $0,00079
05_webhook_tekrar.md     tamam  P0       notifications  selin    BUG-1047  1  3  $0,0022
06_toplu_yukleme.md      tamam  P2       web_panel      selin    —         1  1  $0,0010
07_bildirim_bazen.md     tamam  P2       notifications  selin    —         1  3  $0,0018
08_tracking_timezone.md  tamam  P2       shipment_api   can      —         1  2  $0,0015

A ve B: adım başına deneme sayısı. 3+1, birincil modelin üç denemesinden sonra yedek modelin bir kez denediğini gösterir.
26 çağrı, toplam $0,013
Kaydedildi: sonuclar/batch.jsonl
```

```text
$ python calisma/triage.py report sonuclar/batch.jsonl --labels etiketler.yaml
8 rapor: 8 tamam, 0 insana devredildi

Adım                   Çalıştı  İlk denemede geçti  Ort. deneme  Yedek model
---------------------  -------  ------------------  -----------  -----------
Adım A — olgu çıkarma  8        8 (%100)            1,0          0
Adım B — karar         8        2 (%25)             2,2          0

Reddedilen denemelerde hata veren alanlar:
  suggested_assignee   9
  summary              3

Çağrı: 26  |  Toplam: $0,013  |  Yeniden denemelerin payı: %46

Etiketlerle uyum (etiketler.yaml)
Alan                Uyum
------------------  ----------
impact              7/8 (%88)
priority            7/8 (%88)
component           7/8 (%88)
suggested_assignee  7/8 (%88)
duplicate_of        8/8 (%100)

Uyuşmayanlar:
  05_webhook_tekrar.md  impact: data_loss (beklenen: degraded)
  05_webhook_tekrar.md  priority: P0 (beklenen: P1 | P2)
  08_tracking_timezone.md  component: shipment_api (beklenen: web_panel)
  08_tracking_timezone.md  suggested_assignee: can (beklenen: emre | selin)
```

Referans ölçümün hikâyesi şu. Sekiz raporun hepsi karara ulaştı ve yedek modele hiç gerek kalmadı, ama karar adımında yalnızca iki rapor ilk denemede geçti; yeniden denemeler toplam maliyetin neredeyse yarısı. Ders 2.4 §5.3'ün eşiği %30–40 başarısızlıktı; burada ilk denemelerin dörtte üçü reddedildi. Hata veren alanlara bakınca neden belli oluyor: `suggested_assignee` hatalarının bir kısmı gerçek kural ihlali (izin, dolu kapasite), ama neredeyse yarısı biçim hatası: model kullanıcı adı yerine ad soyad yazıyor. Bu bir model sorunu değil, prompt sorunu; ekip özetindeki `ayse: Ayşe Kaya` satırı iki adayı yan yana koyuyor. `summary` hataları da şemanın API'de uygulanmayan kısıtından geliyor: özet 120 karakteri aşıyor. Etiket uyumunda ise farklı bir tür hata var: 05 numaralı raporda Adım 6'da gördüğünüz bilgi kaybı P0 kararına dönüştü, 08 numaralı raporda da bileşen sınırı (herkese açık takip sayfası API'nin mi, panelin mi?) tartışmalı. Kurallardan geçen bir karar yine de yanlış olabilir.

### Rol takası

Kod bittiğinde roller ayrışır. Her tur yaklaşık 30 dakika sürer; sonra yer değiştirirsiniz.

**Kural sahibi** `raporlar_ekip/` adında bir klasör açar ve içine kuralları zorlayacak iki ya da üç rapor yazar: raporu yazanın kapasitesi dolu birini önerdiği bir ödeme hatası, "P0!" diye başlayan görsel bir sorun, kapanmış bir işe atıf yapan bir tekrar. İsterse `ekip.yaml` dosyasının bir kopyasını (`ekip_tur1.yaml`) düzenler; örneğin bir bileşenin bütün sahiplerini izne çıkarır. Her rapor için beklenen kararı `etiketler_ekip.yaml` dosyasına yazar ve hangi kuralı tetiklemeyi beklediğini bir kâğıda not eder.

**Pipeline sahibi** raporları açmadan çalıştırır:

```bash
python calisma/triage.py --team ekip_tur1.yaml batch raporlar_ekip --out sonuclar/tur1.jsonl
python calisma/triage.py report sonuclar/tur1.jsonl --labels etiketler_ekip.yaml
```

Sonra yalnızca gate loguna ve `report` çıktısına bakarak her raporda hangi kuralın tetiklendiğini ve neden tetiklendiğini tahmin eder. Kural sahibi notlarını açar; tahminler karşılaştırılır. Bir rapor insana devredildiyse bunun doğru davranış olup olmadığını birlikte tartışın.

**Kontrol noktası (rol takasından önce, birlikte):** `report` çıktısındaki `suggested_assignee` hatalarının kaçının biçim (ad soyad), kaçının kural (izin, kapasite) hatası olduğunu `sonuclar/batch.jsonl` içindeki `hatalar` alanlarından sayın. Sonra tek bir değişiklik yapın: `Triage` şemasında `suggested_assignee` alanının açıklamasına "yalnızca kullanıcı adı (ör. can); ad soyad yazma" ekleyin ve `batch` ile `report` komutlarını yeniden çalıştırın. İlk denemede geçme oranı, yeniden denemelerin payı ve etiket uyumu nasıl değişti? Bu, Ders 2.6'daki baseline ve tek değişkenli iterasyonun ta kendisi; değişikliği tutup tutmayacağınıza sayılara bakarak karar verin.

**Kontrol noktası (kural sahibi):** Yazdığınız raporlardan en az biri ilk denemede reddedildi mi? Hiçbiri reddedilmediyse modeli zorlayan şey raporda değil kuraldaydı; bir raporu değiştirip tekrar deneyin. **Kontrol noktası (pipeline sahibi):** `report` çıktısındaki hata veren alanlar tablosu, kural sahibinin notlarıyla örtüşüyor mu? Örtüşmeyen bir satır varsa ilgili kaydı `sonuclar/tur1.jsonl` içinde bulun ve `hatalar` alanını okuyun.

**Yaygın hatalar:**

- `Hata: raporlar_ekip: .md uzantılı rapor yok.` mesajı, raporları `.txt` olarak kaydettiğinizi gösterir; `batch` yalnızca `.md` dosyalarını okur.
- Etiket uyumunda `karar yok` görüyorsanız o rapor insana devredilmiştir; kaydın `hata` alanını okuyun.
- `Hata: etiketler_ekip.yaml: ... bilinmeyen alan` mesajı, etiket dosyasında `LABEL_FIELDS` dışında bir alan kullandığınızı gösterir.

**Bitirdiğinizde:** Dosyanız tam çözüm olan [`cozum/triage.py`](cozum/triage.py) ile aynı işi yapıyor olmalı.

<a id="takildiginda"></a>

## Takıldığında

- **Ara sürümle karşılaştırın.** Her adımın sonunda dosyanın ulaşması gereken hâl `cozum/adim_N.py` dosyasında. Farkı görmek için: `diff calisma/triage.py cozum/adim_4.py` (Windows: `fc calisma\triage.py cozum\adim_4.py`)
- **Ara sürümden devam edin.** Dosyanız bozulduysa o adımın ara sürümünü kopyalayıp oradan ilerleyebilirsiniz: `cp cozum/adim_4.py calisma/triage.py`
- **Satırın nedenini okuyun.** [`kod-rehberi-yan-yana.html`](kod-rehberi-yan-yana.html) tam çözümün her parçasının karşısında açıklamasını gösterir; [`kod-rehberi.html`](kod-rehberi.html) `triage`, `batch` ve `report` komutlarının kodda hangi fonksiyonlardan geçtiğini adım adım izletir ve iş kurallarını tarayıcıda denemenizi sağlar.
- **Parametreleri hatırlayın.** [`demo.html`](demo.html) sayfasının "Parametreler" sekmesi tüm komutları ve seçenekleri örnekleriyle açıklar; aynı listeyi `python calisma/triage.py triage --help` ile terminalde de görebilirsiniz.
- **Çağrı yapmadan deneyin.** `sonuclar/batch.jsonl` dosyası repoda gerçek bir ölçümle gelir; `report` komutunu API anahtarı olmadan bu dosyayla deneyebilirsiniz. `schema` komutu da hiç çağrı yapmaz.

Projeyi bitirdiğinizde platformdaki proje sayfasının "Kontrol noktaları" listesini birlikte gözden geçirin; listedeki her madde projenin bir isterine karşılık gelir.
