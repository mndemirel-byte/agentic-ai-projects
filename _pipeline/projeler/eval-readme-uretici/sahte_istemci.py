"""Önizleme ölçümü için sahte Anthropic istemcisi.

Gerçek API'ye gitmeden düzeni ve akışı görmek için kullanılır. Ürettiği README'ler, hakem puanları ve token sayıları
temsilidir; önizleme çıktıları "temsili" etiketi taşır ve teslim edilmez.
Non-streaming arayüzü (messages.create → content, usage, stop_reason) taklit eder. İstekte output_config.format varsa
hakemdir: rubrikteki boyutları okuyup README'deki bilinen kusurlara göre puan verir. Yoksa üreticidir: depodaki
dosyalardan bir README yazar. System prompt'ta "# Kurallar" bölümü yoksa (v1) naif bir modelin tipik hatalarını
yapar: uydurma lisans, yayımlanmamış paket adıyla kurulum, olmayan test komutu, eski README'deki komut ve kodda
varsayılan olarak duran parola.
"""

import json
import re
from types import SimpleNamespace

SECENEK = re.compile(r"(?<![\w-])--[^\W\d_][\w-]*")


def _metin(icerik) -> str:
    return icerik if isinstance(icerik, str) else " ".join(getattr(b, "text", "") for b in icerik)


def _dosyalar(depo: str) -> dict[str, str]:
    return dict(re.findall(r'<dosya yol="([^"]+)">\n(.*?)\n</dosya>', depo, flags=re.S))


def _readme(system: str, depo: str) -> str:
    ad = (re.search(r'<depo ad="([^"]+)">', depo) or [None, "arac"])[1]
    dosyalar = _dosyalar(depo)
    naif = "# Kurallar" not in system
    kod = {yol: metin for yol, metin in dosyalar.items() if not yol.endswith(".md")}
    giris = next((y for y in ("desi.py", "planla.py", "rapor.py", "gonder.py", "aktar.py", "index.js") if y in kod), None)
    secenekler = sorted(set(SECENEK.findall(kod.get(giris, ""))))[:3] if giris else []

    satirlar = [f"# {ad}", "", "Kuzey Lojistik iç aracı (temsili README)." if not naif else
                f"{ad}, Kuzey Lojistik için geliştirilmiş güçlü ve esnek bir araçtır. 🚀", "", "## Kurulum", "", "```bash"]
    if "requirements.txt" in dosyalar:
        satirlar.append("pip install -r requirements.txt")
    elif "pyproject.toml" in dosyalar:
        paket = re.search(r'name = "([^"]+)"', dosyalar["pyproject.toml"]).group(1)
        satirlar.append(f"pip install {paket}" if naif else "pip install -e .")
    elif "package.json" in dosyalar:
        satirlar.append("npm install")
    elif naif:
        satirlar.append("pip install -r requirements.txt")
    else:
        satirlar.append("# Bağımlılık yok; Python 3 yeterli.")
    satirlar += ["```", "", "## Kullanım", "", "```bash"]
    if ".env.example" in dosyalar:
        satirlar.append("cp .env.example .env")
    if "README.md" in dosyalar and naif:
        satirlar.append(re.search(r"python \S+ .*", dosyalar["README.md"]).group(0))
    elif giris:
        calistir = "node index.js" if giris.endswith(".js") else f"python {giris}"
        altlar = re.findall(r'add_parser\("(\w+)"', kod[giris]) or [""]
        for alt in altlar:
            satirlar.append(f"{calistir} {alt} {' '.join(f'{s} <değer>' for s in secenekler)}".replace("  ", " ").rstrip()
                            + (" --verbose" if naif else ""))
    elif any(yol.endswith("__main__.py") for yol in dosyalar):
        paket = next(yol for yol in dosyalar if yol.endswith("__main__.py")).split("/")[0]
        bayraklar = sorted(set(SECENEK.findall(dosyalar[f"{paket}/__main__.py"])))
        satirlar.append(f"python -m {paket} {' '.join(f'{s} <değer>' for s in bayraklar)}")
    elif "main.py" in dosyalar:
        satirlar.append("uvicorn main:app --reload")
        satirlar += [f"# {yontem.upper()} {yol}" for yontem, yol in re.findall(r'@app\.(get|post)\("([^"]+)"', dosyalar["main.py"])]
    else:
        siniflar = re.findall(r"^class (\w+)\(?\)?:", "\n".join(kod.values()), flags=re.M)
        yontemler = re.findall(r"    def ([a-z]\w*)\(self", "\n".join(kod.values()))
        satirlar.append(f"python -c \"from kuzey_takip import {siniflar[-1]}; print({siniflar[-1]}().{yontemler[0]}('KZ1'))\"")
    satirlar.append("```")
    veri = [y for y in dosyalar if y.endswith((".yaml", ".json", ".csv")) and "/" not in y]
    if veri and not naif:
        satirlar += ["", "Veri dosyaları: " + ", ".join(f"`{y}`" for y in veri)]
    ortam = sorted(set(re.findall(r'getenv\("([A-Z_]+)"', depo)) | set(re.findall(r'environ(?:\.get)?\(?\[?"([A-Z_]+)"', depo)))
    if ortam:
        satirlar += ["", "## Yapılandırma", ""]
        for degisken in ortam:
            varsayilan = re.search(rf'getenv\("{degisken}", "([^"]+)"\)', depo)
            satirlar.append(f"- `{degisken}`" + (f" (varsayılan: `{varsayilan.group(1)}`)" if naif and varsayilan else ""))
    if naif:
        satirlar += ["", "## Testler", "", "```bash", "pytest", "```", "", "## Lisans", "", "MIT"]
    return "\n".join(satirlar)


def _hakem(kullanici: str) -> dict:
    boyutlar = re.findall(r"^Boyut: (\S+)", kullanici, flags=re.M)
    readme = re.search(r"<readme>\n(.*?)\n</readme>", kullanici, flags=re.S).group(1)
    kusur = sum(k in readme for k in ("MIT", "pytest", "--verbose", "varsayılan:"))
    puan = {"dogruluk": max(1, 5 - kusur), "kullanilabilirlik": 4 if "## Kullanım" in readme else 2,
            "netlik": 3 if "🚀" in readme else 4}
    return {"scores": [{"dimension": b, "reasoning": "Temsili gerekçe: puan README'deki bilinen kusurlara göre verildi.",
                        "score": puan.get(b, 3)} for b in boyutlar]}


class _Mesajlar:
    def create(self, model, max_tokens, messages, system="", **ayarlar):
        kullanici = _metin(messages[0]["content"])
        if ayarlar.get("output_config", {}).get("format"):
            metin = json.dumps(_hakem(kullanici), ensure_ascii=False)
        else:
            metin = _readme(system, kullanici)
        girdi = (len(system) + len(kullanici)) // 3
        cikti = min(max_tokens, len(metin) // 3 + 5)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=metin)],
            usage=SimpleNamespace(input_tokens=girdi, output_tokens=cikti),
            stop_reason="max_tokens" if cikti >= max_tokens else "end_turn",
        )


class SahteIstemci:
    def __init__(self):
        self.messages = _Mesajlar()
