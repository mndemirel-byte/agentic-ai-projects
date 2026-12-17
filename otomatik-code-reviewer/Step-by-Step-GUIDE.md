# Otomatik code reviewer: adım adım rehber

Bu rehber, projeyi yedi adımda sıfırdan yazman için hazırlandı. Kodun tamamını `calisma/reviewer.py` dosyasında, her adımda bir öncekinin üzerine ekleyerek büyüteceksin. Projenin amacı, isterleri ve pratik edeceğin kavramlar platformdaki proje sayfasında; bu rehber yalnızca "nasıl" sorusuna odaklanıyor.

Her adım aynı yapıyı izler: **ne yapacaksın**, **neden** (ilgili dersle bağlantısı), eklenecek ya da değiştirilecek **kod**, **çalıştırma** komutu, **beklenen çıktı**, **kontrol noktası** ve varsa **yaygın hatalar**. Bir adımın kontrol noktasını geçmeden bir sonrakine geçme.

## İçindekiler

- [Başlamadan önce](#baslamadan-once)
- [Adım 1 — İlk inceleme çağrısı](#adim-1)
- [Adım 2 — Beş katmanlı system prompt](#adim-2)
- [Adım 3 — Şemaya bağlı çıktı](#adim-3)
- [Adım 4 — Diff ayrıştırma ve iş kuralı kapısı](#adim-4)
- [Adım 5 — Few-shot örnekleri](#adim-5)
- [Adım 6 — PR yorumu ve kalite kapısı](#adim-6)
- [Adım 7 — Tutarlılık ölçümü](#adim-7)
- [Takıldığında](#takildiginda)

<a id="baslamadan-once"></a>

## Başlamadan önce

Kurulumu [README.md](README.md) dosyasındaki "Hızlı başlangıç" bölümüne göre yaptığından emin ol: sanal ortam etkin, bağımlılıklar kurulu ve `ANTHROPIC_API_KEY` tanımlı olmalı. Şu komut `Kurulum tamam` yazdırmalı:

```bash
python -c "import anthropic, yaml; print('Kurulum tamam')"
```

Tüm komutları proje klasöründe (`otomatik-code-reviewer`) çalıştır. Bitmiş aracın neye benzediğini görmek için başlamadan önce platformdaki proje sayfasının başındaki demoyu ya da bu klasördeki [`demo.html`](demo.html) dosyasını açabilirsin.

Kod yazmadan önce üç girdiye göz at. `diffler/` klasöründe kurgusal "Kuzey Lojistik kargo API'si" için hazırlanmış üç pull request var: SQL injection içeren bir arama fonksiyonu (`01_sql_injection.diff`), testleriyle gelen temiz bir değişiklik (`02_temiz.diff`) ve iki dosyada birkaç sorun barındıran karışık bir PR (`03_karisik.diff`). `standartlar.md` ekibin inceleme kurallarıdır. `ornekler/` klasörü Adım 5'te kullanacağın few-shot örneklerini içerir.

Diff'leri `git diff` çıktısı biçiminde okuyacaksın. Bir hunk başlığı olan `@@ -10,3 +11,16 @@`, eski dosyada 10. satırdan başlayan 3 satırın yeni dosyada 11. satırdan başlayan 16 satıra dönüştüğünü söyler. Altındaki satırlar `+` (eklendi), `-` (silindi) ya da boşluk (değişmedi, bağlam) ile başlar.

> [!WARNING]
> `review` komutunun her çalıştırması gerçek bir API çağrısı yapar ve ücretlendirilir. Sonnet 5.5 ile bir inceleme birkaç sent tutar; `consistency` komutu `--repeat` kadar çağrı yapar, bu yüzden rehber onu ucuz modelle (Haiku 5.5) çalıştırır. Rehberin tamamı bir doların çok altında kalır. `prompt` ve `report` komutları çağrı yapmaz.

<a id="adim-1"></a>

## Adım 1 — İlk inceleme çağrısı

**Ne yapacaksın:** Bir diff dosyasını okuyup Claude'a inceleten ve yanıtı, token sayılarını ve maliyeti basan en küçük çalışan aracı yazacaksın. Bu adımda system prompt yok: model yalnızca diff'i ve tek cümlelik bir talimatı görüyor.

**Neden:** Ders 1.4'te bir API çağrısının anatomisini (`model`, `max_tokens`, `messages`; yanıtta `usage` ve `stop_reason`) ve §6.2'de maliyet hesabını gördün. Ders 2.1 §1'de system prompt'u olmayan bir modelin "en olası devamı" ürettiğini okudun. Bu adım o başlangıç noktasını ölçüyor: sonraki her adımda çıktının neden ve nasıl değiştiğini bu ilk sonuçla karşılaştıracaksın. Program en baştan `argparse` ile alt komut (`review`) alacak şekilde kuruluyor; Adım 2'de `prompt`, Adım 6'da `report` komutunu eklerken yapıyı değiştirmeyeceksin. İnceleme bütün olarak işleneceği için çağrı streaming değil (Ders 1.4 §4.4).

Önce `pricing.yaml` dosyasını aç. Aşama 1 projelerinden tanıdık bir yapı: her modelin anahtarı, API kimliği ve fiyatları. İki alan bu projeye özgü. `varsayilan_model`, `--model` verilmediğinde incelemeyi yapacak modeli seçer. `cagri_ayarlari` ise modele özgü ek istek parametrelerini tutar: Sonnet 5.5 için ön düşünmeyi kapatan `between_tools` ayarı. Düşünme token'ları ekranda görünmez ama çıktı olarak faturalanır; ayar API'ye göre değiştiği için koda değil veri dosyasına yazılır.

`calisma/reviewer.py` adında bir dosya oluştur ve içine şunu yaz:

```python
"""Otomatik code reviewer — Adım 1: ilk inceleme çağrısı.

review komutu bir git diff'ini okur, Claude'a inceletir ve serbest metin yanıtı token sayıları ve
maliyetiyle birlikte gösterir.

Kullanım:
    python calisma/reviewer.py review diffler/01_sql_injection.diff
    git diff | python calisma/reviewer.py review -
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

REQUIRED_MODEL_FIELDS = ("key", "name", "id", "input_per_mtok", "output_per_mtok")

# Tek inceleme çağrısının çıktı sınırı. Bulgu listesi uzun olabilir; sınırda kesilen JSON şemaya uymaz.
MAX_TOKENS = 4000


# ---------------------------------------------------------------------------
# Prompt'lar
# ---------------------------------------------------------------------------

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

def cmd_review(args, client, pricing: dict) -> int:
    model = select_model(pricing, args.model)
    diff_text = read_diff(args.diff)
    result = call_model(client, model, None, REVIEW_REQUEST.replace("{diff}", diff_text), MAX_TOKENS)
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
    sub = parser.add_subparsers(dest="command", required=True)

    p_review = sub.add_parser("review", help="Diff'i Claude'a inceletir (ücretli)")
    p_review.add_argument("diff", help="Unified diff dosyası (git diff çıktısı); '-' verilirse standart girdiden okunur")
    p_review.add_argument("--model", help="Model anahtarı (varsayılan: pricing.yaml > varsayilan_model)")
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
```

Kodda dikkat etmen gereken üç nokta var. `read_diff`, yol yerine `-` verilirse diff'i standart girdiden okur; girdi bayt olarak okunup UTF-8 çözülür, böylece Windows terminalinin kodlaması Türkçe karakterleri bozmaz. `call_model`, modelin `cagri_ayarlari` sözlüğünü içeriğine bakmadan isteğe ekler; API bir gün başka bir parametre isterse yalnızca YAML değişir. `main` fonksiyonundaki `client=None` parametresi testlerin sahte bir istemci vermesine izin verir; gerçek kullanımda bu değer boş gelir ve gerçek istemci kurulur.

**Çalıştır:**

```bash
python calisma/reviewer.py review diffler/01_sql_injection.diff
```

İstersen aynı diff'i standart girdiden de verebilirsin: `cat diffler/01_sql_injection.diff | python calisma/reviewer.py review -` (Windows PowerShell'de `Get-Content diffler/01_sql_injection.diff -Raw | python calisma/reviewer.py review -`).

**Beklenen çıktı:** Modelin serbest metinle yazdığı bir inceleme ve en altta model, token sayıları ve maliyeti taşıyan tek bir satır. İncelemenin biçimi tamamen modele kalmış: aşağıdaki ölçümde model Markdown başlıkları, renkli simgeler, kod blokları ve bir "Sonuç" bölümü kullandı. Senin çalıştırmanda biçim, uzunluk ve başlıklar farklı olacak; tam da bu yüzden.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

````text
$ python calisma/reviewer.py review diffler/01_sql_injection.diff
# Pull Request İncelemesi: `alici_adi_ile_ara`

## 🔴 Kritik: SQL Injection açığı

Yeni fonksiyonda sorgu f-string ile oluşturuluyor ve kullanıcı girdisi (`alici_adi`) doğrudan SQL'e gömülüyor. Aynı dosyadaki `takip_no_ile_bul` fonksiyonu parametreli sorgu kullanırken (`%s` + tuple) bu fonksiyonda tutarlılık bozulmuş.

**Örnek saldırı:**
```python
alici_adi_ile_ara("%' OR musteri_id <> 0 --")
```
Bu girdi `musteri_id = ...` filtresini devre dışı bırakır ve başka müşterilerin gönderilerini döndürür. Ayrıca `UNION SELECT` ile veritabanındaki diğer tablolara (kullanıcılar, şifre özetleri vb.) erişim, hatta yığılmış sorgularla veri değiştirme/silme de mümkün olabilir. Bu bir **yetki aşımı + veri sızıntısı** riskidir.

**Düzeltme:** Tüm değerleri parametre olarak geçirin:

```python
def alici_adi_ile_ara(alici_adi: str, sayfa: int = 1) -> list[dict]:
    """Oturumdaki müşterinin gönderilerini alıcı adına göre arar."""
    musteri_id = oturum_musteri_id()
    sayfa = max(1, sayfa)
    sorgu = """
        SELECT takip_no, alici_adi, durum
        FROM gonderiler
        WHERE musteri_id = %s AND alici_adi ILIKE %s
        ORDER BY olusturma_tarihi DESC
        LIMIT %s OFFSET %s
    """
    parametreler = (
        musteri_id,
        f"%{alici_adi}%",
        SAYFA_BOYUTU,
        (sayfa - 1) * SAYFA_BOYUTU,
    )
    with baglanti_al() as db:
        satirlar = db.execute(sorgu, parametreler).fetchall()
    return [dict(s) for s in satirlar]
```

`musteri_id`, `LIMIT` ve `OFFSET` değerleri de parametreleştirilmeli. Şu an `musteri_id` oturumdan geliyor olsa da, savunma derinliği açısından ve ileride kaynağı değişirse risk oluşmaması için bunları da bind etmek en doğrusu.

## 🟡 Orta öncelikli noktalar

**1. LIKE joker karakterleri kaçırılmıyor.** Parametreli sorguya geçseniz bile kullanıcı `%` veya `_` girerek beklenmedik eşleşmeler üretebilir (örn. sadece `%` girmek tüm kayıtları listeler). Bu güvenlik açığı değil ama davranış sürprizi. İsterseniz kaçırın:

```python
kacirilmis = alici_adi.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
```

**2. `sayfa` doğrulaması yok.** `sayfa=0` veya negatif değer negatif `OFFSET` üretir ve PostgreSQL'de hata verir. Yukarıdaki `max(1, sayfa)` bunu çözer.

**3. Sayfalama için sabit bir sıralama garantisi yok.** `olusturma_tarihi` aynı olan kayıtlarda sayfalar arası tekrar/atlama olabilir. İkincil sıralama anahtarı ekleyin: `ORDER BY olusturma_tarihi DESC, takip_no`.

## 🟢 Küçük öneriler

- **Boş/aşırı uzun girdi:** `alici_adi` boşsa tüm gönderiler dönüyor; bu istenen davranış mı netleştirin. Uzunluk için makul bir üst sınır da düşünülebilir.
- **Performans:** `ILIKE '%...%'` baştaki joker nedeniyle indeks kullanamaz. Veri büyürse `pg_trgm` + GIN indeksi değerlendirilebilir.
- **Testler:** PR'da test yok. En azından şunlar eklenmeli: (a) başka müşterinin gönderisinin dönmediği, (b) `'` ve `%` içeren girdilerin güvenli işlendiği, (c) sayfalama sınır durumları.

## Sonuç

**Merge edilmemeli (Request changes).** SQL injection düzeltilmeden bu kod production'a çıkmamalı. Parametreli sorguya geçiş küçük bir değişiklik; sonrasında diğer noktalar hızlıca ele alınabilir. Ayrıca kod tabanında benzer f-string ile SQL kurulan başka yerler olup olmadığını taramanızı (`grep -rn 'execute(f"\|SELECT.*{' .`) öneririm.

Claude Sonnet 5.5  |  girdi 658 token, çıktı 1.756 token  |  $0,019
````

**Kontrol noktası:** Maliyet satırındaki tutarı elle hesapla: `(girdi × 2 + çıktı × 10) / 1.000.000` dolar (Sonnet 5.5 fiyatları, `pricing.yaml`). Ardından şu soruyu cevapla: bu çıktıyı bir PR botunun okuyup "kritik bulgu var mı?" sorusuna cevap vermesi gerekseydi, hangi satırı ararsın? Komutu bir kez daha çalıştırırsan aynı satırı aynı yerde bulur musun?

**Yaygın hatalar:**

- `Hata: ANTHROPIC_API_KEY ortam değişkeni tanımlı değil.` mesajı, anahtarı tanımladığın terminalden farklı bir terminalde çalıştığını gösterir. Anahtarı bu terminalde yeniden tanımla.
- `Hata: ...: unified diff biçiminde değil` mesajı, verdiğin dosyada `@@` hunk başlığı olmadığını gösterir. `git diff` çıktısını ya da `diffler/` klasöründeki bir dosyayı ver.
- `ModuleNotFoundError: No module named 'anthropic'` hatası, sanal ortamın etkin olmadığını gösterir.

**Bitirdiğinde:** Dosyan [`cozum/adim_1.py`](cozum/adim_1.py) ile aynı işi yapıyor olmalı.

<a id="adim-2"></a>

## Adım 2 — Beş katmanlı system prompt

**Ne yapacaksın:** Modele bir rol, bir amaç, bir bağlam, kısıtlar ve bir çıktı biçimi vereceksin. Ekibin inceleme standartlarını ayrı bir dosyadan okuyup Bağlam katmanına koyacak, modele giden system prompt'u gösteren `prompt` komutunu ekleyeceksin.

**Neden:** Ders 2.1 §3'teki beş katmanı (Persona, Goal, Bağlam, Kısıtlar, Format) birebir uyguluyorsun; her katman ayrı bir sabit, çünkü her birinin tek sorumluluğu var. Goal katmanı negatif kapsamı da söylüyor: stil ve biçimlendirme kapsam dışı (§3.2). Kısıtlar katmanı modelin hareket alanını daraltıyor: yalnızca eklenen satırları incele, bulgu uydurma, temiz değişikliği onayla (§3.4). Standartların ayrı dosyada durması, Aşama 1'deki "veri koddan ayrıdır" ilkesinin prompt'taki karşılığı: ekip kuralları değiştiğinde kod değişmez. Bedeli de var: standartlar her çağrıda yeniden gönderilir ve girdi token'ını artırır (§5). Format katmanı şimdilik çıktının yapısını metinle tarif ediyor; Adım 3'te bu yükü API'ye devredeceksin.

Önce `standartlar.md` dosyasını oku: önem derecelerinin tanımları, sekiz ekip kuralı ve kapsam dışı konular. Model bu dosyayı her incelemede görecek.

`DEFAULT_PRICING_PATH` satırının altına standartlar dosyasının yolunu ekle:

```python
DEFAULT_STANDARDS_PATH = PROJECT_DIR / "standartlar.md"
```

"Prompt'lar" bölümünde, `REVIEW_REQUEST` sabitinin üstüne beş katmanı ve onları sıralayan listeyi ekle:

```python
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
```

`read_diff` fonksiyonunun altına standartları okuyan fonksiyonu ekle:

```python
def load_standards(path: str) -> str:
    """Ekibin inceleme standartlarını okur; metin Bağlam katmanına olduğu gibi girer."""
    text = Path(path).read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"{path}: standartlar dosyası boş.")
    return text
```

`call_model` fonksiyonunun üstüne, yeni bir "Prompt kurma" bölüm başlığıyla, katmanları birleştiren iki fonksiyon ekle:

```python
def build_system_prompt(standards: str) -> str:
    """Beş katmanı başlıklarıyla birleştirir; standartlar Bağlam katmanına girer."""
    parts = [f"# {name}\n{text.replace('{standards}', standards)}" for name, text in SYSTEM_LAYERS]
    return "\n\n".join(parts)


def system_prompt_for(args) -> str:
    """Komut satırı seçeneklerine göre system prompt'u kurar."""
    return build_system_prompt(load_standards(args.standards))
```

`cmd_review` fonksiyonunun üstüne `prompt` komutunu ekle ve `cmd_review` fonksiyonunu şu hâliyle değiştir:

```python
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
```

`build_parser` içinde `parser.add_argument("--pricing", ...)` satırının altına standartlar seçeneğini, `sub = parser.add_subparsers(...)` satırının altına da bir boş satır ve `prompt` alt komutunu ekle:

```python
    parser.add_argument("--standards", default=str(DEFAULT_STANDARDS_PATH), help="Ekibin inceleme standartları (varsayılan: standartlar.md)")
```

```python

    sub.add_parser("prompt", help="Modele gidecek system prompt'u katmanlarıyla göster (çağrı yapmaz)")
```

Son olarak `main` fonksiyonunu şu hâliyle değiştir. `prompt` komutu API'ye gitmediği için anahtar kontrolünden önce yönlendiriliyor:

```python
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
```

Kodda dikkat etmen gereken iki nokta var. `build_system_prompt`, standartları `str.format` ile değil `replace` ile yerleştirir: standartlar metninde süslü parantez geçebilir (ör. bir f-string örneği), `format` bunları yer tutucu sanıp hata verirdi. `system_prompt_for` system prompt'u tek yerde kurar; `prompt` komutu ve `review` komutu böylece her zaman aynı prompt'u görür.

**Çalıştır:**

```bash
python calisma/reviewer.py prompt
python calisma/reviewer.py review diffler/01_sql_injection.diff
```

**Beklenen çıktı:** `prompt` komutu beş başlığı (`# Persona`, `# Goal`, `# Bağlam`, `# Kısıtlar`, `# Format`) sırayla basar; Bağlam katmanında `standartlar.md` dosyasının tamamı yer alır. Son satır katman ve karakter sayısını verir.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/reviewer.py prompt
# Persona
Sen Kuzey Lojistik'in kargo API ekibinde çalışan, Python ve PostgreSQL konusunda deneyimli bir kıdemli backend mühendisisin. Kod incelemelerinde kısa, net ve somut yazarsın.

# Goal
Amacın, sana verilen pull request diff'indeki değişikliklerde üretime çıkmadan önce düzeltilmesi gereken sorunları bulmak: güvenlik açıkları, hatalı davranış, yutulan hatalar, performans sorunları ve eksik testler. Biçimlendirme ve stil tercihleri kapsamının dışında.

# Bağlam
İncelediğin kod, kurumsal müşterilerin gönderi oluşturup takip ettiği kargo API'sine ait. Diff'i ekipten bir geliştirici yazdı; yorumların PR'da ona gösterilecek. Ekibin inceleme standartları:

# Kargo API ekibi kod inceleme standartları

Kuzey Lojistik kargo API'si (Python 3.12, PostgreSQL) için pull request incelemelerinde uygulanan kurallar.

## Önem dereceleri

- **critical:** Üretime çıkarsa doğrudan istismar edilebilir ya da veri kaybına yol açar. Örnek: SQL injection, koda yazılmış gizli anahtar, yetki kontrolünün atlanması.
- **high:** Belirli koşullarda hatalı davranış ya da kesinti üretir. Örnek: yutulan hata, zaman aşımı verilmemiş dış çağrı, yanlış hesap.
- **medium:** Ölçek büyüdükçe sorun çıkarır ya da bakımı zorlaştırır. Örnek: döngü içinde sorgu (N+1), doğrulanmayan girdi aralığı, testi olmayan yeni public fonksiyon.
- **low:** Okunabilirlik ve küçük iyileştirmeler. Örnek: anlamı bulanık isim, gereksiz tekrar.

## Ekip kuralları

1. SQL yalnızca parametreli sorguyla yazılır; sorgu metni f-string, `%` biçimlendirme ya da `+` ile birleştirilmez.
2. Gizli anahtar, parola ve token koda yazılmaz; `kargo.ayarlar.gizli("AD")` ile ortam değişkeninden okunur.
3. Dış servis çağrılarında (`requests`, `httpx`) her zaman `timeout` verilir.
4. Hata `except Exception` ya da çıplak `except` ile yutulmaz; ya loglanıp yeniden fırlatılır ya da anlamlı bir hataya çevrilir.
5. Döngü içinde veritabanı sorgusu yapılmaz; toplu sorgu ya da JOIN kullanılır.
6. Kişisel veri (alıcı adı, telefon, adres) loglara yazılmaz.
7. Yeni bir public fonksiyon `tests/` altında en az bir testle gelir.
8. Sayfalama parametreleri doğrulanır: `sayfa >= 1`, sayfa boyutu en fazla 100.

## Kapsam dışı

- Biçimlendirme, satır uzunluğu ve import sırası: `ruff format` düzeltir; bulgu yazılmaz.
- İsimlendirme tercihleri: yalnızca anlamı bulanıklaştırıyorsa `low` olarak yazılır.

# Kısıtlar
- Yalnızca diff'te eklenen satırları (+ ile başlayanlar) incele; değişmeyen bağlam satırlarındaki mevcut kod bu PR'ın kapsamında değil.
- Her bulguyu diff'te gördüğün somut bir satıra dayandır; diff'te görmediğin dosya ya da fonksiyonlar hakkında varsayımda bulunma.
- Emin olmadığın bir riski "olası" diye yaz ve önem derecesini buna göre düşük tut.
- Sorun bulamazsan bulgu uydurma; temiz bir değişikliği onaylamak da geçerli bir sonuçtur.
- Aynı satırdaki aynı sorunu bir kez yaz.

# Format
Yanıtını Türkçe ve şu yapıda ver; giriş ya da kapanış cümlesi ekleme:
Özet: <değişikliğin ne yaptığı, tek cümle>
Bulgular:
- [ÖNEM] dosya:satır (kategori) — sorun. Öneri: düzeltme.
Karar: ONAYLA, DEĞİŞİKLİK İSTE ya da TARTIŞ
ÖNEM şunlardan biri olmalı: KRİTİK, YÜKSEK, ORTA, DÜŞÜK. Kategori: güvenlik, hata yönetimi, performans, doğruluk, okunabilirlik ya da test. Sorun yoksa "Bulgular: yok" yaz.

System prompt: 5 katman, 3.249 karakter
```

`review` komutunun yanıtı artık Format katmanındaki yapıya yaklaşır: bir özet satırı, `[ÖNEM] dosya:satır` biçiminde bulgular ve bir karar. Girdi token sayısı Adım 1'e göre belirgin biçimde artar (ölçümde 658'den 2.415 token'a): fark, system prompt'un her çağrıdaki maliyetidir. Çıktı token'ı ise azalır, çünkü model artık uzun bir Markdown raporu değil, istenen kısa yapıyı yazıyor.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/reviewer.py review diffler/01_sql_injection.diff
Özet: Oturumdaki müşterinin gönderilerini alıcı adına göre sayfalı arayan `alici_adi_ile_ara` fonksiyonu eklendi.

Bulgular:
- [KRİTİK] kargo/gonderi_arama.py:19-23 (güvenlik) — `alici_adi` kullanıcı girdisi sorgu metnine f-string ile doğrudan gömülüyor; SQL injection mümkün. Girdiye `' OR '1'='1` gibi bir ifade verilirse `musteri_id` filtresi atlanıp başka müşterilerin gönderileri okunabilir, `UNION` ile başka tablolar da sızdırılabilir. Öneri: sorguyu parametreli yaz: `WHERE musteri_id = %s AND alici_adi ILIKE %s ... LIMIT %s OFFSET %s` ve değerleri `db.execute(sorgu, (musteri_id, f"%{alici_adi}%", SAYFA_BOYUTU, offset))` ile geçir. Alıcı adındaki `%` ve `_` karakterlerini de kaçırmak istersen kaçış işlemini parametre değerinde yap.
- [ORTA] kargo/gonderi_arama.py:16 (doğruluk) — `sayfa` doğrulanmıyor; `sayfa=0` ya da negatif değer negatif `OFFSET` üretir ve PostgreSQL hata verir (500). Ekip kuralı gereği `sayfa >= 1` kontrol edilmeli. Öneri: fonksiyonun başında `if sayfa < 1: raise ValueError("sayfa 1 veya daha büyük olmalı")` ya da API katmanında 400'e çevrilen eşdeğer bir doğrulama ekle.
- [ORTA] kargo/gonderi_arama.py:15 (test) — Yeni public fonksiyon `alici_adi_ile_ara` için diff'te `tests/` altında test yok. Öneri: en azından şu senaryoları kapsayan test ekle: başka müşterinin gönderisinin dönmemesi, enjeksiyon denemesi içeren girdi, geçersiz sayfa numarası, sayfalama sınırı.
- [DÜŞÜK] kargo/gonderi_arama.py:21 (doğruluk) — `ILIKE '%...%'` başında joker olan bir kalıp olduğu için `alici_adi` üzerindeki normal B-tree indeksi kullanılamaz; gönderi sayısı arttıkça müşteri bazında tarama yavaşlayabilir. Olası bir sorun; mevcut indeksleri diff'te görmediğim için kesin değil. Öneri: `musteri_id` üzerinde indeks olduğunu doğrula, gerekirse `pg_trgm` GIN indeksi düşün.

Karar: DEĞİŞİKLİK İSTE

Claude Sonnet 5.5  |  girdi 2.415 token, çıktı 1.017 token  |  $0,015
```

**Kontrol noktası:** Adım 1 ve Adım 2 ölçümlerindeki girdi token sayılarını karşılaştır ve farkın kaç dolar tuttuğunu hesapla: bu, standartları her incelemeye eklemenin bedeli. Sonra Adım 2 yanıtındaki bulgu satırlarına bak: hepsi `[ÖNEM] dosya:satır (kategori) — sorun. Öneri: ...` kalıbına tam uyuyor mu? Yukarıdaki ölçümde ilk bulgu tek bir satır yerine `kargo/gonderi_arama.py:19-23` aralığını gösteriyor; Format katmanı tek satır istiyordu. `dosya:(\d+)` gibi bir regex bu satırda ne yapardı? Bir de satır numaralarını diff'le karşılaştır: eksik test bulgusu 15. satırı gösteriyor, oysa fonksiyon 16. satırda başlıyor; 15 boş bir satır.

**Yaygın hatalar:**

- `prompt` komutu `ANTHROPIC_API_KEY` hatası veriyorsa `main` içinde `prompt` yönlendirmesi anahtar kontrolünden sonra kalmıştır.
- `KeyError` ya da `IndexError` ile biten bir `format` hatası, standartları `str.format` ile yerleştirdiğini gösterir; `replace` kullan.
- `--standards` ile verdiğin göreli yol, komutu çalıştırdığın klasöre göre çözülür. Varsayılan yol ise dosyanın konumundan hesaplandığı için her yerden çalışır.

**Bitirdiğinde:** Dosyan [`cozum/adim_2.py`](cozum/adim_2.py) ile aynı işi yapıyor olmalı.

<a id="adim-3"></a>

## Adım 3 — Şemaya bağlı çıktı

**Ne yapacaksın:** Çıktının yapısını metinle tarif etmeyi bırakıp API'ye bir JSON şeması vereceksin. Model yalnızca bu şemaya uyan JSON üretebilecek; araç yanıtı çözecek, enum değerlerini denetleyecek, bulguları önem sırasıyla basacak ve sonucu JSON dosyasına kaydedecek.

**Neden:** Adım 2'deki kontrol noktası Ders 2.3 §1'in konusuydu: metinle tarif edilen biçim "çoğunlukla" tutar, bir gün tutmaz. Ders 2.3 §2'de yapılandırılmış çıktının üç yolunu gördün. Bu projede Anthropic'in structured outputs özelliğini kullanıyorsun: şema `output_config.format` alanıyla gönderilir ve model, şemaya uymayan token üretemez (constrained decoding). Zorla tool çağırma (`tool_choice: {"type": "tool"}`) güncel Sonnet ve Opus modellerinde artık desteklenmediği için bu proje şemayı doğrudan yanıt biçimi olarak veriyor. Ders 2.3 §4'teki şema tasarımı ilkelerini uyguluyorsun: enum ile sınırlı değerler, her alanda bir `description` (alanın mikro talimatı) ve şemada olmayan alanların sızmasını engelleyen `additionalProperties: false`. Bir tasarım kararı da Ders 2.2 §3.3'ten: bulgu şemasında `analysis` alanı `severity` alanından önce gelir. Structured outputs, tüm alanlar zorunlu olduğunda alan sırasını korur; model önce gerekçeyi yazar, önem derecesine sonra karar verir.

Dosyanın başındaki import satırlarına üç satır ekle: `import argparse` satırının altına `import json`, `import sys` satırının altına `import textwrap` ve `from datetime import datetime`. `DEFAULT_STANDARDS_PATH` satırının altına sonuç klasörünü ekle:

```python
DEFAULT_RESULTS_DIR = PROJECT_DIR / "sonuclar"
```

`MAX_TOKENS` sabitinin altına şemanın enum değerlerini ve ekrandaki Türkçe karşılıklarını ekle:

```python
# Şemadaki enum değerleri (İngilizce) ve ekrandaki Türkçe etiketleri. Önem sırası: kritikten düşüğe.
CATEGORY_LABELS = {"security": "güvenlik", "error_handling": "hata yönetimi", "performance": "performans",
                   "correctness": "doğruluk", "readability": "okunabilirlik", "testing": "test"}
SEVERITY_LABELS = {"critical": "KRİTİK", "high": "YÜKSEK", "medium": "ORTA", "low": "DÜŞÜK"}
VERDICT_LABELS = {"approve": "ONAYLA", "request_changes": "DEĞİŞİKLİK İSTE", "needs_discussion": "TARTIŞ"}
```

`OUTPUT_FORMAT` sabitini şu hâliyle değiştir. Yapıyı artık şema belirliyor; katman yalnızca şemanın söyleyemediklerini anlatıyor:

```python
# Çıktının yapısını API'deki şema belirler; bu katman yalnızca şemanın söyleyemediklerini anlatır.
OUTPUT_FORMAT = """Yanıtın, API'de tanımlı JSON şemasına uyar; her alanın talimatı şemadaki açıklamada. Ek olarak:
- Metin alanlarını Türkçe yaz; kod parçalarını olduğu gibi bırak.
- Her bulguda önce analysis alanını doldur, önem derecesine ona göre karar ver.
- Sorun yoksa findings boş bir liste olsun.
- verdict: kritik ya da yüksek bulgu varsa request_changes; yalnızca orta ve düşük bulgular varsa approve ya da needs_discussion; bulgu yoksa approve."""
```

`SYSTEM_LAYERS` listesinin altına iki şemayı ekle:

```python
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
```

`call_model` fonksiyonunu şu hâliyle değiştir ve altına incelemeyi isteyen ve çözen iki fonksiyon ekle:

```python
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
    user = REVIEW_REQUEST.replace("{diff}", diff_text)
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
```

`parse_review` fonksiyonunun altına, yeni bir "İş kuralları" bölüm başlığıyla, sıralama yardımcılarını ekle:

```python
def severity_rank(severity: str) -> int:
    """Önem derecesinin sırası: 0 = critical, 3 = low."""
    return list(SEVERITY_LABELS).index(severity)


def sort_findings(findings: list[dict]) -> list[dict]:
    """Bulguları önem derecesine, sonra dosya ve satıra göre sıralar."""
    return sorted(findings, key=lambda f: (severity_rank(f["severity"]), f["file"], f["line"]))
```

`fmt_usage` fonksiyonunun altına metin kırpıcıyı ve incelemeyi basan fonksiyonu, onların altına da yeni bir "Kayıt" bölüm başlığıyla dosya yardımcılarını ekle:

```python
def wrap_text(text: str, indent: str = "", width: int = 100) -> str:
    """Metni terminalde okunur satırlara böler; kod satırlarının girintisi korunur."""
    return "\n".join(textwrap.fill(line, width, initial_indent=indent, subsequent_indent=indent) if line.strip() else ""
                     for line in text.strip().splitlines())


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
    print(fmt_usage(record["kullanim"], record["model"]))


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
```

`cmd_review` fonksiyonunu şu hâliyle değiştir:

```python
def cmd_review(args, client, pricing: dict) -> int:
    model = select_model(pricing, args.model)
    diff_text = read_diff(args.diff)
    review, result = request_review(client, model, system_prompt_for(args), diff_text)
    record = {
        "zaman": datetime.now().isoformat(timespec="seconds"),
        "diff": args.diff,
        "model": {field: model[field] for field in REQUIRED_MODEL_FIELDS},
        "inceleme": review,
        "kullanim": {k: result[k] for k in ("input_tokens", "output_tokens", "stop_reason")},
    }
    print_review(record)
    out = Path(args.out) if args.out else result_path(args.diff)
    save_record(out, record)
    print(f"Kaydedildi: {shown(out)}")
    return 0
```

`build_parser` içinde `p_review.add_argument("--model", ...)` satırının altına çıktı dosyası seçeneğini ekle:

```python
    p_review.add_argument("--out", help="Sonuç dosyası (varsayılan: sonuclar/<diff adı>.json)")
```

Kodda dikkat etmen gereken üç nokta var. `call_model`, şemayı `output_config` altına koyarken modelin kendi `output_config` ayarlarını (ör. Haiku 5.5'in `effort` değeri) korur; sözlüğü üzerine yazsaydın o ayar sessizce kaybolurdu. `parse_review`, şemanın garanti veremediği iki durumu yakalar: model incelemeyi reddederse (`refusal`) ya da yanıt `max_tokens` sınırında kesilirse JSON eksik kalabilir. Enum değerleri farklı büyük/küçük harfle gelebilir; küçük harfe çevirmek bilinen ve zararsız bir sapmayı düzeltmektir (Ders 2.4 §4.3), listede olmayan bir değeri ise reddeder. Kayıt, modelin o anki fiyatlarını da içerir; Adım 6'da rapor, fiyat dosyası değişse bile incelemenin yapıldığı andaki tutarı gösterecek.

**Çalıştır:**

```bash
python calisma/reviewer.py review diffler/03_karisik.diff
```

**Beklenen çıktı:** Bir özet satırı, önem derecesine göre sıralanmış numaralı bulgular (`[KRİTİK]`, `[YÜKSEK]` ...), her bulgunun altında sorun ve öneri, ardından karar satırı, maliyet satırı ve kaydedilen dosyanın yolu. Biçim artık modele değil koduna ait: aynı komutu yeniden çalıştırdığında bulgular değişebilir, görünüm değişmez.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/reviewer.py review diffler/03_karisik.diff
Diff: diffler/03_karisik.diff  |  Model: Claude Sonnet 5.5

Özet: Gecikmiş gönderiler için rapor fonksiyonu ve müşteri webhook'larına imzalı bildirim gönderen
bir fonksiyon ekleniyor.

1. [KRİTİK] güvenlik  ·  kargo/webhook.py:11
   HMAC imza anahtarı koda sabit olarak yazılmış (kural 2).
   Öneri: Anahtarı kargo.ayarlar.gizli("WEBHOOK_IMZA_ANAHTARI") ile okuyun ve koda yazılmış mevcut
   anahtarı değiştirin (rotate edin), çünkü artık git geçmişinde.

2. [YÜKSEK] hata yönetimi  ·  kargo/webhook.py:32
   requests.post çağrısında timeout verilmemiş (kural 3).
   Öneri: requests.post(url, data=govde, headers=..., timeout=(3, 10)) şeklinde bağlantı ve okuma
   zaman aşımı verin.

3. [YÜKSEK] hata yönetimi  ·  kargo/webhook.py:34
   except Exception hatayı loglamadan yutuyor (kural 4).
   Öneri: Yalnızca requests.RequestException yakalayın, logger.exception("Webhook gönderilemedi:
   %s", olay) ile loglayıp False dönün veya anlamlı bir hataya çevirip fırlatın.

4. [ORTA] test  ·  kargo/raporlar.py:15
   Yeni public fonksiyon gecikme_raporu için test eklenmemiş (kural 7).
   Öneri: tests/ altına en az bir test ekleyin: geciken ve teslim edilmiş gönderi içeren veriyle
   yalnızca gecikenin döndüğünü ve gecikme_gun değerinin doğruluğunu doğrulayın.

5. [ORTA] performans  ·  kargo/raporlar.py:25
   Döngü içinde her gönderi için müşteri sorgusu yapılıyor (N+1); ekip kuralı 5'e aykırı.
   Öneri: Gönderiler sorgusunu musteriler ile JOIN edin: SELECT g.takip_no, g.tahmini_teslim,
   m.unvan FROM gonderiler g JOIN musteriler m ON m.id = g.musteri_id WHERE g.tahmini_teslim < %s
   AND g.durum != 'teslim_edildi'

Karar: DEĞİŞİKLİK İSTE  |  5 bulgu: 1 KRİTİK, 2 YÜKSEK, 2 ORTA
Claude Sonnet 5.5  |  girdi 4.017 token, çıktı 1.370 token  |  $0,022
Kaydedildi: sonuclar/03_karisik.json
```

**Kontrol noktası:** `sonuclar/03_karisik.json` dosyasını aç. `inceleme > findings` içindeki her bulgunun alanları şemadaki sırada mı (`analysis`, `severity`'den önce)? Ardından koda yazılmış anahtar bulgusunun satır numarasını diff'le karşılaştır. `kargo/webhook.py` için ilk hunk başlığı `@@ -5,8 +5,12 @@`: hunk'taki ilk satır yeni dosyada 5. satır. Oradan sayarak `WEBHOOK_IMZA_ANAHTARI` satırına ulaş: 12. Yukarıdaki ölçümde model bu bulguyu 11. satıra bağladı; 11 boş bir bağlam satırı. Biçim artık kusursuz ama içerik hâlâ modelin sayımına bağlı. Bu sayımı modelin her seferinde doğru yaptığına nasıl emin olabilirsin? Adım 4 bu sorunun cevabı.

**Yaygın hatalar:**

- `API isteği reddedildi (HTTP 400)` ve mesajda `additionalProperties` geçiyorsa şemadaki bir nesnede `"additionalProperties": False` eksiktir; structured outputs her nesnede bunu ister.
- Şemayı zorla tool çağırmayla (`tools` + `tool_choice: {"type": "tool"}`) vermeyi denediysen güncel Sonnet ve Opus modelleri 400 döner; bu projede şema `output_config.format` ile verilir.
- `json.decoder.JSONDecodeError` görürsen `parse_review` içindeki `stop_reason` kontrollerini atlamışsındır: kesilen yanıt eksik JSON'dur.

**Bitirdiğinde:** Dosyan [`cozum/adim_3.py`](cozum/adim_3.py) ile aynı işi yapıyor olmalı.

<a id="adim-4"></a>

## Adım 4 — Diff ayrıştırma ve iş kuralı kapısı

**Ne yapacaksın:** Diff'i satır satır yürüyen bir ayrıştırıcı yazacaksın. Ayrıştırıcı iki işe yarayacak: modele giden diff'in her satırının başına yeni dosyadaki numarasını yazacak ve modelden dönen bulguları diff'e karşı doğrulayacak. Diff'te olmayan bir dosyayı, eklenmemiş bir satırı gösteren ya da tekrar eden bulgular nedenleriyle birlikte elenecek. `prompt --diff` seçeneği modele giden user mesajını gösterecek.

**Neden:** Ders 2.4 §1'deki üç doğrulama katmanını düşün. Format katmanını structured outputs çözdü, şema katmanını Adım 3'teki enum denetimi. Üçüncü katman iş kuralları: şema `line` alanının bir tam sayı olduğunu garanti eder ama o satırın bu PR'da eklenmiş olduğunu bilemez. Bu bilgi yalnızca diff'te var, bu yüzden kontrol de kodda. Ders 2.4 §4.3'teki "düzelt mi, reddet mi?" sorusunun iki cevabı bu adımda yan yana: diff dışı bir bulgu düzeltilemez, nedeniyle birlikte reddedilir ve kayda yazılır (sessizce kaybolmaz). Onay kararı ise alanlar arası bir kurala göre düzeltilir: kritik ya da yüksek bulgu varken inceleme onaylanamaz. Ayrıştırıcının girdi tarafındaki işi de önemli: satır numaralarını modele vermek, modelin hunk başlığından satır sayma yükünü kaldırır. Aynı ayrıştırıcı hem girdiyi yapılandırır hem çıktıyı doğrular.

`import os` satırının altına `import re` ekle. `VERDICT_LABELS` sabitinin altına hunk başlığını tanıyan düzenli ifadeyi ekle:

```python
# Unified diff hunk başlığı: @@ -eski_baş,eski_uzunluk +yeni_baş,yeni_uzunluk @@
HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
```

`REVIEW_REQUEST` sabitini şu hâliyle değiştir; model artık numaraların ne anlama geldiğini biliyor:

```python
# Her inceleme isteğinin user mesajı. {diff}, satır numaralı diff'le değiştirilir.
REVIEW_REQUEST = """<diff> etiketleri arasındaki pull request değişikliğini incele. Her satırın başındaki sayı, \
satırın yeni dosyadaki numarasıdır; + eklenen, - silinen satırı gösterir. Bulgularda bu numarayı kullan.

<diff>
{diff}
</diff>"""
```

`load_standards` fonksiyonunun altına, yeni bir "Diff ayrıştırma" bölüm başlığıyla, üç fonksiyon ekle:

```python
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
```

`request_review` fonksiyonunu şu hâliyle değiştir; diff modele numaralı gidiyor:

```python
def request_review(client, model: dict, system: str, diff_text: str) -> tuple[dict, dict]:
    """İncelemeyi şemaya bağlı JSON olarak ister; çözülmüş incelemeyi ve çağrı bilgisini döndürür."""
    user = REVIEW_REQUEST.replace("{diff}", number_diff(diff_text))
    result = call_model(client, model, system, user, MAX_TOKENS, REVIEW_SCHEMA)
    return parse_review(result), result
```

"İş kuralları" bölümünün başına, `severity_rank` fonksiyonunun üstüne, kapıyı ve karar kuralını ekle:

```python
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
```

`print_review`, `cmd_prompt` ve `cmd_review` fonksiyonlarını şu hâlleriyle değiştir:

```python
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


def cmd_prompt(args) -> int:
    system = system_prompt_for(args)
    print(system)
    if args.diff:
        print()
        print("-" * 30 + " user mesajı " + "-" * 30)
        print(REVIEW_REQUEST.replace("{diff}", number_diff(read_diff(args.diff))))
    print()
    print(f"System prompt: {len(SYSTEM_LAYERS)} katman, {fmt_int(len(system))} karakter")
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
```

`build_parser` içinde `sub.add_parser("prompt", ...)` satırını şu iki satırla değiştir:

```python
    p_prompt = sub.add_parser("prompt", help="Modele gidecek system prompt'u katmanlarıyla göster (çağrı yapmaz)")
    p_prompt.add_argument("--diff", help="Verilirse user mesajını da satır numaralı diff'le göster")
```

Kodda dikkat etmen gereken üç nokta var. `walk_diff` bir generator: diff'i bir kez yürür, her satır için türünü, dosyasını ve yeni numarasını verir; `number_diff` ve `parse_diff` aynı yürüyüşü farklı amaçlarla tüketir. Yeni satır numarası eklenen ve bağlam satırlarında artar, silinen satırlarda artmaz; silinen bir satırın yeni dosyada numarası yoktur. `apply_rules` bir bulgunun kimliğini dosya, satır ve kategori üçlüsüyle tanımlar: aynı satırda farklı kategoride iki bulgu olabilir (ör. bir güvenlik sorunu ve eksik test), aynı kategoride iki bulgu tekrardır.

**Çalıştır:**

```bash
python calisma/reviewer.py prompt --diff diffler/03_karisik.diff
python calisma/reviewer.py review diffler/03_karisik.diff
```

**Beklenen çıktı:** `prompt --diff` system prompt'un ardından user mesajını basar; diff'teki her eklenen ve bağlam satırının başında yeni dosyadaki numarası yazar, silinen satırlarda numara yoktur. Bu komut ücretsizdir. `review` çıktısı Adım 3'tekiyle aynı görünür; karar satırının altına iş kuralı kapısının sonucu eklenir: elenen bulgu yoksa bunu söyler, varsa her birini nedeniyle listeler. Aşağıdaki ölçümde Adım 3'te 11. satıra bağlanan anahtar bulgusu bu kez doğru satırda (12) ve kapı hiçbir bulguyu elemedi. Model bu kez iki bulgu daha yazdı (müşteri kaydı bulunamazsa çöken rapor, testsiz webhook fonksiyonu); bulgu sayısının çalıştırmadan çalıştırmaya değişmesi Adım 7'nin konusu.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/reviewer.py review diffler/03_karisik.diff
Diff: diffler/03_karisik.diff  |  Model: Claude Sonnet 5.5

Özet: Gecikmiş gönderiler için müşteri unvanlı gecikme raporu ve müşteri webhook adresine imzalı
bildirim gönderen yeni fonksiyonlar eklenir.

1. [KRİTİK] güvenlik  ·  kargo/webhook.py:12
   Webhook imza anahtarı koda yazılmış.
   Öneri: Anahtarı koddan çıkarıp `kargo.ayarlar.gizli("WEBHOOK_IMZA_ANAHTARI")` ile oku; mevcut
   anahtar depoya girdiği için sızmış sayılıp değiştirilmeli.

2. [YÜKSEK] hata yönetimi  ·  kargo/webhook.py:32
   Dış servis çağrısında timeout yok.
   Öneri: `requests.post(url, data=govde, headers=..., timeout=5)` şeklinde timeout ekle.

3. [YÜKSEK] hata yönetimi  ·  kargo/webhook.py:34
   Hata `except Exception` ile loglanmadan yutuluyor.
   Öneri: Yalnızca `requests.RequestException` yakala, `logger.warning("Webhook gönderilemedi: %s",
   takip_no)` ile logla ve False dön; diğer hatalar yukarı çıksın.

4. [ORTA] test  ·  kargo/raporlar.py:15
   Yeni `gecikme_raporu` fonksiyonu için test eklenmemiş.
   Öneri: En az bir test yaz: geciken, zamanında ve teslim edilmiş gönderi içeren veriyle
   `gecikme_gun` ve müşteri unvanını doğrula.

5. [ORTA] performans  ·  kargo/raporlar.py:25
   Döngü içinde veritabanı sorgusu (N+1).
   Öneri: İlk sorguyu `FROM gonderiler g JOIN musteriler m ON m.id = g.musteri_id` ile birleştirip
   `m.unvan`'ı tek sorguda çek, döngüdeki sorguyu kaldır.

6. [ORTA] doğruluk  ·  kargo/raporlar.py:28
   Müşteri kaydı bulunamazsa rapor TypeError ile çöker.
   Öneri: JOIN'e geçerken müşterisiz gönderileri raporda tutmak istiyorsan LEFT JOIN kullan ve
   unvanı `None` ise varsayılan bir değerle göster.

7. [ORTA] test  ·  kargo/webhook.py:27
   Yeni `bildirim_gonder` fonksiyonu için test eklenmemiş.
   Öneri: `requests.post`'u mock'layıp 2xx, 5xx ve bağlantı hatası durumlarında dönüş değerini ve
   `X-Kuzey-Imza` başlığını doğrulayan testler ekle.

Karar: DEĞİŞİKLİK İSTE  |  7 bulgu: 1 KRİTİK, 2 YÜKSEK, 4 ORTA
İş kuralları: elenen bulgu yok
Claude Sonnet 5.5  |  girdi 4.213 token, çıktı 1.642 token  |  $0,025
Kaydedildi: sonuclar/03_karisik.json
```

**Kontrol noktası:** `prompt --diff` çıktısında `kargo/webhook.py` dosyasının `logger.info("Webhook hazırlandı: %s alıcı=%s", ...)` satırını bul. Başında `+` yok: bu bir bağlam satırı, PR'da değişmedi. Standart 6 kişisel veriyi loglamayı yasaklıyor, yani satır gerçekten sorunlu. Model bu satır için bir bulgu yazsaydı kapı ne yapardı, `İş kuralları` satırında hangi nedeni görürdün? Sonra hunk başlığından (`@@ -18,3 +22,14 @@`) başlayıp bu satırın numarasını elle hesapla ve çıktıdaki numarayla karşılaştır.

**Yaygın hatalar:**

- Numaralar birer kaymışsa yeni satır sayacını bağlam satırlarında artırmayı unutmuşsundur.
- Silinen satırlar da numaralanıyorsa `-` ile başlayan satırlarda sayacı artırıyorsundur.
- `Hata: Hatalı hunk başlığı` mesajı, `@@` ile başlayan ama `@@ -a,b +c,d @@` biçimine uymayan bir satır gördüğünü söyler; diff dosyasının elle düzenlenip bozulmadığını kontrol et.

**Bitirdiğinde:** Dosyan [`cozum/adim_4.py`](cozum/adim_4.py) ile aynı işi yapıyor olmalı.

<a id="adim-5"></a>

## Adım 5 — Few-shot örnekleri

**Ne yapacaksın:** `ornekler/inceleme_ornekleri.yaml` dosyasındaki iki örneği okuyup doğrulayacak ve system prompt'un sonuna `<examples>` bloğu olarak ekleyeceksin. `--no-examples` seçeneği örnekleri kapatacak.

**Neden:** Ders 2.2 §1'de modele talimatla anlatmak yerine örnekle göstermenin tutarlılığı artırdığını gördün; örnekler görevin kendisini tanımladığı için system prompt'ta durur. Örnekler §2'deki üç ölçüte göre seçildi. Çeşitlilik: test diff'lerinde olmayan sorunlar (değiştirilebilir varsayılan argüman, eksik test); örnekler test sorularının cevabını sızdırmaz. Temiz örnek: biri hiç bulgusu olmayan bir onay; modelin her diff'te bir şey bulma eğilimini dengeler. Format tutarlılığı: örnek çıktılar şemadaki alan sırasıyla yazılmış. Örneklerdeki kısa `analysis` alanları da §4'teki few-shot reasoning examples'ın karşılığı: modele gerekçenin ne uzunlukta ve hangi tonda yazılacağını gösterir. Örnek de bir girdi ve örnekteki bir hata modele doğrudan öğretilir; bu yüzden örnekler, canlı yanıtın geçtiği kapıdan geçerek yüklenir.

Önce `ornekler/inceleme_ornekleri.yaml` dosyasını ve yanındaki iki diff'i aç.

`DEFAULT_STANDARDS_PATH` satırının altına örnek dosyasının yolunu ekle:

```python
DEFAULT_EXAMPLES_PATH = PROJECT_DIR / "ornekler" / "inceleme_ornekleri.yaml"
```

`load_standards` fonksiyonunun altına örnekleri okuyan ve doğrulayan fonksiyonu ekle:

```python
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
```

`build_system_prompt` fonksiyonunu şu hâliyle değiştir ve altına örnekleri biçimlendiren fonksiyonu ekle:

```python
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
```

`system_prompt_for` ve `cmd_prompt` fonksiyonlarını şu hâlleriyle değiştir:

```python
def system_prompt_for(args) -> str:
    """Komut satırı seçeneklerine göre system prompt'u kurar: standartlar ve (istenmediyse) örnekler."""
    examples = None if args.no_examples else load_examples(args.examples)
    return build_system_prompt(load_standards(args.standards), examples)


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
```

`build_parser` içinde üç satır ekle: `parser.add_argument("--standards", ...)` satırının altına, `p_prompt.add_argument("--diff", ...)` satırının altına ve `p_review.add_argument("--model", ...)` satırının altına sırasıyla:

```python
    parser.add_argument("--examples", default=str(DEFAULT_EXAMPLES_PATH), help="Few-shot örnek dosyası (varsayılan: ornekler/inceleme_ornekleri.yaml)")
```

```python
    p_prompt.add_argument("--no-examples", action="store_true", help="Few-shot örneklerini system prompt'a ekleme")
```

```python
    p_review.add_argument("--no-examples", action="store_true", help="Few-shot örneklerini system prompt'a ekleme")
```

Kodda dikkat etmen gereken iki nokta var. `load_examples`, Adım 4'teki `parse_diff` ve `apply_rules` fonksiyonlarını yeniden kullanır: bir örnekteki bulgu diff'te eklenmemiş bir satırı gösteriyorsa yükleme durur. `format_examples`, örnek diff'leri canlı girdiyle aynı `number_diff` fonksiyonundan geçirir; model örnekte ve gerçek istekte aynı biçimi görür.

**Çalıştır:**

```bash
python calisma/reviewer.py prompt
python calisma/reviewer.py review diffler/03_karisik.diff
```

**Beklenen çıktı:** `prompt` çıktısının sonunda `# Örnekler` başlığı altında iki `<example>` bloğu görünür; son satır `2 few-shot örneği` der. `review` çıktısı Adım 4'tekiyle aynı biçimdedir; girdi token sayısı örnekler kadar artar (ölçümde 4.213'ten 5.879'a). Aşağıdaki ölçüm, Adım 4'teki kontrol noktasının cevabını da veriyor: model değişmeyen `logger.info` bağlam satırı (23) için bir güvenlik bulgusu yazdı ve kapı onu "23. satır bu diff'te eklenmiş bir satır değil" nedeniyle eledi. Bulgu gerçek bir sorunu gösteriyor ama bu PR'ın kapsamında değil.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/reviewer.py review diffler/03_karisik.diff
Diff: diffler/03_karisik.diff  |  Model: Claude Sonnet 5.5

Özet: Geciken gönderileri müşteri unvanıyla listeleyen bir rapor fonksiyonu ve olayları imzalı
olarak müşteri webhook adresine gönderen bir bildirim fonksiyonu ekleniyor.

1. [KRİTİK] güvenlik  ·  kargo/webhook.py:12
   WEBHOOK_IMZA_ANAHTARI koda yazılmış; depo erişimi olan herkes imzaları taklit edebilir.
   Öneri: Anahtarı koddan sil, ifşa olduğu için rotasyona sok ve çalışma anında oku:
   imza_hesapla(govde, kargo.ayarlar.gizli("WEBHOOK_IMZA_ANAHTARI"))

2. [YÜKSEK] hata yönetimi  ·  kargo/webhook.py:32
   Dış servis çağrısında timeout yok; yanıt vermeyen webhook adresi çağıranı süresiz bloklar.
   Öneri: timeout ekle: requests.post(url, data=govde, headers=..., timeout=5)

3. [YÜKSEK] hata yönetimi  ·  kargo/webhook.py:34
   except Exception hatayı loglamadan yutuyor; bildirim neden başarısız oldu bilinemez.
   Öneri: Yalnızca requests.RequestException yakala, logla ve False dön: except
   requests.RequestException: logger.warning("Webhook gönderilemedi: takip_no=%s olay=%s",
   gonderi["takip_no"], olay, exc_info=True); return False

4. [ORTA] test  ·  kargo/raporlar.py:15
   Yeni public fonksiyon gecikme_raporu testsiz geliyor.
   Öneri: tests/test_raporlar.py dosyasına, geciken ve geciken olmayan gönderilerle gecikme_gun
   değerini doğrulayan bir test ekle.

5. [ORTA] performans  ·  kargo/raporlar.py:25
   Döngü içinde her gönderi için ayrı müşteri sorgusu çalışıyor (N+1).
   Öneri: Tek sorguda JOIN kullan: SELECT g.takip_no, g.tahmini_teslim, m.unvan FROM gonderiler g
   JOIN musteriler m ON m.id = g.musteri_id WHERE g.tahmini_teslim < %s AND g.durum !=
   'teslim_edildi'

6. [ORTA] test  ·  kargo/webhook.py:27
   Yeni public fonksiyon bildirim_gonder testsiz geliyor.
   Öneri: tests/test_webhook.py dosyasına requests.post'u mocklayan testler ekle: başarılı yanıtta
   True, 500 yanıtta False ve ağ hatasında False.

Karar: DEĞİŞİKLİK İSTE  |  6 bulgu: 1 KRİTİK, 2 YÜKSEK, 3 ORTA
İş kuralları: 1 bulgu elendi
  - kargo/webhook.py:23 (güvenlik): 23. satır bu diff'te eklenmiş bir satır değil
Claude Sonnet 5.5  |  girdi 5.879 token, çıktı 1.932 token  |  $0,031
Kaydedildi: sonuclar/03_karisik.json
```

**Kontrol noktası:** Bu ölçümü Adım 4'ün ölçümüyle yan yana koy: girdi token'ı ne kadar arttı, bulguların sayısı, önem dereceleri ya da mesajlarının uzunluğu değişti mi? Tek bir karşılaştırmadan "örnekler daha iyi" sonucu çıkarma; Adım 7'de aynı diff'in kendi içinde ne kadar dalgalandığını göreceksin. Sonra kapıyı dene: `inceleme_ornekleri.yaml` dosyasında ilk örneğin ilk bulgusundaki `line: 9` değerini `line: 5` yap ve `python calisma/reviewer.py prompt` çalıştır. Hata mesajını oku, değeri geri al.

**Yaygın hatalar:**

- `Hata: ...: 1. örneğin çıktı alanları şu sırada olmalı` mesajı, YAML'da `summary`, `findings`, `verdict` sırasının bozulduğunu gösterir.
- `FileNotFoundError` ile biten bir hata, örnekteki `diff` alanındaki dosya adının YAML dosyasının klasörüne göre çözüldüğünü unuttuğunu gösterir.
- Kendi örneğini eklerken test diff'lerindeki sorunların aynısını kullanırsan model ezberler; aracın test diff'lerindeki başarısı gerçek PR'lardaki başarısını göstermez.

**Bitirdiğinde:** Dosyan [`cozum/adim_5.py`](cozum/adim_5.py) ile aynı işi yapıyor olmalı.

<a id="adim-6"></a>

## Adım 6 — PR yorumu ve kalite kapısı

**Ne yapacaksın:** Kaydedilmiş bir incelemeyi API'ye gitmeden üç biçimde gösteren `report` komutunu yazacaksın: terminal görünümü, PR'a yapıştırılabilecek Markdown yorumu ve başka bir aracın okuyacağı JSON. `--fail-on` seçeneğiyle komut bir CI kalite kapısına dönüşecek.

**Neden:** Ders 2.3 §1.3'teki "pipeline uyumu" faydasını somutlaştırıyorsun: yapılandırılmış çıktı bir kez üretilir ve farklı tüketicilere gider; insan terminali okur, PR yorumu Markdown ister, başka bir araç JSON bekler, CI ise yalnızca çıkış koduna bakar. Ders 2.5 §2'deki gate kavramı burada pipeline'ın kendisinde: kapı, birleştirme adımına geçişi durdurur. Ders 2.7 §5'teki CI gate ile aynı mantık, tek farkla: orada prompt değişikliğini, burada kod değişikliğini ölçüyorsun. Kapı API'ye gitmediği için inceleme bir kez ücretlenir, kapı her pipeline çalışmasında ücretsiz çalışır. Çıkış kodlarının anlamı da sözleşmenin parçası: 0 geçti, 1 kapı durdurdu, 2 kullanıcı hatası.

`load_examples` fonksiyonunun altına kayıt okuyucuyu, `sort_findings` fonksiyonunun altına eşik filtresini ekle:

```python
def load_record(path: str) -> dict:
    """review komutunun kaydettiği JSON dosyasını okur."""
    with open(path, encoding="utf-8") as f:
        record = json.load(f)
    if not isinstance(record, dict) or "inceleme" not in record:
        raise ValueError(f"{path}: review komutunun yazdığı bir sonuç dosyası değil.")
    return record
```

```python
def blocking_findings(findings: list[dict], threshold: str) -> list[dict]:
    """Eşik önem derecesinde ya da daha ciddi olan bulgular (report --fail-on)."""
    return [f for f in findings if severity_rank(f["severity"]) <= severity_rank(threshold)]
```

`print_review` fonksiyonunun altına Markdown üreticiyi, `cmd_review` fonksiyonunun altına `report` komutunu ekle:

```python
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
```

```python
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
```

`build_parser` içinde `return parser` satırının üstüne `report` alt komutunu ekle:

```python

    p_report = sub.add_parser("report", help="Kayıtlı incelemeyi terminal, PR yorumu ya da JSON olarak göster (çağrı yapmaz)")
    p_report.add_argument("result", help="review komutunun yazdığı JSON dosyası")
    p_report.add_argument("--format", choices=["text", "md", "json"], default="text", help="Çıktı biçimi (varsayılan: text)")
    p_report.add_argument("--fail-on", choices=list(SEVERITY_LABELS), help="Bu önem derecesinde ya da üstünde bulgu varsa çıkış kodu 1")
```

`main` fonksiyonunu şu hâliyle değiştir; `report` de çağrı yapmayan komutlar arasında:

```python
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
```

Kodda dikkat etmen gereken iki nokta var. Kapı satırı standart hataya (`stderr`) yazılır: `--format json --fail-on high` birlikte verildiğinde standart çıktı yalnızca JSON taşır ve başka bir araca borulanabilir. `blocking_findings`, önem sırasını Adım 3'teki `severity_rank` ile hesaplar; `critical` en küçük sıradır, bu yüzden "eşikte ya da daha ciddi" koşulu `<=` ile yazılır.

**Çalıştır:**

```bash
python calisma/reviewer.py report sonuclar/03_karisik.json --format md
python calisma/reviewer.py report sonuclar/03_karisik.json --fail-on high
echo $?
```

Windows PowerShell'de son komut yerine `echo $LASTEXITCODE` yaz.

**Beklenen çıktı:** `--format md` bir başlık (`### Otomatik code review: ...`), özet, önem sırasıyla bulgular ve önerileri, en altta model ve maliyet satırını içeren bir Markdown metni basar. Bu komut API'ye gitmez.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/reviewer.py report sonuclar/03_karisik.json --format md
### Otomatik code review: DEĞİŞİKLİK İSTE

Geciken gönderileri müşteri unvanıyla listeleyen bir rapor fonksiyonu ve olayları imzalı olarak müşteri webhook adresine gönderen bir bildirim fonksiyonu ekleniyor.

**1. KRİTİK · güvenlik** · `kargo/webhook.py:12`

WEBHOOK_IMZA_ANAHTARI koda yazılmış; depo erişimi olan herkes imzaları taklit edebilir.

Öneri: Anahtarı koddan sil, ifşa olduğu için rotasyona sok ve çalışma anında oku: imza_hesapla(govde, kargo.ayarlar.gizli("WEBHOOK_IMZA_ANAHTARI"))

**2. YÜKSEK · hata yönetimi** · `kargo/webhook.py:32`

Dış servis çağrısında timeout yok; yanıt vermeyen webhook adresi çağıranı süresiz bloklar.

Öneri: timeout ekle: requests.post(url, data=govde, headers=..., timeout=5)

**3. YÜKSEK · hata yönetimi** · `kargo/webhook.py:34`

except Exception hatayı loglamadan yutuyor; bildirim neden başarısız oldu bilinemez.

Öneri: Yalnızca requests.RequestException yakala, logla ve False dön: except requests.RequestException: logger.warning("Webhook gönderilemedi: takip_no=%s olay=%s", gonderi["takip_no"], olay, exc_info=True); return False

**4. ORTA · test** · `kargo/raporlar.py:15`

Yeni public fonksiyon gecikme_raporu testsiz geliyor.

Öneri: tests/test_raporlar.py dosyasına, geciken ve geciken olmayan gönderilerle gecikme_gun değerini doğrulayan bir test ekle.

**5. ORTA · performans** · `kargo/raporlar.py:25`

Döngü içinde her gönderi için ayrı müşteri sorgusu çalışıyor (N+1).

Öneri: Tek sorguda JOIN kullan: SELECT g.takip_no, g.tahmini_teslim, m.unvan FROM gonderiler g JOIN musteriler m ON m.id = g.musteri_id WHERE g.tahmini_teslim < %s AND g.durum != 'teslim_edildi'

**6. ORTA · test** · `kargo/webhook.py:27`

Yeni public fonksiyon bildirim_gonder testsiz geliyor.

Öneri: tests/test_webhook.py dosyasına requests.post'u mocklayan testler ekle: başarılı yanıtta True, 500 yanıtta False ve ağ hatasında False.

<sub>Claude Sonnet 5.5 · $0,031 · iş kurallarıyla elenen bulgu: 1</sub>
```

`--fail-on high`, karışık PR'daki bir kritik ve iki yüksek bulgu yüzünden çıkış kodu 1 ile biter; kapı satırı kaç bulgunun eşiği aştığını söyler.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/reviewer.py report sonuclar/03_karisik.json --fail-on high
Diff: diffler/03_karisik.diff  |  Model: Claude Sonnet 5.5

Özet: Geciken gönderileri müşteri unvanıyla listeleyen bir rapor fonksiyonu ve olayları imzalı
olarak müşteri webhook adresine gönderen bir bildirim fonksiyonu ekleniyor.

1. [KRİTİK] güvenlik  ·  kargo/webhook.py:12
   WEBHOOK_IMZA_ANAHTARI koda yazılmış; depo erişimi olan herkes imzaları taklit edebilir.
   Öneri: Anahtarı koddan sil, ifşa olduğu için rotasyona sok ve çalışma anında oku:
   imza_hesapla(govde, kargo.ayarlar.gizli("WEBHOOK_IMZA_ANAHTARI"))

2. [YÜKSEK] hata yönetimi  ·  kargo/webhook.py:32
   Dış servis çağrısında timeout yok; yanıt vermeyen webhook adresi çağıranı süresiz bloklar.
   Öneri: timeout ekle: requests.post(url, data=govde, headers=..., timeout=5)

3. [YÜKSEK] hata yönetimi  ·  kargo/webhook.py:34
   except Exception hatayı loglamadan yutuyor; bildirim neden başarısız oldu bilinemez.
   Öneri: Yalnızca requests.RequestException yakala, logla ve False dön: except
   requests.RequestException: logger.warning("Webhook gönderilemedi: takip_no=%s olay=%s",
   gonderi["takip_no"], olay, exc_info=True); return False

4. [ORTA] test  ·  kargo/raporlar.py:15
   Yeni public fonksiyon gecikme_raporu testsiz geliyor.
   Öneri: tests/test_raporlar.py dosyasına, geciken ve geciken olmayan gönderilerle gecikme_gun
   değerini doğrulayan bir test ekle.

5. [ORTA] performans  ·  kargo/raporlar.py:25
   Döngü içinde her gönderi için ayrı müşteri sorgusu çalışıyor (N+1).
   Öneri: Tek sorguda JOIN kullan: SELECT g.takip_no, g.tahmini_teslim, m.unvan FROM gonderiler g
   JOIN musteriler m ON m.id = g.musteri_id WHERE g.tahmini_teslim < %s AND g.durum !=
   'teslim_edildi'

6. [ORTA] test  ·  kargo/webhook.py:27
   Yeni public fonksiyon bildirim_gonder testsiz geliyor.
   Öneri: tests/test_webhook.py dosyasına requests.post'u mocklayan testler ekle: başarılı yanıtta
   True, 500 yanıtta False ve ağ hatasında False.

Karar: DEĞİŞİKLİK İSTE  |  6 bulgu: 1 KRİTİK, 2 YÜKSEK, 3 ORTA
İş kuralları: 1 bulgu elendi
  - kargo/webhook.py:23 (güvenlik): 23. satır bu diff'te eklenmiş bir satır değil
Claude Sonnet 5.5  |  girdi 5.879 token, çıktı 1.932 token  |  $0,031
Kalite kapısı (--fail-on high): 3 bulgu bu eşikte ya da üstünde, çıkış kodu 1
```

**Kontrol noktası:** Aynı dosyayla `--fail-on critical` ve `--fail-on low` için çıkış kodunu önce tahmin et, sonra çalıştırıp `echo $?` ile doğrula. Ardından `python calisma/reviewer.py report sonuclar/03_karisik.json --format json --fail-on high | python -m json.tool` çalıştır: JSON bozulmadan ayrıştırılıyor mu, kapı satırı nerede görünüyor?

**Yaygın hatalar:**

- `Hata: ...: review komutunun yazdığı bir sonuç dosyası değil.` mesajı, `report` komutuna başka bir JSON verdiğini gösterir.
- PowerShell'de `$?` çıkış kodunu değil başarılı/başarısız bilgisini (`True`/`False`) verir; kodu görmek için `$LASTEXITCODE` kullan.

**Bitirdiğinde:** Dosyan [`cozum/adim_6.py`](cozum/adim_6.py) ile aynı işi yapıyor olmalı.

<a id="adim-7"></a>

## Adım 7 — Tutarlılık ölçümü

**Ne yapacaksın:** Aynı diff'i birkaç kez inceleyip bulguları kimliklerine (dosya, satır, kategori) göre eşleyen `consistency` komutunu yazacaksın. Komut her bulgunun kaç çalıştırmada bulunduğunu, önem derecesinin değişip değişmediğini ve kararların dağılımını gösterecek.

**Neden:** Ders 1.5'te aynı girdinin farklı çıktılar üretebildiğini gördün; bu projede sampling parametresi kullanılmıyor, dalgalanma modelin kendi doğasından geliyor. Ders 2.6 §2'deki baseline ilkesi bu adımın gerekçesi: bir prompt değişikliğinden sonra bir bulgunun kaybolması, o bulgu zaten her çalıştırmada çıkmıyorsa değişikliğin etkisi olmayabilir. "Farklı" ile "daha iyi"yi ayırmak için önce aynı prompt'un kendi içindeki dalgalanmasını bilmen gerekir. Ders 2.7 §2'deki çok boyutlu metrik fikrini de uyguluyorsun: "doğru mu?" yerine iki ölçü, kararlı bulgu oranı ve önem derecesi sapması. Bulgu kimliği, iş kuralı kapısındaki tekrar kuralıyla aynı üçlü; projede tek bir tanım var. Tekrarlı ölçüm çağrı sayısını çarptığı için ucuz modelle (Haiku 5.5) yapılıyor.

`blocking_findings` fonksiyonunun altına gruplayıcıyı, `fmt_usd` fonksiyonunun altına yüzde biçimlendiricisini, `wrap_text` fonksiyonunun altına tablo yardımcısını ekle:

```python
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
```

```python
def fmt_pct(ratio: float) -> str:
    return f"%{round(ratio * 100)}"
```

```python
def print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [max(len(str(cell)) for cell in column) for column in zip(headers, *rows)]
    for cells in [headers, ["-" * w for w in widths], *rows]:
        print("  ".join(str(cell).ljust(widths[i]) for i, cell in enumerate(cells)).rstrip())
```

`render_markdown` fonksiyonunun altına tutarlılık tablosunu, `cmd_report` fonksiyonunun altına `consistency` komutunu ekle:

```python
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
```

```python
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
```

`build_parser` içinde `return parser` satırının üstüne `consistency` alt komutunu ekle:

```python

    p_consistency = sub.add_parser("consistency", help="Aynı diff'i birkaç kez inceleyip bulguların kararlılığını ölç (ücretli)")
    p_consistency.add_argument("diff", help="Unified diff dosyası")
    p_consistency.add_argument("--repeat", type=int, default=3, help="İnceleme sayısı (varsayılan: 3)")
    p_consistency.add_argument("--model", help="Model anahtarı (varsayılan: pricing.yaml > varsayilan_model)")
    p_consistency.add_argument("--no-examples", action="store_true", help="Few-shot örneklerini system prompt'a ekleme")
```

`main` fonksiyonunu son hâliyle değiştir:

```python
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
```

Kodda dikkat etmen gereken iki nokta var. `cmd_consistency` her çalıştırmada aynı system prompt'u kullanır ve bulguları önce iş kuralı kapısından geçirir; diff dışı bir bulgu kararsızlık sayılmaz, zaten elenir. `group_findings`, satır numarası bir kaymış aynı sorunu iki ayrı bulgu sayar; bu ölçümün bilinen bir sınırı ve proje sayfasındaki genişletme fikirlerinden birinin konusu.

**Çalıştır:**

```bash
python calisma/reviewer.py consistency diffler/03_karisik.diff --repeat 3 --model haiku-5-5
```

**Beklenen çıktı:** Her çalıştırma için bulgu sayısı ve karar, ardından bir tablo: her bulgunun konumu, kategorisi, kaç çalıştırmada bulunduğu (`3/3`, `1/3` ...) ve verilen önem dereceleri. Tablonun altında kararlı bulgu oranı, önem derecesi değişen bulgu sayısı, karar dağılımı ve toplam maliyet yer alır. Aşağıdaki ölçümde üç çalıştırma 5, 8 ve 6 bulgu üretti. Beş bulgu (koda yazılmış anahtar, zaman aşımı, yutulan hata, N+1 sorgu, eksik test) her seferinde bulundu; N+1 bulgusu bir çalıştırmada YÜKSEK, diğerlerinde ORTA işaretlendi; dört bulgu yalnızca bir kez çıktı. Karar üç çalıştırmada da aynıydı ve üç çağrı toplam yarım sentin altında kaldı.

Referans çözümle alınmış çıktı (token sayıları metne, modele ve tokenizer sürümüne göre küçük farklar gösterebilir; yapı ve etiketler aynı olmalı):

```text
$ python calisma/reviewer.py consistency diffler/03_karisik.diff --repeat 3 --model haiku-5-5
Diff: diffler/03_karisik.diff  |  Model: Claude Haiku 5.5  |  3 çalıştırma

Çalıştırma 1: 5 bulgu, karar DEĞİŞİKLİK İSTE
Çalıştırma 2: 8 bulgu, karar DEĞİŞİKLİK İSTE
Çalıştırma 3: 6 bulgu, karar DEĞİŞİKLİK İSTE

Konum                 Kategori       Bulundu  Önem
--------------------  -------------  -------  -------------
kargo/raporlar.py:15  test           3/3      ORTA
kargo/raporlar.py:25  performans     3/3      YÜKSEK / ORTA
kargo/webhook.py:12   güvenlik       3/3      KRİTİK
kargo/webhook.py:32   hata yönetimi  3/3      YÜKSEK
kargo/webhook.py:34   hata yönetimi  3/3      YÜKSEK
kargo/raporlar.py:18  doğruluk       1/3      ORTA
kargo/raporlar.py:25  doğruluk       1/3      ORTA
kargo/raporlar.py:29  doğruluk       1/3      ORTA
kargo/webhook.py:27   test           1/3      ORTA

Kararlı bulgu: 5/9 (%56) her çalıştırmada bulundu  |  önem derecesi değişen bulgu: 1
Karar: DEĞİŞİKLİK İSTE 3/3
3 çağrı, toplam $0,0045
```

**Kontrol noktası:** Aynı komutu `--no-examples` ile çalıştır ve iki tabloyu karşılaştır: kararlı bulgu oranı değişti mi? Bu, bir prompt değişikliğinin etkisini ölçmenin en küçük hâli; Ders 2.6 §4'teki A/B karşılaştırmasının ilk adımı. Tek bir üçlü ölçümün de dalgalanabileceğini unutma: farkı yorumlamadan önce aynı karşılaştırmayı bir kez daha yap.

**Yaygın hatalar:**

- `Hata: --repeat en az 2 olmalı` mesajı, tek çalıştırmayla tutarlılık ölçülemeyeceğini hatırlatır.
- Aynı sorun tabloda iki satırda görünüyorsa (ör. `:30` ve `:32`), model sorunu bir çalıştırmada farklı bir satıra bağlamıştır; kimlik satır numarasını içerdiği için bunlar ayrı bulgu sayılır.

**Bitirdiğinde:** Dosyan [`cozum/reviewer.py`](cozum/reviewer.py) ile aynı işi yapıyor olmalı.

<a id="takildiginda"></a>

## Takıldığında

- **Ara sürümle karşılaştır.** Her adımın sonunda dosyanın ulaşması gereken hâl `cozum/adim_N.py` dosyasında. Farkı görmek için: `diff calisma/reviewer.py cozum/adim_4.py` (Windows: `fc calisma\reviewer.py cozum\adim_4.py`)
- **Ara sürümden devam et.** Dosyan bozulduysa o adımın ara sürümünü kopyalayıp oradan ilerleyebilirsin: `cp cozum/adim_4.py calisma/reviewer.py`
- **Satırın nedenini oku.** [`kod-rehberi-yan-yana.html`](kod-rehberi-yan-yana.html) tam çözümün her parçasının karşısında açıklamasını gösterir; [`kod-rehberi.html`](kod-rehberi.html) `review`, `report` ve `consistency` komutlarının kodda hangi fonksiyonlardan geçtiğini adım adım izletir.
- **Parametreleri hatırla.** [`demo.html`](demo.html) sayfasının "Parametreler" sekmesi tüm komutları ve seçenekleri örnekleriyle açıklar; aynı listeyi `python calisma/reviewer.py review --help` ile terminalde de görebilirsin.
- **Çağrı yapmadan dene.** `sonuclar/01_sql_injection.json` dosyası repoda gerçek bir ölçümle gelir; `report` komutunu API anahtarı olmadan bu dosyayla deneyebilirsin. `prompt` komutu da hiç çağrı yapmaz.

Projeyi bitirdiğinde platformdaki proje sayfasının "Kontrol noktaları" listesini gözden geçir; listedeki her madde projenin bir isterine karşılık gelir.
