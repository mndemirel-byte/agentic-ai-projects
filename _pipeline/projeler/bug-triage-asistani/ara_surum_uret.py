"""Ara sürümleri tam çözümden türetir (yönerge §5.2: ara sürümler elle yazılmaz).

Kullanım (repo kökünden):  python _pipeline/projeler/bug-triage-asistani/ara_surum_uret.py
Son adımdan geriye doğru gidilir: her adımda o adımın eklediği sınıflar, fonksiyonlar, sabitler, import'lar ve
parser satırları çıkarılır; değişen tanımlar adıma özgü hâlleriyle değiştirilir. Çıktı: cozum/adim_1.py … adim_6.py
"""

import ast
import re
from pathlib import Path

KLASOR = Path(__file__).resolve().parents[3] / "bug-triage-asistani"
TAM = KLASOR / "cozum" / "triage.py"

DOCSTRINGS = {
    6: '''"""Bug triage asistanı — Adım 6: iki adımlı zincir.

Adım A rapordaki olguları çıkarır, Adım B yalnızca bu olgulara bakarak karar verir. İki adım da kendi kapısından
geçer; sonuç sonuclar/ klasörüne kaydedilir.

Kullanım:
    python calisma/triage.py schema
    python calisma/triage.py triage raporlar/05_webhook_tekrar.md
"""''',
    5: '''"""Bug triage asistanı — Adım 5: yedek model ve devir sözleşmesi.

Denemeler tükenince yedek model aynı konuşmayla bir kez dener; o da geçemezse araç yapılandırılmış bir devir
sözleşmesi basar ve çıkış kodu 3 ile biter.

Kullanım:
    python calisma/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0
    python calisma/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0 --no-fallback
"""''',
    4: '''"""Bug triage asistanı — Adım 4: yeniden deneme döngüsü.

Doğrulamadan geçemeyen yanıtın hataları modele geri beslenir ve karar yeniden istenir; her deneme gate loguna
yazılır.

Kullanım:
    python calisma/triage.py triage raporlar/01_iptal_hatasi.md
    python calisma/triage.py triage raporlar/01_iptal_hatasi.md --max-retries 0
"""''',
    3: '''"""Bug triage asistanı — Adım 3: ekip verisi ve iş kuralları.

Ekip özeti prompt'a girer; karar, ekip.yaml'a karşı Pydantic validator'larıyla denetlenir. Kurala uymayan yanıt
ekrana hatalarıyla basılır ve komut çıkış kodu 3 ile biter.

Kullanım:
    python calisma/triage.py schema
    python calisma/triage.py triage raporlar/01_iptal_hatasi.md
    python calisma/triage.py triage raporlar/01_iptal_hatasi.md --no-rules
"""''',
    2: '''"""Bug triage asistanı — Adım 2: Pydantic şeması ve structured outputs.

Karar, Triage modelinden üretilen JSON şemasına bağlı gelir (output_config.format) ve Pydantic ile yeniden
doğrulanır; schema komutu modele giden şemayı gösterir.

Kullanım:
    python calisma/triage.py schema
    python calisma/triage.py triage raporlar/01_iptal_hatasi.md
"""''',
    1: '''"""Bug triage asistanı — Adım 1: ilk triage çağrısı.

triage komutu bir hata raporunu okur, Claude'dan kararı JSON olarak ister ve dönen metnin çözülebilir bir JSON olup
olmadığını, istenen alanları taşıyıp taşımadığını gösterir.

Kullanım:
    python calisma/triage.py triage raporlar/01_iptal_hatasi.md
"""''',
}

# Her adımda çıkarılacak üst düzey tanımlar. Adım N dosyası = adım N+1 dosyası − CIKAR[N].
CIKAR = {
    6: ["load_records", "load_labels", "LABEL_FIELDS", "step_runs", "summarize", "label_agreement", "fmt_pct",
        "batch_row", "print_summary", "print_agreement", "save_records", "cmd_batch", "cmd_report"],
    5: ["DEFAULT_RESULTS_DIR", "Facts", "EXTRACT_SYSTEM", "FACTS_REQUEST", "extract_facts", "decide", "triage_report",
        "STEP_TITLES", "print_facts", "print_record", "new_record", "result_path", "save_record", "shown"],
    4: ["step_models", "failure", "print_failure"],
    3: ["DEFAULT_MAX_RETRIES", "FEEDBACK", "run_step", "STATUS_LABELS", "print_attempts", "print_total"],
    2: ["DEFAULT_TEAM_PATH", "EXIT_NEEDS_HUMAN", "P0_IMPACTS", "RULES", "rules_team", "load_team", "owners",
        "availability_problem", "available_owners", "team_summary", "format_errors"],
    1: ["IMPACT_LABELS", "COMPONENT_LABELS", "Triage", "SCHEMAS", "STOP_REASONS", "StepStopped", "parse_reply",
        "wrap_text", "print_table", "schema_rows", "print_triage", "cmd_schema"],
}

IMPORT_CIKAR = {
    6: ["from collections import Counter"],
    5: ["from datetime import datetime"],
    1: ["import textwrap", "from typing import Literal", "from anthropic import transform_schema",
        "from pydantic import BaseModel, Field"],
}
IMPORT_DEGISTIR = {
    2: ("from pydantic import BaseModel, Field, ValidationError, ValidationInfo, field_validator",
        "from pydantic import BaseModel, Field"),
}

# (fonksiyon, [silinecek satır başlangıçları]). 'p_x' ise blok (p_x = sub.add_parser ... ve devamı, üstteki boş satırla).
SATIR_CIKAR = {
    6: [("build_parser", ["p_batch", "p_report"])],
    5: [("build_parser", ['p_triage.add_argument("--out"'])],
    4: [("add_run_options", ['parser.add_argument("--no-fallback"'])],
    3: [("add_run_options", ['parser.add_argument("--max-retries"'])],
    2: [("add_run_options", ['parser.add_argument("--no-rules"']), ("build_parser", ['parser.add_argument("--team"'])],
    1: [("build_parser", ["p_schema"])],
}

SCHEMAS_5 = '''# schema komutunun gösterdiği şemalar.
SCHEMAS = [("Karar", Triage)]'''

TRIAGE_2 = '''# Triage kararının şeması. Alan sırası düşünme sırasıdır: analysis kararlardan önce gelir (Ders 2.2 §3.3).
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
    duplicate_of: str | None = Field(description="Aynı sorunu anlatan açık işin kimliği; yoksa null.")'''

# Prompt'un 1. ve 2. adım hâlleri, tam çözümdeki metinden türetilir (aynı politika, farklı Ekip/Kurallar bölümü).
EKIP_BLOGU = "# Ekip\n{team}\n\n"
EKIP_KURALLARI = ("- Sorumluyu, bileşenin sahipleri arasından kullanıcı adıyla seç.\n"
                  "- duplicate_of yalnızca yukarıdaki açık işler listesindeki bir kimlik olabilir; listede karşılığı yoksa null.\n")
SEMA_KURALI = "# Kurallar\n- Yanıtın, API'de tanımlı JSON şemasına uyar; her alanın talimatı şemadaki açıklamada."
JSON_FORMATI = """# Format
Yanıtını yalnızca JSON olarak ver. Alanlar: summary (tek cümle), analysis (kısa gerekçe), impact (data_loss, \\
security, outage, degraded, cosmetic), priority (P0, P1, P2, P3), component (mobile_app, web_panel, shipment_api, \\
notifications, payments), estimated_effort (XS, S, M, L, XL), needs_breakdown (true ya da false), suggested_assignee \\
(sorumlunun adı), duplicate_of (aynı sorunu anlatan işin kimliği; yoksa null)."""
PROMPT_YORUMU = {
    2: "# Karar adımının system prompt'u (Ders 2.1 §3 katmanlarının kısa hâli). Çıktının yapısını API'deki şema belirler.",
    1: "# Karar adımının system prompt'u (Ders 2.1 §3 katmanlarının kısa hâli). Çıktının yapısını Format bölümü anlatır.",
}

CALL_MODEL_1 = '''def call_model(client, model: dict, system: str, messages: list[dict], max_tokens: int) -> dict:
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
    }'''

CMD_TRIAGE_1 = '''def cmd_triage(args, client, pricing: dict) -> int:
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
    return 0'''

CMD_TRIAGE_2 = '''def cmd_triage(args, client, pricing: dict) -> int:
    model = select_model(pricing, args.model)
    user = REPORT_REQUEST.replace("{report}", read_report(args.report))
    result = call_model(client, model, TRIAGE_SYSTEM, [{"role": "user", "content": user}], MAX_TOKENS,
                        transform_schema(Triage))
    print_triage(parse_reply(result, Triage).model_dump())
    print(fmt_usage(usage(model, result)))
    return 0'''

CMD_TRIAGE_3 = '''def cmd_triage(args, client, pricing: dict, team: dict) -> int:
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
    return 0'''

CMD_TRIAGE_4 = '''def cmd_triage(args, client, pricing: dict, team: dict) -> int:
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
    return 0 if outcome["ok"] else EXIT_NEEDS_HUMAN'''

CMD_TRIAGE_5 = '''def cmd_triage(args, client, pricing: dict, team: dict) -> int:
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
    return 0 if outcome["ok"] else EXIT_NEEDS_HUMAN'''

RUN_STEP_4 = '''def run_step(client, step: str, model: dict, system: str, user: str, schema_cls, context: dict | None,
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
            feedback = FEEDBACK.replace("{errors}", "\\n".join(f"- {line}" for line in errors))
            messages = messages + [{"role": "assistant", "content": result["text"]},
                                   {"role": "user", "content": feedback}]
            continue
        attempt["durum"] = "gecti"
        return {"ok": True, "value": value, "attempts": attempts}
    return {"ok": False, "reason": "validation_failed", "errors": errors, "attempts": attempts}'''

CMD_SCHEMA_2 = '''def cmd_schema(args) -> int:
    for title, schema_cls in SCHEMAS:
        schema = transform_schema(schema_cls)
        print(f"{title} ({schema_cls.__name__}): output_config.format ile gönderilir, tüm alanlar zorunlu")
        if args.json:
            print(json.dumps(schema, ensure_ascii=False, indent=2))
        else:
            print_table(["Alan", "Tür", "Değerler / kısıt"], schema_rows(schema))
        print()
    return 0'''

# Akıştaki iki bölümün adı erken adımlarda kapsamına göre kısalır.
BOLUM_ADI = {3: [("# Doğrulama ve yeniden deneme\n", "# Doğrulama\n")]}


def tanim_araliklari(kaynak: str) -> dict[str, tuple[int, int]]:
    """Üst düzey tanım adı → (ilk satır, son satır), 1 tabanlı. Sabit ve sınıflarda üstteki yorum satırları dahil."""
    satirlar = kaynak.split("\n")
    sonuc = {}

    def yorumla(bas: int) -> int:
        while bas > 1 and satirlar[bas - 2].startswith("#") and not satirlar[bas - 2].startswith("# ----"):
            bas -= 1
        return bas

    for dugum in ast.parse(kaynak).body:
        if isinstance(dugum, ast.FunctionDef):
            sonuc[dugum.name] = (dugum.lineno, dugum.end_lineno)
        elif isinstance(dugum, ast.ClassDef):
            sonuc[dugum.name] = (yorumla(dugum.lineno), dugum.end_lineno)
        elif isinstance(dugum, ast.Assign):
            for hedef in dugum.targets:
                if getattr(hedef, "id", None):
                    sonuc[hedef.id] = (yorumla(dugum.lineno), dugum.end_lineno)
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


def tanim(kaynak: str, ad: str) -> str:
    a, b = tanim_araliklari(kaynak)[ad]
    return "\n".join(kaynak.split("\n")[a - 1:b])


def satir_sil(kaynak: str, fn: str, baslangiclar: list[str]) -> str:
    """Bir fonksiyonun içinden satırları siler; 'p_x' bir alt parser bloğudur (üstündeki boş satırla birlikte)."""
    a, b = tanim_araliklari(kaynak)[fn]
    satirlar = kaynak.split("\n")
    govde = satirlar[a - 1: b]
    for bas in baslangiclar:
        if bas.startswith("p_") and "add_argument" not in bas:
            i = next(k for k, s in enumerate(govde) if s.strip().startswith(bas + " = "))
            j = i
            while j < len(govde) and (govde[j].strip().startswith(bas) or govde[j].strip().startswith("add_run_options(" + bas)):
                j += 1
            del govde[i - 1: j]
        elif bas.startswith("sub.add_parser"):
            i = next(k for k, s in enumerate(govde) if s.strip().startswith(bas))
            del govde[i: i + 2]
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


def prompt_surumu(kod: str, adim: int) -> str:
    """TRIAGE_SYSTEM'in 2. adım (şemalı, ekipsiz) ve 1. adım (serbest JSON) hâli, tam çözümdeki metinden."""
    metin = tanim(kod, "TRIAGE_SYSTEM")
    govde = metin[metin.index("TRIAGE_SYSTEM = "):]  # üstteki yorum satırları adıma özgüdür
    assert EKIP_BLOGU in govde and EKIP_KURALLARI in govde
    govde = govde.replace(EKIP_BLOGU, "").replace(EKIP_KURALLARI, "")
    if adim == 1:
        assert SEMA_KURALI in govde
        govde = govde.replace(SEMA_KURALI, JSON_FORMATI)
    return PROMPT_YORUMU[adim] + "\n" + govde


def main():
    kod = TAM.read_text(encoding="utf-8")
    main_tam = tanim(kod, "main")
    main_6 = main_tam.replace(', "report": cmd_report', "").replace(', "batch": cmd_batch', "")
    main_2 = (main_6.replace("        team = load_team(Path(args.team))\n", "")
              .replace("return paid[args.command](args, client, pricing, team)",
                       "return paid[args.command](args, client, pricing)"))
    main_1 = (main_2.replace('''        offline = {"schema": cmd_schema}
        if args.command in offline:
            return offline[args.command](args)

''', "").replace('''        paid = {"triage": cmd_triage}
        return paid[args.command](args, client, pricing)''', "        return cmd_triage(args, client, pricing)"))
    assert len({main_tam, main_6, main_2, main_1}) == 4
    triage_3 = tanim(kod, "Triage")
    prompt_2, prompt_1 = prompt_surumu(kod, 2), prompt_surumu(kod, 1)
    degisenler = {
        6: {"main": main_6},
        5: {"SCHEMAS": SCHEMAS_5, "cmd_triage": CMD_TRIAGE_5},
        4: {"run_step": RUN_STEP_4, "cmd_triage": CMD_TRIAGE_4},
        3: {"cmd_triage": CMD_TRIAGE_3},
        2: {"Triage": TRIAGE_2, "TRIAGE_SYSTEM": prompt_2, "cmd_schema": CMD_SCHEMA_2, "cmd_triage": CMD_TRIAGE_2,
            "main": main_2},
        1: {"TRIAGE_SYSTEM": prompt_1, "call_model": CALL_MODEL_1, "cmd_triage": CMD_TRIAGE_1, "main": main_1},
    }
    assert triage_3.startswith("# Triage kararının şeması.")
    for adim in range(6, 0, -1):
        kod = sil(kod, CIKAR[adim])
        for satir in IMPORT_CIKAR.get(adim, []):
            assert satir + "\n" in kod, satir
            kod = kod.replace(satir + "\n", "")
        if adim in IMPORT_DEGISTIR:
            eski, yeni = IMPORT_DEGISTIR[adim]
            assert eski + "\n" in kod, eski
            kod = kod.replace(eski + "\n", yeni + "\n")
        for fn, satirlar in SATIR_CIKAR.get(adim, []):
            kod = satir_sil(kod, fn, satirlar)
        for ad, yeni in degisenler.get(adim, {}).items():
            kod = degistir(kod, ad, yeni)
        for eski, yeni in BOLUM_ADI.get(adim, []):
            kod = kod.replace(eski, yeni)
        kod = bos_bolumleri_temizle(docstring_degistir(kod, DOCSTRINGS[adim]))
        hedef = KLASOR / "cozum" / f"adim_{adim}.py"
        hedef.write_text(kod.rstrip("\n") + "\n", encoding="utf-8", newline="\n")
        print(f"Yazıldı: {hedef.relative_to(KLASOR)} ({len(kod.splitlines())} satır)")


if __name__ == "__main__":
    main()
