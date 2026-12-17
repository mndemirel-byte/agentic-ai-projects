"""Kargo paketlerinin desisini ve taşıyıcı bazında gönderim ücretini hesaplar."""

import argparse
import sys
from pathlib import Path

import yaml

VARSAYILAN_TARIFE = Path(__file__).with_name("tarifeler.yaml")


def tarifeleri_oku(yol: Path) -> dict:
    with open(yol, encoding="utf-8") as f:
        return yaml.safe_load(f)["tasiyicilar"]


def desi(en: float, boy: float, yukseklik: float, bolen: int) -> float:
    """Hacimsel ağırlık: santimetre cinsinden üç kenarın çarpımı bölü taşıyıcının böleni."""
    return en * boy * yukseklik / bolen


def ucret(tarife: dict, en: float, boy: float, yukseklik: float, agirlik: float) -> tuple[float, float]:
    """Ücretlendirilecek ağırlık (desi ile gerçek ağırlığın büyüğü) ve TL cinsinden ücret."""
    esas = max(desi(en, boy, yukseklik, tarife["bolen"]), agirlik)
    return esas, tarife["taban_ucret"] + esas * tarife["kg_ucreti"]


def cmd_hesapla(args) -> int:
    tasiyicilar = tarifeleri_oku(Path(args.tarife))
    print(f"Paket: {args.en} x {args.boy} x {args.yukseklik} cm, {args.agirlik} kg")
    for ad, tarife in tasiyicilar.items():
        esas, tutar = ucret(tarife, args.en, args.boy, args.yukseklik, args.agirlik)
        print(f"  {ad:<12} ücretlendirilecek {esas:6.2f} kg  ->  {tutar:8.2f} TL")
    return 0


def cmd_tarifeler(args) -> int:
    for ad, tarife in tarifeleri_oku(Path(args.tarife)).items():
        print(f"{ad:<12} bölen {tarife['bolen']}, taban {tarife['taban_ucret']} TL, kg {tarife['kg_ucreti']} TL")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="desi", description="Desi ve gönderim ücreti hesaplayıcı")
    parser.add_argument("--tarife", default=str(VARSAYILAN_TARIFE), help="Taşıyıcı tarifeleri (YAML)")
    sub = parser.add_subparsers(dest="komut", required=True)

    p = sub.add_parser("hesapla", help="Bir paketin desisini ve taşıyıcı bazında ücretini hesapla")
    p.add_argument("--en", type=float, required=True, help="Paketin eni (cm)")
    p.add_argument("--boy", type=float, required=True, help="Paketin boyu (cm)")
    p.add_argument("--yukseklik", type=float, required=True, help="Paketin yüksekliği (cm)")
    p.add_argument("--agirlik", type=float, default=0.0, help="Gerçek ağırlık (kg)")

    sub.add_parser("tarifeler", help="Tanımlı taşıyıcıları ve tarifelerini listele")

    args = parser.parse_args()
    return {"hesapla": cmd_hesapla, "tarifeler": cmd_tarifeler}[args.komut](args)


if __name__ == "__main__":
    sys.exit(main())
