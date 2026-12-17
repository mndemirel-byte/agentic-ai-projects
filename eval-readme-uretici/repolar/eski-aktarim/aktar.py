import argparse
import csv
import sqlite3


def tablo_olustur(baglanti):
    baglanti.execute("""CREATE TABLE IF NOT EXISTS gonderiler (
        gonderi_no TEXT PRIMARY KEY, cikis TEXT, varis TEXT, durum TEXT, tarih TEXT)""")


def aktar(kaynak, hedef, sessiz):
    baglanti = sqlite3.connect(hedef)
    tablo_olustur(baglanti)
    sayi = 0
    with open(kaynak, encoding="cp1254", newline="") as f:
        for satir in csv.DictReader(f, delimiter=";"):
            baglanti.execute("INSERT OR REPLACE INTO gonderiler VALUES (?, ?, ?, ?, ?)",
                             (satir["GONDERINO"], satir["CIKIS"], satir["VARIS"], satir["DURUM"], satir["TARIH"]))
            sayi += 1
    baglanti.commit()
    baglanti.close()
    if not sessiz:
        print(f"{sayi} kayıt aktarıldı: {kaynak} -> {hedef}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--kaynak", required=True)
    p.add_argument("--hedef", default="kargo.db")
    p.add_argument("--sessiz", action="store_true")
    a = p.parse_args()
    aktar(a.kaynak, a.hedef, a.sessiz)
