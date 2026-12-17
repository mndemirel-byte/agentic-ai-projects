"""Depoların günlük raf doluluk raporunu CSV olarak üretir.

Veritabanı adresi DEPO_DB_URL ortam değişkeninden okunur (.env dosyası desteklenir).
"""

import argparse
import csv
import os
from datetime import date
from pathlib import Path

import psycopg
from dotenv import load_dotenv

SORGU = """
SELECT depo_kodu, COUNT(*) AS raf, SUM(CASE WHEN dolu THEN 1 ELSE 0 END) AS dolu
FROM raflar WHERE kayit_tarihi = %(tarih)s {filtre}
GROUP BY depo_kodu ORDER BY depo_kodu
"""


def doluluk(tarih: date, depo: str | None) -> list[dict]:
    filtre = "AND depo_kodu = %(depo)s" if depo else ""
    with psycopg.connect(os.environ["DEPO_DB_URL"]) as baglanti:
        satirlar = baglanti.execute(SORGU.format(filtre=filtre), {"tarih": tarih, "depo": depo}).fetchall()
    return [{"depo": d, "raf": r, "dolu": o, "oran": round(o / r * 100, 1)} for d, r, o in satirlar]


def main() -> None:
    load_dotenv()
    p = argparse.ArgumentParser(description="Raf doluluk raporu")
    p.add_argument("--tarih", type=date.fromisoformat, default=date.today(), help="Rapor günü (varsayılan: bugün)")
    p.add_argument("--depo", help="Yalnızca bu depo (ör. IST-01)")
    a = p.parse_args()
    if "DEPO_DB_URL" not in os.environ:
        raise SystemExit("DEPO_DB_URL tanımlı değil: .env.example dosyasını .env olarak kopyala.")
    klasor = Path(os.environ.get("RAPOR_KLASORU", "raporlar"))
    klasor.mkdir(exist_ok=True)
    yol = klasor / f"doluluk_{a.tarih.isoformat()}.csv"
    with open(yol, "w", encoding="utf-8", newline="") as f:
        yazici = csv.DictWriter(f, fieldnames=["depo", "raf", "dolu", "oran"])
        yazici.writeheader()
        yazici.writerows(doluluk(a.tarih, a.depo))
    print(f"Rapor yazıldı: {yol}")


if __name__ == "__main__":
    main()
