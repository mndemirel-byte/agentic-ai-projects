"""Zebra yazıcılar için ZPL etiket metni."""


def zpl_uret(gonderi_no: str, alici: str, adres: str, desi: float) -> str:
    return "\n".join([
        "^XA",
        "^CF0,40",
        f"^FO40,40^FD{alici}^FS",
        "^CF0,28",
        f"^FO40,100^FD{adres}^FS",
        f"^FO40,160^FDDesi: {desi:.1f}^FS",
        f"^FO40,220^BCN,100,Y,N,N^FD{gonderi_no}^FS",
        "^XZ",
    ])
