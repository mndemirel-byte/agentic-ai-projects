"""Testlerin ortak yardımcıları: sahte istemci, örnek yanıtlar ve komut çalıştırıcı.

Testler gerçek API çağrısı yapmaz. Sahte istemci, messages.create çağrılarını kaydeder ve sırayla verilen yanıtları
döndürür; böylece üretim, hakem ve hata akışları istenen sırayla sınanabilir.
"""

import contextlib
import importlib.util
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

PROJE = Path(__file__).resolve().parent.parent
COZUM = PROJE / "cozum"
BOYUTLAR = ["dogruluk", "kullanilabilirlik", "netlik"]


def modul_yukle(ad: str):
    """cozum/ altındaki bir dosyayı ayrı bir modül olarak yükler (ara sürümler birbirini ezmesin)."""
    spec = importlib.util.spec_from_file_location(f"test_{ad}", COZUM / f"{ad}.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class SahteIstemci:
    """messages.create çağrılarını kaydeder; her çağrıda sıradaki yanıtı döndürür.

    Yanıt bir metin ya da (metin, stop_reason) ikilisidir. Yanıt kalmadıysa test hatalıdır: AssertionError.
    """

    def __init__(self, yanitlar):
        self.yanitlar = list(yanitlar)
        self.cagrilar = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.cagrilar.append(kwargs)
        assert self.yanitlar, "Sahte istemcide yanıt kalmadı"
        yanit = self.yanitlar.pop(0)
        metin, durma = yanit if isinstance(yanit, tuple) else (yanit, "end_turn")
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=metin)],
                               usage=SimpleNamespace(input_tokens=1500, output_tokens=600), stop_reason=durma)


# Sözleşmeye uyan bir README (desi-hesap için); her kontrolden geçer.
IYI_README = """# desi-hesap

Kargo paketlerinin desisini ve taşıyıcı bazında gönderim ücretini hesaplar.

## Kurulum

```bash
pip install -r requirements.txt
```

## Kullanım

```bash
python desi.py hesapla --en 40 --boy 30 --yukseklik 25 --agirlik 3
python desi.py tarifeler
```
"""

# Aynı README'nin naif hâli: kodda olmayan seçenek, lisans bölümü ve koddan düşük Python sürümü.
KUSURLU_README = IYI_README.replace("--agirlik 3", "--agirlik 3 --verbose") + """
Python 3.8 veya üzeri gerekir.

## Lisans

MIT
"""


def hakem(*puanlar, boyutlar=BOYUTLAR) -> str:
    """Hakemin şemaya uyan yanıtı: her boyut için gerekçe ve puan."""
    return json.dumps({"scores": [{"dimension": b, "reasoning": f"{b} gerekçesi", "score": p}
                                  for b, p in zip(boyutlar, puanlar)]}, ensure_ascii=False)


def calistir(modul, argv, istemci=None):
    """main(argv, client) çalıştırır; (çıkış kodu, stdout, stderr) döndürür."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        kod = modul.main(argv, client=istemci)
    return kod, out.getvalue(), err.getvalue()


def kayit_yaz(yol: Path, kayitlar: list[dict]) -> str:
    yol.write_text("".join(json.dumps(k, ensure_ascii=False) + "\n" for k in kayitlar), encoding="utf-8")
    return str(yol)


sys.path.insert(0, str(COZUM))
