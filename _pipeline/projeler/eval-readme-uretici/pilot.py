"""Pilot: README üreticiyi v1 ve v2 prompt'larıyla gerçek API'de çalıştırır (yalnızca Haiku, hakem yok).

Anahtar, olcum aşamasının yükleyicisiyle depo kökündeki .env'den ortam değişkenine alınır; hiçbir yere yazılmaz.
Çıktılar _pipeline/cikti/eval-readme-uretici/pilot/ altına gider (repoya eklenmez).
Kullanım (repo kökünden): python _pipeline/projeler/eval-readme-uretici/pilot.py run|eval v1|v2
"""
import subprocess
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KOK / "_pipeline" / "arac"))
import olcum  # noqa: E402  (.env'i ortam değişkenine yükler)

PROJE = KOK / "eval-readme-uretici"
CIKTI = KOK / "_pipeline" / "cikti" / "eval-readme-uretici" / "pilot"
CIKTI.mkdir(parents=True, exist_ok=True)
islem, hedef = sys.argv[1], sys.argv[2]
if islem == "run":
    komut = ["python3", "cozum/readmegen.py", "run", "--prompt", f"promptlar/{hedef}.md", "--out", str(CIKTI / f"{hedef}.jsonl")]
else:
    komut = ["python3", "cozum/readmegen.py", "eval", str(CIKTI / f"{hedef}.jsonl"), "--no-judge", "--out", str(CIKTI / f"{hedef}.kural.jsonl")]
sonuc = subprocess.run(komut, cwd=PROJE, env=olcum.UTF8_ORTAM, capture_output=True, text=True, encoding="utf-8")
print(sonuc.stdout + sonuc.stderr)
sys.exit(sonuc.returncode)
