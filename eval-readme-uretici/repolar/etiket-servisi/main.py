"""Gönderi etiketi servisi: ZPL biçiminde etiket üretir ve son üretilenleri bellekte tutar."""

from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from etiket import zpl_uret

app = FastAPI(title="Etiket servisi")
_etiketler: dict[str, dict] = {}


class EtiketIstegi(BaseModel):
    gonderi_no: str = Field(min_length=10, max_length=14)
    alici: str
    adres: str
    desi: float = Field(gt=0)


@app.get("/saglik")
def saglik() -> dict:
    return {"durum": "ok", "etiket_sayisi": len(_etiketler)}


@app.post("/etiketler", status_code=201)
def etiket_olustur(istek: EtiketIstegi) -> dict:
    etiket_id = uuid4().hex[:12]
    _etiketler[etiket_id] = {"etiket_id": etiket_id, "gonderi_no": istek.gonderi_no,
                             "zpl": zpl_uret(istek.gonderi_no, istek.alici, istek.adres, istek.desi)}
    return _etiketler[etiket_id]


@app.get("/etiketler/{etiket_id}")
def etiket_getir(etiket_id: str) -> dict:
    if etiket_id not in _etiketler:
        raise HTTPException(status_code=404, detail="Etiket bulunamadı")
    return _etiketler[etiket_id]
