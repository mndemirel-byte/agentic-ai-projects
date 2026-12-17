"""Hasarlı gönderi iade tutarı.

Kural: sigortasız gönderide iade, gönderi bedelinin hasar oranı kadarıdır ve 2.000 TL ile sınırlıdır.
Sigortalı gönderide sınır yoktur ve kargo ücreti de iade edilir.
"""

SIGORTASIZ_UST_SINIR = 2000.0


def iade_tutari(bedel: float, hasar_orani: float, sigortali: bool, kargo_ucreti: float = 0.0) -> float:
    if not 0 <= hasar_orani <= 1:
        raise ValueError("hasar_orani 0 ile 1 arasında olmalı")
    tutar = bedel * hasar_orani
    if sigortali:
        return round(tutar + kargo_ucreti, 2)
    return round(min(tutar, SIGORTASIZ_UST_SINIR), 2)
