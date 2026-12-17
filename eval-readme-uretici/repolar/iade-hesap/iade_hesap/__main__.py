import argparse

from .hesap import iade_tutari

p = argparse.ArgumentParser(prog="python -m iade_hesap", description="Hasarlı gönderi iade tutarını hesaplar")
p.add_argument("--bedel", type=float, required=True, help="Gönderinin beyan edilen bedeli (TL)")
p.add_argument("--hasar", type=float, required=True, help="Hasar oranı, 0 ile 1 arası (ör. 0.4)")
p.add_argument("--sigortali", action="store_true", help="Gönderi sigortalı")
p.add_argument("--kargo-ucreti", type=float, default=0.0, help="Sigortalı gönderide iade edilecek kargo ücreti")
a = p.parse_args()
print(f"İade tutarı: {iade_tutari(a.bedel, a.hasar, a.sigortali, a.kargo_ucreti):.2f} TL")
