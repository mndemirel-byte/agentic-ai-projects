"""Depo personeli için vardiya planı üretir (sabah / akşam / gece, sırayla dönüşümlü)."""

import argparse
import csv
from datetime import date, timedelta

import yaml

VARDIYALAR = ["sabah", "akşam", "gece"]


def personeli_oku(yol: str) -> list[dict]:
    with open(yol, encoding="utf-8") as f:
        return yaml.safe_load(f)["personel"]


def plan_uret(personel: list[dict], baslangic: date, gun: int) -> list[dict]:
    satirlar = []
    for g in range(gun):
        tarih = baslangic + timedelta(days=g)
        for i, kisi in enumerate(personel):
            if tarih.weekday() in kisi.get("izin_gunleri", []):
                continue
            satirlar.append({"tarih": tarih.isoformat(), "personel": kisi["ad"],
                             "vardiya": VARDIYALAR[(i + g) % len(VARDIYALAR)]})
    return satirlar


def main() -> None:
    p = argparse.ArgumentParser(description="Vardiya planı üretir")
    p.add_argument("--baslangic", required=True, help="Planın ilk günü (YYYY-AA-GG)")
    p.add_argument("--gun", type=int, default=7, help="Kaç günlük plan (varsayılan: 7)")
    p.add_argument("--personel", default="personel.yaml", help="Personel listesi (YAML)")
    p.add_argument("--cikti", default="plan.csv", help="Planın yazılacağı CSV dosyası")
    a = p.parse_args()
    satirlar = plan_uret(personeli_oku(a.personel), date.fromisoformat(a.baslangic), a.gun)
    with open(a.cikti, "w", encoding="utf-8", newline="") as f:
        yazici = csv.DictWriter(f, fieldnames=["tarih", "personel", "vardiya"])
        yazici.writeheader()
        yazici.writerows(satirlar)
    print(f"{len(satirlar)} vardiya yazıldı: {a.cikti}")


if __name__ == "__main__":
    main()
