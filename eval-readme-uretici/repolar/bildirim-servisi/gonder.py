"""Gönderi durum bildirimi e-postası gönderir."""

import argparse
import smtplib
from email.message import EmailMessage
from pathlib import Path

from jinja2 import Template

import ayarlar

SABLON_KLASORU = Path(__file__).with_name("sablonlar")


def mesaj_olustur(alici: str, gonderi_no: str, sablon: str) -> EmailMessage:
    govde = Template((SABLON_KLASORU / f"{sablon}.txt").read_text(encoding="utf-8")).render(gonderi_no=gonderi_no)
    mesaj = EmailMessage()
    mesaj["From"], mesaj["To"] = ayarlar.GONDEREN, alici
    mesaj["Subject"] = f"Gönderiniz hakkında: {gonderi_no}"
    mesaj.set_content(govde)
    return mesaj


def gonder(mesaj: EmailMessage) -> None:
    with smtplib.SMTP(ayarlar.SMTP_SUNUCU, ayarlar.SMTP_PORT) as smtp:
        smtp.starttls()
        smtp.login(ayarlar.SMTP_KULLANICI, ayarlar.SMTP_PAROLA)
        smtp.send_message(mesaj)


def main() -> None:
    p = argparse.ArgumentParser(description="Gönderi bildirimi gönderir")
    p.add_argument("--gonderi", required=True, help="Gönderi numarası")
    p.add_argument("--alici", required=True, help="Alıcının e-posta adresi")
    p.add_argument("--sablon", default="teslim_edildi", help="sablonlar/ klasöründeki şablonun adı")
    p.add_argument("--kuru", action="store_true", help="Göndermeden yalnızca e-postayı ekrana bas")
    a = p.parse_args()
    mesaj = mesaj_olustur(a.alici, a.gonderi, a.sablon)
    if a.kuru:
        print(mesaj)
        return
    gonder(mesaj)
    print(f"Gönderildi: {a.alici}")


if __name__ == "__main__":
    main()
