"""Ara sürümleri tam çözümden türetir (yönerge §5.2: ara sürümler elle yazılmaz).

Kullanım (repo kökünden):  python _pipeline/projeler/otomatik-code-reviewer/ara_surum_uret.py
Son adımdan geriye doğru gidilir: her adımda o adımın eklediği fonksiyonlar, sabitler, import'lar ve parser
satırları çıkarılır; değişen tanımlar adıma özgü hâlleriyle değiştirilir. Çıktı: cozum/adim_1.py … adim_6.py
"""

import ast
import re
from pathlib import Path

KLASOR = Path(__file__).resolve().parents[3] / "otomatik-code-reviewer"
TAM = KLASOR / "cozum" / "reviewer.py"

DOCSTRINGS = {
    6: '''"""Otomatik code reviewer — Adım 6: PR yorumu ve kalite kapısı.

report komutu kayıtlı bir incelemeyi terminalde, PR yorumu olarak (Markdown) ya da JSON olarak gösterir;
--fail-on ile CI'da kalite kapısı olarak çalışır.

Kullanım:
    python calisma/reviewer.py report sonuclar/01_sql_injection.json --format md
    python calisma/reviewer.py report sonuclar/01_sql_injection.json --fail-on high
"""''',
    5: '''"""Otomatik code reviewer — Adım 5: few-shot örnekleri.

System prompt'un sonuna, ornekler/ klasöründeki doğrulanmış örnekler <examples> bloğu olarak eklenir.

Kullanım:
    python calisma/reviewer.py prompt --diff diffler/03_karisik.diff
    python calisma/reviewer.py review diffler/03_karisik.diff
    python calisma/reviewer.py review diffler/03_karisik.diff --no-examples
"""''',
    4: '''"""Otomatik code reviewer — Adım 4: diff ayrıştırma ve iş kuralı kapısı.

Diff modele satır numaralı gönderilir; dönen bulgular diff'e karşı doğrulanır, diff dışına taşanlar elenir.

Kullanım:
    python calisma/reviewer.py prompt --diff diffler/03_karisik.diff
    python calisma/reviewer.py review diffler/03_karisik.diff
"""''',
    3: '''"""Otomatik code reviewer — Adım 3: şemaya bağlı çıktı.

İnceleme, output_config.format ile API'ye verilen JSON şemasına uyar; bulgular tablo hâlinde basılır
ve JSON dosyasına kaydedilir.

Kullanım:
    python calisma/reviewer.py review diffler/03_karisik.diff
"""''',
    2: '''"""Otomatik code reviewer — Adım 2: beş katmanlı system prompt.

İnceleme beş katmanlı bir system prompt ve ekibin standartlar dosyasıyla yapılır; prompt komutu modele
giden system prompt'u gösterir.

Kullanım:
    python calisma/reviewer.py prompt
    python calisma/reviewer.py review diffler/01_sql_injection.diff
"""''',
    1: '''"""Otomatik code reviewer — Adım 1: ilk inceleme çağrısı.

review komutu bir git diff'ini okur, Claude'a inceletir ve serbest metin yanıtı token sayıları ve
maliyetiyle birlikte gösterir.

Kullanım:
    python calisma/reviewer.py review diffler/01_sql_injection.diff
    git diff | python calisma/reviewer.py review -
"""''',
}

# Her adımda çıkarılacak üst düzey tanımlar. Adım N dosyası = adım N+1 dosyası − CIKAR[N].
CIKAR = {
    6: ["group_findings", "fmt_pct", "print_table", "print_consistency", "cmd_consistency"],
    5: ["load_record", "blocking_findings", "render_markdown", "cmd_report"],
    4: ["DEFAULT_EXAMPLES_PATH", "load_examples", "format_examples"],
    3: ["HUNK_RE", "walk_diff", "number_diff", "parse_diff", "apply_rules", "enforce_verdict"],
    2: ["DEFAULT_RESULTS_DIR", "CATEGORY_LABELS", "SEVERITY_LABELS", "VERDICT_LABELS", "FINDING_SCHEMA",
        "REVIEW_SCHEMA", "request_review", "parse_review", "severity_rank", "sort_findings", "wrap_text",
        "print_review", "result_path", "save_record", "shown"],
    1: ["DEFAULT_STANDARDS_PATH", "PERSONA", "GOAL", "CONTEXT", "CONSTRAINTS", "OUTPUT_FORMAT", "SYSTEM_LAYERS",
        "load_standards", "build_system_prompt", "system_prompt_for", "cmd_prompt"],
}

IMPORT_CIKAR = {3: ["import re"], 2: ["import json", "import textwrap", "from datetime import datetime"]}

# build_parser içinden çıkarılacak satırlar: 'p_x' ise blok (p_x = sub.add_parser ... boş satıra kadar)
PARSER_CIKAR = {
    6: ["p_consistency"],
    5: ["p_report"],
    4: ['parser.add_argument("--examples"', 'p_prompt.add_argument("--no-examples"', 'p_review.add_argument("--no-examples"'],
    3: ['p_prompt.add_argument("--diff"'],
    2: ['p_review.add_argument("--out"'],
    1: ['sub.add_parser("prompt"', 'parser.add_argument("--standards"'],
}

# Adıma özgü hâller: {adım: {ad: kaynak}}. Adım N dosyasında ad, bu kaynakla değiştirilir.
MAIN_7 = None  # tam çözümden okunur

REVIEW_REQUEST_1 = '''# Her inceleme isteğinin user mesajı. {diff}, diff metniyle değiştirilir.
REVIEW_REQUEST = """<diff> etiketleri arasındaki pull request değişikliğini incele.

<diff>
{diff}
</diff>"""'''

OUTPUT_FORMAT_2 = '''# Şema olmadığı için Format katmanı çıktının yapısını metinle tarif eder.
OUTPUT_FORMAT = """Yanıtını Türkçe ve şu yapıda ver; giriş ya da kapanış cümlesi ekleme:
Özet: <değişikliğin ne yaptığı, tek cümle>
Bulgular:
- [ÖNEM] dosya:satır (kategori) — sorun. Öneri: düzeltme.
Karar: ONAYLA, DEĞİŞİKLİK İSTE ya da TARTIŞ
ÖNEM şunlardan biri olmalı: KRİTİK, YÜKSEK, ORTA, DÜŞÜK. Kategori: güvenlik, hata yönetimi, performans, doğruluk, okunabilirlik ya da test. Sorun yoksa "Bulgular: yok" yaz."""'''

CALL_MODEL_1 = '''def call_model(client, model: dict, system: str | None, user: str, max_tokens: int) -> dict:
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
    }'''

CMD_REVIEW_1 = '''def cmd_review(args, client, pricing: dict) -> int:
    model = select_model(pricing, args.model)
    diff_text = read_diff(args.diff)
    result = call_model(client, model, None, REVIEW_REQUEST.replace("{diff}", diff_text), MAX_TOKENS)
    print(result["text"])
    print()
    print(fmt_usage(result, model))
    return 0'''

CMD_REVIEW_2 = CMD_REVIEW_1.replace("call_model(client, model, None,", "call_model(client, model, system_prompt_for(args),")

CMD_REVIEW_3 = '''def cmd_review(args, client, pricing: dict) -> int:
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
    return 0'''

REQUEST_REVIEW_3 = '''def request_review(client, model: dict, system: str, diff_text: str) -> tuple[dict, dict]:
    """İncelemeyi şemaya bağlı JSON olarak ister; çözülmüş incelemeyi ve çağrı bilgisini döndürür."""
    user = REVIEW_REQUEST.replace("{diff}", diff_text)
    result = call_model(client, model, system, user, MAX_TOKENS, REVIEW_SCHEMA)
    return parse_review(result), result'''

BUILD_SYSTEM_PROMPT_2 = '''def build_system_prompt(standards: str) -> str:
    """Beş katmanı başlıklarıyla birleştirir; standartlar Bağlam katmanına girer."""
    parts = [f"# {name}\\n{text.replace('{standards}', standards)}" for name, text in SYSTEM_LAYERS]
    return "\\n\\n".join(parts)'''

SYSTEM_PROMPT_FOR_2 = '''def system_prompt_for(args) -> str:
    """Komut satırı seçeneklerine göre system prompt'u kurar."""
    return build_system_prompt(load_standards(args.standards))'''

CMD_PROMPT_2 = '''def cmd_prompt(args) -> int:
    system = system_prompt_for(args)
    print(system)
    print()
    print(f"System prompt: {len(SYSTEM_LAYERS)} katman, {fmt_int(len(system))} karakter")
    return 0'''

CMD_PROMPT_4 = '''def cmd_prompt(args) -> int:
    system = system_prompt_for(args)
    print(system)
    if args.diff:
        print()
        print("-" * 30 + " user mesajı " + "-" * 30)
        print(REVIEW_REQUEST.replace("{diff}", number_diff(read_diff(args.diff))))
    print()
    print(f"System prompt: {len(SYSTEM_LAYERS)} katman, {fmt_int(len(system))} karakter")
    return 0'''

# print_review'un 3. adım hâli: iş kuralı ve uyarı satırları yok
PRINT_REVIEW_SIL_3 = '''    rejected = record.get("elenen", [])
    print(f"İş kuralları: {len(rejected)} bulgu elendi" if rejected else "İş kuralları: elenen bulgu yok")
    for row in rejected:
        finding = row["finding"]
        print(f"  - {finding['file']}:{finding['line']} ({CATEGORY_LABELS[finding['category']]}): {row['reason']}")
    if record.get("uyari"):
        print(f"Uyarı: {record['uyari']}")
'''


def tanim_araliklari(kaynak: str) -> dict[str, tuple[int, int]]:
    """Üst düzey tanım adı → (ilk satır, son satır); sabitlerde üstteki yorum satırları dahil (1 tabanlı)."""
    satirlar = kaynak.split("\n")
    sonuc = {}
    for dugum in ast.parse(kaynak).body:
        if isinstance(dugum, ast.FunctionDef):
            sonuc[dugum.name] = (dugum.lineno, dugum.end_lineno)
        elif isinstance(dugum, ast.Assign):
            bas = dugum.lineno
            while bas > 1 and satirlar[bas - 2].startswith("#") and not satirlar[bas - 2].startswith("# ----"):
                bas -= 1
            for hedef in dugum.targets:
                for ad in (getattr(hedef, "id", None),) if not isinstance(hedef, ast.Tuple) else (e.id for e in hedef.elts):
                    if ad:
                        sonuc[ad] = (bas, dugum.end_lineno)
    return sonuc


def sil(kaynak: str, adlar: list[str]) -> str:
    araliklar = tanim_araliklari(kaynak)
    satirlar = kaynak.split("\n")
    silinecek = set()
    for ad in adlar:
        a, b = araliklar[ad]
        silinecek.update(range(a - 1, b))
        # Grubun içindeki bir tanım (üstü boş değil) silinirken alttaki boş satır grubu ayırdığı için kalır.
        k = b if a < 2 or not satirlar[a - 2].strip() else len(satirlar)
        while k < len(satirlar) and not satirlar[k].strip():
            silinecek.add(k)
            k += 1
    return "\n".join(s for i, s in enumerate(satirlar) if i not in silinecek)


def degistir(kaynak: str, ad: str, yeni: str) -> str:
    a, b = tanim_araliklari(kaynak)[ad]
    satirlar = kaynak.split("\n")
    return "\n".join(satirlar[: a - 1] + yeni.split("\n") + satirlar[b:])


def parser_sil(kaynak: str, baslangiclar: list[str]) -> str:
    a, b = tanim_araliklari(kaynak)["build_parser"]
    satirlar = kaynak.split("\n")
    govde = satirlar[a - 1: b]
    for bas in baslangiclar:
        if bas.startswith("p_") and "add_argument" not in bas:
            i = next(k for k, s in enumerate(govde) if s.strip().startswith(bas + " = "))
            j = i
            while j < len(govde) and govde[j].strip().startswith(bas):
                j += 1
            del govde[i - 1: j]
        elif bas.startswith("sub.add_parser"):
            i = next(k for k, s in enumerate(govde) if s.strip().startswith(bas))
            del govde[i - 1: i + 1]
        else:
            once = len(govde)
            govde = [s for s in govde if not s.strip().startswith(bas)]
            assert len(govde) == once - 1, bas
    return "\n".join(satirlar[: a - 1] + govde + satirlar[b:])


def bos_bolumleri_temizle(kaynak: str) -> str:
    """İçi boşalan bölüm başlıklarını (# ---- / # Ad / # ----) kaldırır."""
    desen = re.compile(r"# -{10,}\n# [^\n]+\n# -{10,}\n\n+(?=# -{10,}\n# )")
    kaynak = desen.sub("", kaynak)
    kaynak = re.sub(r"\n+(# -{10,}\n# )", r"\n\n\n\1", kaynak)
    return re.sub(r"\n{4,}", "\n\n\n", kaynak)


def docstring_degistir(kaynak: str, yeni: str) -> str:
    son = ast.parse(kaynak).body[0].end_lineno
    return "\n".join([yeni] + kaynak.split("\n")[son:])


def main():
    kod = TAM.read_text(encoding="utf-8")
    main_tam = "\n".join(kod.split("\n")[slice(*(lambda a, b: (a - 1, b))(*tanim_araliklari(kod)["main"]))])
    main_6 = main_tam.replace(', "consistency": cmd_consistency', "")
    main_5 = main_6.replace(', "report": cmd_report', "")
    main_1 = main_5.replace('''        offline = {"prompt": cmd_prompt}
        if args.command in offline:
            return offline[args.command](args)

''', "")
    assert main_tam != main_6 != main_5 != main_1
    degisenler = {
        6: {"main": main_6},
        5: {"main": main_5},
        4: {"build_system_prompt": BUILD_SYSTEM_PROMPT_2, "system_prompt_for": SYSTEM_PROMPT_FOR_2, "cmd_prompt": CMD_PROMPT_4},
        3: {"REVIEW_REQUEST": REVIEW_REQUEST_1, "request_review": REQUEST_REVIEW_3, "cmd_review": CMD_REVIEW_3,
            "cmd_prompt": CMD_PROMPT_2},
        2: {"OUTPUT_FORMAT": OUTPUT_FORMAT_2, "call_model": CALL_MODEL_1, "cmd_review": CMD_REVIEW_2},
        1: {"cmd_review": CMD_REVIEW_1, "main": main_1},
    }
    for adim in range(6, 0, -1):
        kod = sil(kod, CIKAR[adim])
        for satir in IMPORT_CIKAR.get(adim, []):
            assert satir + "\n" in kod, satir
            kod = kod.replace(satir + "\n", "")
        kod = parser_sil(kod, PARSER_CIKAR.get(adim, []))
        for ad, yeni in degisenler.get(adim, {}).items():
            kod = degistir(kod, ad, yeni)
        if adim == 3:
            assert PRINT_REVIEW_SIL_3 in kod
            kod = kod.replace(PRINT_REVIEW_SIL_3, "")
        if adim == 3:
            # prompt komutunun 4. adıma kadar seçeneği yok; alt parser bir değişkene atanmaz
            kod = kod.replace('    p_prompt = sub.add_parser("prompt"', '    sub.add_parser("prompt"')
        if adim == 2:
            kod = kod.replace("# Prompt'lar ve şema\n", "# Prompt'lar\n")
        kod = bos_bolumleri_temizle(docstring_degistir(kod, DOCSTRINGS[adim]))
        hedef = KLASOR / "cozum" / f"adim_{adim}.py"
        hedef.write_text(kod.rstrip("\n") + "\n", encoding="utf-8", newline="\n")
        print(f"Yazıldı: {hedef.relative_to(KLASOR)} ({len(kod.splitlines())} satır)")


if __name__ == "__main__":
    main()
