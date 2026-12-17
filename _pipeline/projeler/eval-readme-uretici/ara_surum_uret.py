"""Ara sürümleri tam çözümden türetir (yönerge §5.2: ara sürümler elle yazılmaz).

Kullanım (repo kökünden):  python _pipeline/projeler/eval-readme-uretici/ara_surum_uret.py
Son adımdan geriye doğru gidilir: her adımda o adımın eklediği sınıflar, fonksiyonlar, sabitler, import'lar ve
parser satırları çıkarılır; değişen tanımlar adıma özgü hâlleriyle değiştirilir. Çıktı: cozum/adim_1.py … adim_6.py
"""

import ast
import re
from pathlib import Path

KLASOR = Path(__file__).resolve().parents[3] / "eval-readme-uretici"
TAM = KLASOR / "cozum" / "readmegen.py"

DOCSTRINGS = {
    6: '''"""Eval'li README üretici — Adım 6: prompt v2 ve A/B karşılaştırma.

compare komutu iki prompt sürümünün eval sonuçlarını case case eşleştirir: hangi case iyileşti, hangisi geriledi,
hangisi aynı kaldı; altında metrik bazında önce/sonra tablosu.

Kullanım:
    python calisma/readmegen.py run --prompt promptlar/v2.md
    python calisma/readmegen.py eval sonuclar/v2.jsonl
    python calisma/readmegen.py compare sonuclar/v1.eval.jsonl sonuclar/v2.eval.jsonl
"""''',
    5: '''"""Eval'li README üretici — Adım 5: composite skor ve rapor.

report komutu eval sonuçlarını tek tabloda toplar: binary kontrollerin geçme oranı, hakem boyutlarının ortalaması,
composite skor ve kategori bazında kırılım. --case tek bir case'in ayrıntısını gösterir.

Kullanım:
    python calisma/readmegen.py report sonuclar/v1.eval.jsonl
    python calisma/readmegen.py report sonuclar/v1.eval.jsonl --case desi-hesap
"""''',
    4: '''"""Eval'li README üretici — Adım 4: rubric ve LLM-as-judge.

eval komutu deterministik kontrollerin ardından her README'yi rubric'e bağlı bir hakem modele puanlatır. Hakemin
yanıtı şemaya bağlı gelir ve rubric boyutlarına karşı yerelde doğrulanır.

Kullanım:
    python calisma/readmegen.py eval sonuclar/v1.jsonl
    python calisma/readmegen.py eval sonuclar/v1.jsonl --no-judge
"""''',
    3: '''"""Eval'li README üretici — Adım 3: deterministik kontroller.

eval komutu run sonuçlarındaki her README'yi golden case'in beklentilerine karşı altı binary kontrolden geçirir ve
sonuçları eval dosyasına yazar. API çağrısı yapmaz.

Kullanım:
    python calisma/readmegen.py eval sonuclar/v1.jsonl
"""''',
    2: '''"""Eval'li README üretici — Adım 2: golden dataset ve toplu çalıştırma.

run komutu golden dataset'teki her depo için README üretir ve sonuçları prompt sürümü, dataset sürümü ve
modelle birlikte bir JSON Lines dosyasına yazar: bu dosya baseline'dır.

Kullanım:
    python calisma/readmegen.py run
    python calisma/readmegen.py run --prompt promptlar/v1.md
"""''',
    1: '''"""Eval'li README üretici — Adım 1: tek çağrılı README üretimi.

generate komutu bir deponun metin dosyalarını okur, prompt dosyasını system prompt olarak kullanır ve Claude'un
yazdığı README'yi ekrana basar.

Kullanım:
    python calisma/readmegen.py generate repolar/desi-hesap
"""''',
}

# Her adımda çıkarılacak üst düzey tanımlar. Adım N dosyası = adım N+1 dosyası − CIKAR[N].
CIKAR = {
    6: ["DEFAULT_GATE_PATH", "DEFAULT_RECORD_PATH", "EXIT_GATE_FAILED", "load_gate", "gate_checks", "decide",
        "decision_record", "DECISION_LABELS", "print_gate", "append_record", "cmd_gate"],
    5: ["CHANGE_THRESHOLD", "compare_case", "check_comparable", "compare_records", "fmt_delta", "print_comparison",
        "cmd_compare"],
    4: ["composite", "mean", "metric_values", "summarize", "fmt_score", "wrap_text", "metric_rows", "print_summary",
        "print_case", "cmd_report"],
    3: ["DEFAULT_RUBRIC_PATH", "JUDGE_MAX_TOKENS", "DimensionScore", "JudgeVerdict", "JUDGE_SYSTEM", "JUDGE_REQUEST",
        "load_rubric", "rubric_text", "judge_readme"],
    2: ["CHECKS", "INSTALL_COMMAND", "FLAG", "STANDARD_FLAGS", "load_records", "contains", "check_sections",
        "check_install", "check_required", "check_forbidden", "check_flags", "check_secrets", "run_checks", "mark",
        "print_eval", "eval_path", "cmd_eval"],
    1: ["DEFAULT_DATASET_PATH", "DEFAULT_RESULTS_DIR", "Expected", "GoldenCase", "GoldenDataset", "load_dataset",
        "print_table", "print_total", "save_records", "cmd_run"],
}

IMPORT_CIKAR = {
    4: ["import textwrap"],
    3: ["from anthropic import transform_schema"],
    2: ["import re"],
    1: ["import json", "from datetime import datetime", "from typing import Literal",
        "from pydantic import BaseModel, Field, ValidationError, field_validator"],
}
IMPORT_DEGISTIR = {
    3: ("from pydantic import BaseModel, Field, ValidationError, ValidationInfo, field_validator",
        "from pydantic import BaseModel, Field, ValidationError, field_validator"),
}

# (fonksiyon, [silinecek satır başlangıçları]). 'p_x' ise blok (p_x = sub.add_parser ... ve devamı, üstteki boş satırla).
SATIR_CIKAR = {
    6: [("build_parser", ["p_gate"])],
    5: [("build_parser", ["p_compare"])],
    4: [("build_parser", ["p_report"])],
    3: [("build_parser", ['parser.add_argument("--rubric"', 'p_eval.add_argument("--no-judge"',
                          'p_eval.add_argument("--judge"'])],
    2: [("build_parser", ["p_eval"])],
    1: [("build_parser", ['parser.add_argument("--dataset"', "p_run"])],
}

CALL_MODEL_3 = '''def call_model(client, model: dict, system: str, messages: list[dict], max_tokens: int) -> dict:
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

PRINT_EVAL_3 = '''def print_eval(records: list[dict]) -> None:
    """eval tablosu: case başına altı kontrol (✓/✗); altında kalan kontrollerin ayrıntısı."""
    rows = [[r["case"], r["kategori"], *[mark(r["kontroller"][name]) for name in CHECKS]] for r in records]
    print_table(["Case", "Kategori", *CHECKS], rows)
    print()
    failures = [(r["case"], name, c["ayrinti"]) for r in records for name, c in r["kontroller"].items() if not c["gecti"]]
    passed = sum(all(c["gecti"] for c in r["kontroller"].values()) for r in records)
    print(f"Tüm kontrollerden geçen: {passed}/{len(records)} case")
    for case, name, detail in failures:
        print(f"  {case:<20} {name:<9} {detail}")'''

CMD_EVAL_3 = '''def cmd_eval(args, client, pricing: dict) -> int:
    runs = load_records(args.results, "run")
    dataset = load_dataset(Path(args.dataset))
    if runs[0]["dataset_surumu"] != dataset.surum:
        raise ValueError(f"Çalıştırma {runs[0]['dataset_surumu']} ile yapılmış, dataset şimdi {dataset.surum}; "
                         "önce run komutunu yeniden çalıştır.")
    cases = {case.id: case for case in dataset.caseler}
    records = []
    for run in runs:
        case = cases[run["case"]]
        repo = read_repo(case.repo)
        records.append({**run, "kontroller": run_checks(run["readme"], case, dataset.zorunlu_bolumler, repo["files"])})
    print_eval(records)
    print()
    out = Path(args.out) if args.out else eval_path(args.results)
    save_records(out, records)
    print(f"Kaydedildi: {shown(out)}")
    return 0'''

# Kontrol koşulunun 3. ve 2. adım hâlleri (tam çözümdeki satırdan türetilir).
KOSUL_TAM = 'if client is None and not (args.command == "eval" and args.no_judge):'
KOSUL_3 = 'if client is None and args.command != "eval":  # eval bu adımda API çağrısı yapmaz'
KOSUL_2 = "if client is None:"
OFFLINE_TAM = '''        offline = {"report": cmd_report, "compare": cmd_compare, "gate": cmd_gate}
        if args.command in offline:
            return offline[args.command](args)

'''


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
            while j < len(govde) and govde[j].strip().startswith(bas):
                j += 1
            del govde[i - 1: j]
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


def degistir_bir_kez(metin: str, eski: str, yeni: str) -> str:
    assert metin.count(eski) == 1, eski
    return metin.replace(eski, yeni)


def main():
    kod = TAM.read_text(encoding="utf-8")
    main_tam = tanim(kod, "main")
    main_6 = degistir_bir_kez(main_tam, ', "gate": cmd_gate', "")
    main_5 = degistir_bir_kez(main_6, ', "compare": cmd_compare', "")
    main_4 = degistir_bir_kez(main_5, OFFLINE_TAM.replace(', "compare": cmd_compare, "gate": cmd_gate', ""), "")
    main_3 = degistir_bir_kez(main_4, KOSUL_TAM, KOSUL_3)
    main_2 = degistir_bir_kez(degistir_bir_kez(main_3, KOSUL_3, KOSUL_2), ', "eval": cmd_eval', "")
    main_1 = degistir_bir_kez(main_2, ', "run": cmd_run', "")
    assert len({main_tam, main_6, main_5, main_4, main_3, main_2, main_1}) == 7
    degisenler = {
        6: {"main": main_6},
        5: {"main": main_5},
        4: {"main": main_4},
        3: {"call_model": CALL_MODEL_3, "print_eval": PRINT_EVAL_3, "cmd_eval": CMD_EVAL_3, "main": main_3},
        2: {"main": main_2},
        1: {"main": main_1},
    }
    for adim in range(6, 0, -1):
        kod = sil(kod, CIKAR[adim])
        for satir in IMPORT_CIKAR.get(adim, []):
            assert satir + "\n" in kod, satir
            kod = kod.replace(satir + "\n", "")
        if adim in IMPORT_DEGISTIR:
            eski, yeni = IMPORT_DEGISTIR[adim]
            kod = degistir_bir_kez(kod, eski + "\n", yeni + "\n")
        for fn, satirlar in SATIR_CIKAR.get(adim, []):
            kod = satir_sil(kod, fn, satirlar)
        for ad, yeni in degisenler.get(adim, {}).items():
            kod = degistir(kod, ad, yeni)
        kod = bos_bolumleri_temizle(docstring_degistir(kod, DOCSTRINGS[adim]))
        hedef = KLASOR / "cozum" / f"adim_{adim}.py"
        hedef.write_text(kod.rstrip("\n") + "\n", encoding="utf-8", newline="\n")
        print(f"Yazıldı: {hedef.relative_to(KLASOR)} ({len(kod.splitlines())} satır)")


if __name__ == "__main__":
    main()
