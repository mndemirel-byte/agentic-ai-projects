"""reviewer için testler. Gerçek API çağrısı yapmaz; sahte (fake) istemci kullanır.

Çalıştırma:
    python -m unittest discover -s tests -v
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cozum"))

import reviewer  # noqa: E402

DIFF_SQL = str(ROOT / "diffler" / "01_sql_injection.diff")
DIFF_CLEAN = str(ROOT / "diffler" / "02_temiz.diff")
DIFF_MIXED = str(ROOT / "diffler" / "03_karisik.diff")
EXAMPLES = str(ROOT / "ornekler" / "inceleme_ornekleri.yaml")

FREE_TEXT = "Özet: Alıcı adına göre arama ekleniyor.\nBulgular:\n- [KRİTİK] kargo/gonderi_arama.py:21 (güvenlik) — SQL injection."


def finding(line, category="security", severity="critical", file="kargo/gonderi_arama.py", message="Sorun."):
    return {"file": file, "line": line, "category": category, "analysis": "Gerekçe.", "severity": severity,
            "message": message, "suggestion": "Parametreli sorgu kullan."}


# 01_sql_injection.diff'te eklenen satırlar: 4 ve 14–26. 11–13 bağlam satırıdır.
REVIEW = {
    "summary": "Alıcı adına göre gönderi arama fonksiyonu ekleniyor.",
    "findings": [
        finding(21, "SECURITY", "CRITICAL", message="alici_adi doğrudan SQL metnine ekleniyor."),
        finding(16, "correctness", "medium", message="sayfa parametresi doğrulanmıyor."),
        finding(16, "testing", "low", message="Yeni fonksiyon testsiz."),
    ],
    "verdict": "request_changes",
}


class FakeClient:
    """Şema istenirse sıradaki incelemeyi JSON olarak, istenmezse serbest metin döndürür; her çağrıyı kaydeder."""

    def __init__(self, reviews=None, text=FREE_TEXT, stop_reason="end_turn"):
        self.reviews = reviews or [REVIEW]
        self.text = text
        self.stop_reason = stop_reason
        self.calls = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, model, max_tokens, messages, system=None, **extra):
        self.calls.append({"model": model, "max_tokens": max_tokens, "system": system, "extra": extra,
                           "user": messages[0]["content"]})
        if "format" in extra.get("output_config", {}):
            schema_calls = sum(1 for c in self.calls if "format" in c["extra"].get("output_config", {}))
            text = json.dumps(self.reviews[(schema_calls - 1) % len(self.reviews)], ensure_ascii=False)
        else:
            text = self.text
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=3000, output_tokens=600), stop_reason=self.stop_reason)


def run(argv, client=None, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    patch = mock.patch.object(sys, "stdin", stdin) if stdin is not None else contextlib.nullcontext()
    with patch, contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = reviewer.main(argv, client=client)
    return code, out.getvalue(), err.getvalue()


class DiffTests(unittest.TestCase):
    def test_parse_diff_finds_added_lines_across_hunks(self):
        files = reviewer.parse_diff(Path(DIFF_SQL).read_text(encoding="utf-8"))
        self.assertEqual(files["kargo/gonderi_arama.py"], {4, *range(14, 27)})

    def test_parse_diff_handles_new_files(self):
        files = reviewer.parse_diff(Path(DIFF_CLEAN).read_text(encoding="utf-8"))
        self.assertEqual(set(files), {"kargo/teslim_suresi.py", "tests/test_teslim_suresi.py"})
        self.assertEqual(min(files["tests/test_teslim_suresi.py"]), 1)

    def test_number_diff_numbers_new_file_lines(self):
        numbered = reviewer.number_diff(Path(DIFF_SQL).read_text(encoding="utf-8")).splitlines()
        self.assertIn("   4 +from kargo.yetki import oturum_musteri_id", numbered)
        self.assertIn("  11      with baglanti_al() as db:", numbered)

    def test_number_diff_does_not_number_removed_lines(self):
        diff = "diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n-eski = 1\n+yeni = 1\n ortak = 2\n"
        self.assertEqual(reviewer.number_diff(diff).splitlines()[-3:], ["     -eski = 1", "   1 +yeni = 1", "   2  ortak = 2"])

    def test_bad_hunk_header_is_an_error(self):
        with self.assertRaises(ValueError):
            reviewer.parse_diff("diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ bozuk @@\n+a\n")


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.files = reviewer.parse_diff(Path(DIFF_SQL).read_text(encoding="utf-8"))

    def test_context_line_and_unknown_file_are_rejected(self):
        findings = [finding(21), finding(12, "readability", "low"), finding(5, file="kargo/yok.py")]
        kept, rejected = reviewer.apply_rules(findings, self.files)
        self.assertEqual([f["line"] for f in kept], [21])
        self.assertEqual([r["reason"] for r in rejected],
                         ["12. satır bu diff'te eklenmiş bir satır değil", "dosya bu diff'te yok"])

    def test_duplicate_is_rejected_but_other_category_on_same_line_is_kept(self):
        kept, rejected = reviewer.apply_rules([finding(16), finding(16), finding(16, "testing")], self.files)
        self.assertEqual(len(kept), 2)
        self.assertEqual(rejected[0]["reason"], "aynı satır ve kategoride tekrar eden bulgu")

    def test_b_prefix_is_normalized(self):
        kept, _ = reviewer.apply_rules([finding(21, file="b/kargo/gonderi_arama.py")], self.files)
        self.assertEqual(kept[0]["file"], "kargo/gonderi_arama.py")

    def test_approve_with_serious_finding_becomes_request_changes(self):
        review = {"findings": [finding(21, severity="high")], "verdict": "approve"}
        self.assertIn("DEĞİŞİKLİK İSTE", reviewer.enforce_verdict(review))
        self.assertEqual(review["verdict"], "request_changes")

    def test_approve_with_only_low_findings_is_kept(self):
        review = {"findings": [finding(21, severity="low")], "verdict": "approve"}
        self.assertIsNone(reviewer.enforce_verdict(review))
        self.assertEqual(review["verdict"], "approve")

    def test_blocking_findings_threshold(self):
        findings = [finding(21, severity="critical"), finding(16, severity="medium"), finding(17, severity="low")]
        self.assertEqual(len(reviewer.blocking_findings(findings, "high")), 1)
        self.assertEqual(len(reviewer.blocking_findings(findings, "medium")), 2)
        self.assertEqual(len(reviewer.blocking_findings(findings, "low")), 3)


class ParseTests(unittest.TestCase):
    def result(self, text, stop_reason="end_turn"):
        return {"text": text, "input_tokens": 1, "output_tokens": 1, "stop_reason": stop_reason}

    def test_enum_values_are_lowercased(self):
        review = reviewer.parse_review(self.result(json.dumps(REVIEW)))
        self.assertEqual(review["findings"][0]["category"], "security")
        self.assertEqual(review["findings"][0]["severity"], "critical")

    def test_refusal_and_truncation_are_errors(self):
        with self.assertRaisesRegex(ValueError, "reddetti"):
            reviewer.parse_review(self.result("", "refusal"))
        with self.assertRaisesRegex(ValueError, "kesildi"):
            reviewer.parse_review(self.result('{"summary": "ya', "max_tokens"))

    def test_unknown_enum_is_an_error(self):
        bad = {**REVIEW, "findings": [finding(21, "style")]}
        with self.assertRaises(ValueError):
            reviewer.parse_review(self.result(json.dumps(bad)))


class PromptTests(unittest.TestCase):
    def test_layers_in_order_with_standards_in_context(self):
        system = reviewer.build_system_prompt("STANDART-METNİ")
        headings = [line for line in system.splitlines() if line.startswith("# ")]
        self.assertEqual(headings, ["# Persona", "# Goal", "# Bağlam", "# Kısıtlar", "# Format"])
        self.assertIn("STANDART-METNİ", system)
        self.assertNotIn("<examples>", system)

    def test_examples_are_numbered_like_live_input(self):
        examples = reviewer.load_examples(EXAMPLES)
        system = reviewer.build_system_prompt("x", examples)
        self.assertEqual(system.count("<example>"), len(examples))
        self.assertIn("   9 +def etiketlere_ekle", system)

    def test_example_with_wrong_field_order_is_rejected(self):
        self._assert_bad_example(lambda out: out.update({"verdict": out.pop("summary")}), "sırada")

    def test_example_with_out_of_diff_line_is_rejected(self):
        self._assert_bad_example(lambda out: out["findings"][0].update(line=5), "iş kurallarına")

    def _assert_bad_example(self, change, expected):
        import yaml
        data = yaml.safe_load(Path(EXAMPLES).read_text(encoding="utf-8"))
        change(data["ornekler"][0]["output"])
        with tempfile.TemporaryDirectory() as tmp:
            for diff in (ROOT / "ornekler").glob("*.diff"):
                (Path(tmp) / diff.name).write_text(diff.read_text(encoding="utf-8"), encoding="utf-8")
            path = Path(tmp) / "ornekler.yaml"
            path.write_text(yaml.dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, expected):
                reviewer.load_examples(str(path))

    def test_prompt_command_shows_user_message_without_api_call(self):
        code, out, _ = run(["prompt", "--diff", DIFF_SQL])
        self.assertEqual(code, 0)
        self.assertIn("user mesajı", out)
        self.assertIn("  21 +", out)
        self.assertIn("2 few-shot örneği", out)


class CallTests(unittest.TestCase):
    def test_schema_is_merged_with_model_output_config(self):
        client = FakeClient()
        model = {"id": "m", "cagri_ayarlari": {"thinking": {"type": "disabled"}, "output_config": {"effort": "medium"}}}
        reviewer.call_model(client, model, "sys", "user", 100, reviewer.REVIEW_SCHEMA)
        extra = client.calls[0]["extra"]
        self.assertEqual(extra["output_config"]["effort"], "medium")
        self.assertEqual(extra["output_config"]["format"], {"type": "json_schema", "schema": reviewer.REVIEW_SCHEMA})
        self.assertEqual(extra["thinking"], {"type": "disabled"})
        self.assertNotIn("format", model["cagri_ayarlari"]["output_config"])

    def test_schemas_forbid_extra_fields(self):
        self.assertFalse(reviewer.REVIEW_SCHEMA["additionalProperties"])
        self.assertFalse(reviewer.FINDING_SCHEMA["additionalProperties"])
        self.assertEqual(reviewer.FINDING_SCHEMA["required"], list(reviewer.FINDING_SCHEMA["properties"]))


class CommandTests(unittest.TestCase):
    def test_review_prints_saves_and_applies_rules(self):
        review = {**REVIEW, "findings": [*REVIEW["findings"], finding(12, "readability", "low")], "verdict": "approve"}
        client = FakeClient(reviews=[review])
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "sonuc.json"
            code, out, err = run(["review", DIFF_SQL, "--out", str(out_path)], client=client)
            self.assertEqual(code, 0, err)
            record = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertIn("1. [KRİTİK] güvenlik  ·  kargo/gonderi_arama.py:21", out)
        self.assertIn("İş kuralları: 1 bulgu elendi", out)
        self.assertIn("Uyarı:", out)
        self.assertEqual(record["inceleme"]["verdict"], "request_changes")
        self.assertEqual(len(record["inceleme"]["findings"]), 3)
        self.assertEqual(record["elenen"][0]["finding"]["line"], 12)
        self.assertIn("<examples>", client.calls[0]["system"])
        self.assertIn("  21 +", client.calls[0]["user"])

    def test_review_without_examples(self):
        client = FakeClient()
        with tempfile.TemporaryDirectory() as tmp:
            run(["review", DIFF_SQL, "--no-examples", "--out", f"{tmp}/x.json"], client=client)
        self.assertNotIn("<examples>", client.calls[0]["system"])

    def test_review_reads_stdin(self):
        stdin = SimpleNamespace(buffer=io.BytesIO(Path(DIFF_SQL).read_bytes()))
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run(["review", "-", "--out", f"{tmp}/x.json"], client=FakeClient(), stdin=stdin)
        self.assertEqual(code, 0, err)
        self.assertIn("Diff: -", out)

    def test_non_diff_input_is_a_user_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "not.diff"
            path.write_text("merhaba\n", encoding="utf-8")
            code, _, err = run(["review", str(path)], client=FakeClient())
        self.assertEqual(code, 2)
        self.assertIn("unified diff", err)

    def test_unknown_model_lists_valid_keys(self):
        code, _, err = run(["review", DIFF_SQL, "--model", "gpt"], client=FakeClient())
        self.assertEqual(code, 2)
        self.assertIn("sonnet-5-5", err)

    def test_missing_api_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, _, err = run(["review", DIFF_SQL])
        self.assertEqual(code, 2)
        self.assertIn("ANTHROPIC_API_KEY", err)

    def _saved(self, tmp, review=REVIEW):
        path = Path(tmp) / "sonuc.json"
        run(["review", DIFF_SQL, "--out", str(path)], client=FakeClient(reviews=[review]))
        return str(path)

    def test_report_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._saved(tmp)
            _, text, _ = run(["report", path])
            _, md, _ = run(["report", path, "--format", "md"])
            _, js, _ = run(["report", path, "--format", "json"])
        self.assertIn("Karar: DEĞİŞİKLİK İSTE", text)
        self.assertIn("### Otomatik code review: DEĞİŞİKLİK İSTE", md)
        self.assertIn("`kargo/gonderi_arama.py:21`", md)
        self.assertEqual(json.loads(js)["verdict"], "request_changes")

    def test_report_fail_on_exit_codes(self):
        low_only = {"summary": "Temiz.", "findings": [finding(16, "readability", "low")], "verdict": "approve"}
        with tempfile.TemporaryDirectory() as tmp:
            serious = self._saved(tmp)
            code_high, _, err = run(["report", serious, "--fail-on", "high"])
            clean = str(Path(tmp) / "temiz.json")
            run(["review", DIFF_SQL, "--out", clean], client=FakeClient(reviews=[low_only]))
            code_clean, _, _ = run(["report", clean, "--fail-on", "high"])
            code_low, _, _ = run(["report", clean, "--fail-on", "low"])
        self.assertEqual((code_high, code_clean, code_low), (1, 0, 1))
        self.assertIn("çıkış kodu 1", err)

    def test_report_on_wrong_file_is_a_user_error(self):
        code, _, err = run(["report", EXAMPLES])
        self.assertEqual(code, 2)

    def test_consistency_groups_by_location(self):
        second = {**REVIEW, "findings": [finding(21, severity="high"), finding(22, "performance", "medium")]}
        client = FakeClient(reviews=[REVIEW, second, REVIEW])
        code, out, err = run(["consistency", DIFF_SQL, "--repeat", "3"], client=client)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(client.calls), 3)
        self.assertRegex(out, r"kargo/gonderi_arama.py:21\s+güvenlik\s+3/3\s+KRİTİK / YÜKSEK")
        self.assertRegex(out, r"kargo/gonderi_arama.py:16\s+doğruluk\s+2/3\s+ORTA\n")
        self.assertRegex(out, r"kargo/gonderi_arama.py:22\s+performans\s+1/3")
        self.assertIn("Kararlı bulgu: 1/4 (%25)", out)
        self.assertIn("önem derecesi değişen bulgu: 1", out)
        self.assertIn("Karar: DEĞİŞİKLİK İSTE 3/3", out)

    def test_consistency_needs_two_runs(self):
        code, _, err = run(["consistency", DIFF_SQL, "--repeat", "1"], client=FakeClient())
        self.assertEqual(code, 2)


class FormatTests(unittest.TestCase):
    def test_fmt_usd_small_amounts(self):
        self.assertEqual(reviewer.fmt_usd(0.0146), "$0,015")
        self.assertEqual(reviewer.fmt_usd(0.00042), "$0,00042")
        self.assertEqual(reviewer.fmt_usd(0), "$0")

    def test_wrap_text_keeps_code_indentation(self):
        self.assertEqual(reviewer.wrap_text("a\n    b = 1", indent="  "), "  a\n      b = 1")


if __name__ == "__main__":
    unittest.main()
