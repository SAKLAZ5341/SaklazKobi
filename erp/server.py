"""SaklazKobi yerel web sunucusu (yalnızca Python standart kütüphanesi)."""
import datetime
import json
import mimetypes
import os
import re
import sqlite3
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import threading
import time
from http.cookies import SimpleCookie

from . import auth, bordro, db, entegrator, ubl
from .db import RESOURCE_DIR

STATIC_DIR = os.path.join(RESOURCE_DIR, "static")
APP_NAME = "SaklazKobi"
VERSION = "1.1.0"
COOKIE = "skobi_oturum"


class ApiError(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


def r2(x):
    return bordro.r2(float(x or 0))


def today():
    return datetime.date.today().isoformat()


def rows(cur):
    return [dict(r) for r in cur.fetchall()]


def one(cur):
    r = cur.fetchone()
    return dict(r) if r else None


def num(v, default=0.0):
    if v in (None, ""):
        return default
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(" ", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        raise ApiError(f"Geçersiz sayı: {v}")


# ---------------------------------------------------------------- Basit tablolar
CRUD = {
    "depolar": ["ad", "aciklama", "aktif"],
    "urunler": ["kod", "ad", "kategori", "birim", "alis_fiyat", "satis_fiyat", "kdv_orani",
                "kritik_stok", "barkod", "aciklama", "aktif"],
    "cariler": ["tip", "unvan", "vkn_tckn", "vergi_dairesi", "adres", "ilce", "il", "ulke", "posta_kodu",
                "telefon", "eposta", "efatura_mukellefi", "posta_kutusu", "acilis_bakiye", "aciklama", "aktif"],
    "hesaplar": ["ad", "tur", "iban", "acilis_bakiye", "aktif"],
    "personel": ["tckn", "ad", "soyad", "gorev", "departman", "ise_giris", "isten_cikis", "ucret", "ucret_tipi",
                 "iban", "telefon", "adres", "sgk_no", "devir_yili", "devir_kum_matrah", "aciklama", "aktif"],
}
NUMERIC = {"alis_fiyat", "satis_fiyat", "kdv_orani", "kritik_stok", "acilis_bakiye", "ucret", "devir_kum_matrah"}
ORDER = {"depolar": "ad", "urunler": "kod", "cariler": "unvan", "hesaplar": "ad", "personel": "ad, soyad"}
SEARCH = {"urunler": ["kod", "ad", "kategori", "barkod"], "cariler": ["unvan", "vkn_tckn", "telefon"],
          "personel": ["ad", "soyad", "tckn", "gorev"], "depolar": ["ad"], "hesaplar": ["ad"]}
REFS = {
    "urunler": [("stok_hareketleri", "urun_id"), ("belge_kalemleri", "urun_id")],
    "depolar": [("stok_hareketleri", "depo_id")],
    "cariler": [("belgeler", "cari_id"), ("kasa_hareketleri", "cari_id"), ("stok_hareketleri", "cari_id")],
    "hesaplar": [("kasa_hareketleri", "hesap_id")],
    "personel": [("bordrolar", "personel_id"), ("puantaj", "personel_id"), ("kasa_hareketleri", "personel_id")],
}


def validate(table, data):
    if table == "urunler":
        if not (data.get("kod") or "").strip() or not (data.get("ad") or "").strip():
            raise ApiError("Ürün kodu ve adı zorunludur.")
        if data.get("birim") and data["birim"] not in ubl.BIRIMLER:
            raise ApiError("Geçersiz birim.")
    if table == "cariler":
        if not (data.get("unvan") or "").strip():
            raise ApiError("Ünvan zorunludur.")
        v = (data.get("vkn_tckn") or "").strip()
        if v and (not v.isdigit() or len(v) not in (10, 11)):
            raise ApiError("VKN 10, TCKN 11 haneli rakam olmalıdır.")
    if table == "personel":
        if not data.get("ad") or not data.get("soyad") or not data.get("ise_giris"):
            raise ApiError("Ad, soyad ve işe giriş tarihi zorunludur.")
        t = (data.get("tckn") or "").strip()
        if t and (not t.isdigit() or len(t) != 11):
            raise ApiError("TC kimlik no 11 haneli olmalıdır.")
    if table in ("depolar", "hesaplar") and not (data.get("ad") or "").strip():
        raise ApiError("Ad zorunludur.")


def crud_list(con, table, q):
    sql = f"SELECT * FROM {table}"
    where, args = [], []
    if q.get("q"):
        like = f"%{q['q']}%"
        where.append("(" + " OR ".join(f"{c} LIKE ?" for c in SEARCH[table]) + ")")
        args += [like] * len(SEARCH[table])
    if q.get("aktif") in ("0", "1"):
        where.append("aktif = ?")
        args.append(int(q["aktif"]))
    if table == "cariler" and q.get("tip"):
        where.append("(tip = ? OR tip = 'HER_IKISI')")
        args.append(q["tip"])
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY {ORDER[table]}"
    return rows(con.execute(sql, args))


def crud_save(con, table, data, rid=None):
    fields = [f for f in CRUD[table] if f in data]
    vals = []
    for f in fields:
        v = data[f]
        if f in NUMERIC:
            v = num(v)
        elif f in ("aktif", "efatura_mukellefi"):
            v = 1 if v in (1, True, "1", "true", "on") else 0
        elif f == "devir_yili":
            v = int(num(v))
        elif isinstance(v, str):
            v = v.strip()
        vals.append(v)
    merged = dict(data)
    if rid:
        old = one(con.execute(f"SELECT * FROM {table} WHERE id=?", (rid,)))
        if not old:
            raise ApiError("Kayıt bulunamadı.", 404)
        old.update(merged)
        merged = old
    validate(table, merged)
    try:
        if rid:
            con.execute(f"UPDATE {table} SET " + ", ".join(f"{f}=?" for f in fields) + " WHERE id=?",
                        vals + [rid])
            return rid
        cur = con.execute(f"INSERT INTO {table} ({', '.join(fields)}) VALUES ({', '.join('?' * len(fields))})",
                          vals)
        return cur.lastrowid
    except sqlite3.IntegrityError as ex:
        if "UNIQUE" in str(ex):
            raise ApiError("Bu kod/ad ile kayıt zaten var.")
        raise


def crud_delete(con, table, rid):
    for t, c in REFS.get(table, []):
        if con.execute(f"SELECT 1 FROM {t} WHERE {c}=? LIMIT 1", (rid,)).fetchone():
            con.execute(f"UPDATE {table} SET aktif=0 WHERE id=?", (rid,))
            return {"pasif": True, "mesaj": "Kaydın hareketleri olduğu için silinmedi, pasif yapıldı."}
    con.execute(f"DELETE FROM {table} WHERE id=?", (rid,))
    return {"silindi": True}


# ---------------------------------------------------------------- Stok
def stok_miktari(con, urun_id, depo_id=None, haric_belge=None):
    sql = ("SELECT COALESCE(SUM(CASE WHEN yon='GIRIS' THEN miktar ELSE -miktar END),0) "
           "FROM stok_hareketleri WHERE urun_id=?")
    args = [urun_id]
    if depo_id:
        sql += " AND depo_id=?"
        args.append(depo_id)
    if haric_belge:
        sql += " AND (belge_id IS NULL OR belge_id<>?)"
        args.append(haric_belge)
    return con.execute(sql, args).fetchone()[0]


def eksi_stok_kontrol(con, ayar, cikislar, depo_id):
    """cikislar: {urun_id: miktar}"""
    if ayar.get("eksi_stok_izin") == "1":
        return
    hatalar = []
    for uid, m in cikislar.items():
        mevcut = stok_miktari(con, uid, depo_id)
        if mevcut + 1e-9 < m:
            u = one(con.execute("SELECT kod, ad, birim FROM urunler WHERE id=?", (uid,)))
            hatalar.append(f"{u['kod']} {u['ad']}: depoda {r2(mevcut)} {u['birim']} var, {r2(m)} isteniyor")
    if hatalar:
        raise ApiError("Yetersiz stok:\n" + "\n".join(hatalar) +
                       "\n(Eksi stoğa izin vermek için Ayarlar > Genel bölümünü kullanın.)")


def stok_durum(con, q):
    depo_id = q.get("depo_id")
    args = []
    dep = ""
    if depo_id:
        dep = " AND h.depo_id=?"
        args.append(depo_id)
    sql = f"""SELECT u.*,
        COALESCE(SUM(CASE WHEN h.yon='GIRIS' THEN h.miktar END),0) AS giris,
        COALESCE(SUM(CASE WHEN h.yon='CIKIS' THEN h.miktar END),0) AS cikis,
        COALESCE(SUM(CASE WHEN h.yon='GIRIS' THEN h.miktar ELSE -h.miktar END),0) AS miktar,
        (SELECT SUM(miktar*birim_fiyat)/NULLIF(SUM(miktar),0) FROM stok_hareketleri x
           WHERE x.urun_id=u.id AND x.yon='GIRIS' AND x.birim_fiyat>0) AS ort_maliyet
        FROM urunler u LEFT JOIN stok_hareketleri h ON h.urun_id=u.id{dep}
        WHERE u.aktif=1"""
    if q.get("q"):
        sql += " AND (u.kod LIKE ? OR u.ad LIKE ? OR u.kategori LIKE ?)"
        args += [f"%{q['q']}%"] * 3
    sql += " GROUP BY u.id ORDER BY u.kod"
    out = rows(con.execute(sql, args))
    for r in out:
        r["ort_maliyet"] = r2(r["ort_maliyet"] or r["alis_fiyat"] or 0)
        r["deger"] = r2(r["miktar"] * r["ort_maliyet"])
        r["kritik"] = r["kritik_stok"] > 0 and r["miktar"] <= r["kritik_stok"]
        r["depolar"] = rows(con.execute(
            """SELECT d.ad, SUM(CASE WHEN h.yon='GIRIS' THEN h.miktar ELSE -h.miktar END) AS miktar
               FROM stok_hareketleri h JOIN depolar d ON d.id=h.depo_id WHERE h.urun_id=?
               GROUP BY d.id HAVING ABS(miktar) > 0.00001""", (r["id"],)))
    if q.get("kritik") == "1":
        out = [r for r in out if r["kritik"]]
    return out


def stok_hareket_list(con, q):
    sql = """SELECT h.*, u.kod AS urun_kod, u.ad AS urun_ad, u.birim, d.ad AS depo_ad, c.unvan AS cari_unvan,
             b.belge_no, b.tur AS belge_tur
             FROM stok_hareketleri h JOIN urunler u ON u.id=h.urun_id JOIN depolar d ON d.id=h.depo_id
             LEFT JOIN cariler c ON c.id=h.cari_id LEFT JOIN belgeler b ON b.id=h.belge_id WHERE 1=1"""
    args = []
    for k, col in (("urun_id", "h.urun_id"), ("depo_id", "h.depo_id"), ("yon", "h.yon"), ("sebep", "h.sebep")):
        if q.get(k):
            sql += f" AND {col}=?"
            args.append(q[k])
    if q.get("bas"):
        sql += " AND h.tarih>=?"
        args.append(q["bas"])
    if q.get("bit"):
        sql += " AND h.tarih<=?"
        args.append(q["bit"])
    sql += " ORDER BY h.tarih DESC, h.id DESC LIMIT 2000"
    return rows(con.execute(sql, args))


STOK_SEBEPLERI = {
    "GIRIS": ["ALIS", "URETIM", "IADE", "SAYIM", "ACILIS", "DIGER"],
    "CIKIS": ["SATIS", "URETIM_SARF", "FIRE", "IADE", "SAYIM", "NUMUNE", "DIGER"],
}


def stok_hareket_ekle(con, ayar, d):
    yon = d.get("yon")
    if yon not in ("GIRIS", "CIKIS"):
        raise ApiError("Hareket yönü seçiniz.")
    kalemler = d.get("kalemler") or [d]
    depo_id = int(d.get("depo_id") or 0)
    if not depo_id:
        raise ApiError("Depo seçiniz.")
    tarih = d.get("tarih") or today()
    sebep = d.get("sebep") or ("ALIS" if yon == "GIRIS" else "SATIS")
    cikis = {}
    temiz = []
    for k in kalemler:
        uid = int(k.get("urun_id") or 0)
        m = num(k.get("miktar"))
        if not uid or m <= 0:
            continue
        temiz.append((uid, m, num(k.get("birim_fiyat"))))
        cikis[uid] = cikis.get(uid, 0) + m
    if not temiz:
        raise ApiError("En az bir ürün ve pozitif miktar giriniz.")
    if yon == "CIKIS":
        eksi_stok_kontrol(con, ayar, cikis, depo_id)
    for uid, m, f in temiz:
        con.execute("""INSERT INTO stok_hareketleri(tarih, urun_id, depo_id, yon, sebep, miktar, birim_fiyat,
                       cari_id, aciklama) VALUES (?,?,?,?,?,?,?,?,?)""",
                    (tarih, uid, depo_id, yon, sebep, m, f, d.get("cari_id") or None, d.get("aciklama", "")))
    return {"eklendi": len(temiz)}


def stok_transfer(con, ayar, d):
    kaynak, hedef = int(d.get("kaynak_depo_id") or 0), int(d.get("hedef_depo_id") or 0)
    if not kaynak or not hedef or kaynak == hedef:
        raise ApiError("Farklı kaynak ve hedef depo seçiniz.")
    uid, m = int(d.get("urun_id") or 0), num(d.get("miktar"))
    if not uid or m <= 0:
        raise ApiError("Ürün ve miktar giriniz.")
    eksi_stok_kontrol(con, ayar, {uid: m}, kaynak)
    kod = uuid.uuid4().hex[:12]
    tarih = d.get("tarih") or today()
    for dep, yon in ((kaynak, "CIKIS"), (hedef, "GIRIS")):
        con.execute("""INSERT INTO stok_hareketleri(tarih, urun_id, depo_id, yon, sebep, miktar, transfer_kodu,
                       aciklama) VALUES (?,?,?,?, 'TRANSFER', ?,?,?)""",
                    (tarih, uid, dep, yon, m, kod, d.get("aciklama", "")))
    return {"ok": True}


def stok_sayim(con, d):
    """Sayım: girilen fiili miktara göre fark kadar SAYIM hareketi oluşturur."""
    depo_id = int(d.get("depo_id") or 0)
    if not depo_id:
        raise ApiError("Depo seçiniz.")
    tarih = d.get("tarih") or today()
    n = 0
    for k in d.get("kalemler", []):
        uid = int(k.get("urun_id") or 0)
        if not uid or k.get("sayilan") in (None, ""):
            continue
        fark = num(k["sayilan"]) - stok_miktari(con, uid, depo_id)
        if abs(fark) < 1e-9:
            continue
        con.execute("""INSERT INTO stok_hareketleri(tarih, urun_id, depo_id, yon, sebep, miktar, aciklama)
                       VALUES (?,?,?,?, 'SAYIM', ?, ?)""",
                    (tarih, uid, depo_id, "GIRIS" if fark > 0 else "CIKIS", abs(fark), "Sayım farkı"))
        n += 1
    return {"duzeltilen": n}


# ---------------------------------------------------------------- Belgeler
def hesapla_kalemler(kalemler):
    out = []
    ara = isk = kdv = 0.0
    for i, k in enumerate(kalemler, 1):
        m = num(k.get("miktar"), 1)
        f = num(k.get("birim_fiyat"))
        io = num(k.get("iskonto_orani"))
        ko = num(k.get("kdv_orani"), 20)
        brut = r2(m * f)
        it = r2(brut * io / 100)
        tutar = r2(brut - it)
        kt = r2(tutar * ko / 100)
        ara += brut
        isk += it
        kdv += kt
        out.append(dict(sira=i, urun_id=k.get("urun_id") or None, aciklama=(k.get("aciklama") or "").strip(),
                        miktar=m, birim=k.get("birim") or "ADET", birim_fiyat=f, iskonto_orani=io,
                        kdv_orani=ko, tutar=tutar, iskonto_tutar=it, kdv_tutar=kt))
    return out, r2(ara), r2(isk), r2(kdv), r2(ara - isk + kdv)


BELGE_ALANLAR = ["tur", "yon", "senaryo", "tip", "belge_no", "tarih", "saat", "vade_tarihi", "cari_id", "depo_id",
                 "para_birimi", "aciklama", "sevk_tarihi", "plaka", "dorse_plaka", "sofor_ad", "sofor_soyad",
                 "sofor_tckn", "teslim_adresi", "kaynak_irsaliye_id"]


def belge_get(con, bid):
    b = one(con.execute("""SELECT b.*, c.unvan AS cari_unvan, d.ad AS depo_ad FROM belgeler b
                           JOIN cariler c ON c.id=b.cari_id LEFT JOIN depolar d ON d.id=b.depo_id
                           WHERE b.id=?""", (bid,)))
    if not b:
        raise ApiError("Belge bulunamadı.", 404)
    b["kalemler"] = rows(con.execute("""SELECT k.*, u.kod AS urun_kod FROM belge_kalemleri k
                                       LEFT JOIN urunler u ON u.id=k.urun_id WHERE belge_id=? ORDER BY sira""",
                                     (bid,)))
    b["tahsilatlar"] = rows(con.execute("""SELECT k.*, h.ad AS hesap_ad FROM kasa_hareketleri k
                                          JOIN hesaplar h ON h.id=k.hesap_id WHERE belge_id=?""", (bid,)))
    b["odenen"] = r2(sum(t["tutar"] for t in b["tahsilatlar"]))
    if b.get("kaynak_irsaliye_id"):
        b["kaynak_irsaliye"] = one(con.execute("SELECT id, belge_no, tarih FROM belgeler WHERE id=?",
                                               (b["kaynak_irsaliye_id"],)))
    b["faturalar"] = rows(con.execute("SELECT id, belge_no, durum FROM belgeler WHERE kaynak_irsaliye_id=?",
                                      (bid,)))
    return b


def belge_list(con, q):
    sql = """SELECT b.id, b.tur, b.yon, b.senaryo, b.tip, b.belge_no, b.tarih, b.vade_tarihi, b.genel_toplam,
             b.kdv_toplam, b.durum, b.para_birimi, b.kaynak_irsaliye_id, c.unvan AS cari_unvan,
             (SELECT COALESCE(SUM(tutar),0) FROM kasa_hareketleri k WHERE k.belge_id=b.id) AS odenen,
             (SELECT COUNT(*) FROM belgeler f WHERE f.kaynak_irsaliye_id=b.id AND f.durum<>'IPTAL') AS fatura_sayisi
             FROM belgeler b JOIN cariler c ON c.id=b.cari_id WHERE 1=1"""
    args = []
    for k in ("tur", "yon", "durum", "cari_id"):
        if q.get(k):
            sql += f" AND b.{k}=?"
            args.append(q[k])
    if q.get("bas"):
        sql += " AND b.tarih>=?"
        args.append(q["bas"])
    if q.get("bit"):
        sql += " AND b.tarih<=?"
        args.append(q["bit"])
    if q.get("q"):
        sql += " AND (b.belge_no LIKE ? OR c.unvan LIKE ?)"
        args += [f"%{q['q']}%"] * 2
    sql += " ORDER BY b.tarih DESC, b.id DESC LIMIT 2000"
    return rows(con.execute(sql, args))


def belge_save(con, d, bid=None):
    if bid:
        old = belge_get(con, bid)
        if old["durum"] != "TASLAK":
            raise ApiError("Sadece taslak belgeler düzenlenebilir. Önce iptal edip yeni belge oluşturun.")
    if d.get("tur") not in ("FATURA", "IRSALIYE"):
        raise ApiError("Belge türü geçersiz.")
    if d.get("yon") not in ("SATIS", "ALIS"):
        raise ApiError("Belge yönü geçersiz.")
    if not d.get("cari_id"):
        raise ApiError("Cari (müşteri/tedarikçi) seçiniz.")
    if not d.get("tarih"):
        raise ApiError("Tarih giriniz.")
    kalemler, ara, isk, kdv, top = hesapla_kalemler(d.get("kalemler") or [])
    kalemler = [k for k in kalemler if k["aciklama"] or k["urun_id"]]
    if not kalemler:
        raise ApiError("En az bir kalem giriniz.")
    for k in kalemler:
        if k["miktar"] <= 0:
            raise ApiError("Kalem miktarları sıfırdan büyük olmalıdır.")
        if not k["aciklama"] and k["urun_id"]:
            k["aciklama"] = con.execute("SELECT ad FROM urunler WHERE id=?", (k["urun_id"],)).fetchone()[0]
    if d["tur"] == "IRSALIYE":
        d["senaryo"] = "TEMELIRSALIYE"
        d["tip"] = "SEVK"
    else:
        d.setdefault("senaryo", "TEMELFATURA")
        d.setdefault("tip", "SATIS")
    if not d.get("depo_id"):
        d["depo_id"] = con.execute("SELECT id FROM depolar WHERE aktif=1 ORDER BY id LIMIT 1").fetchone()[0]
    vals = {k: d.get(k) for k in BELGE_ALANLAR if k in d}
    for k in ("cari_id", "depo_id", "kaynak_irsaliye_id"):
        if k in vals:
            vals[k] = int(vals[k]) if vals[k] else None
    vals.update(ara_toplam=ara, iskonto_toplam=isk, kdv_toplam=kdv, genel_toplam=top)
    if bid:
        con.execute("UPDATE belgeler SET " + ", ".join(f"{k}=?" for k in vals) + " WHERE id=?",
                    list(vals.values()) + [bid])
        con.execute("DELETE FROM belge_kalemleri WHERE belge_id=?", (bid,))
    else:
        vals["uuid"] = str(uuid.uuid4()).upper()
        cur = con.execute(f"INSERT INTO belgeler ({', '.join(vals)}) VALUES ({', '.join('?' * len(vals))})",
                          list(vals.values()))
        bid = cur.lastrowid
    for k in kalemler:
        k["belge_id"] = bid
        con.execute(f"INSERT INTO belge_kalemleri ({', '.join(k)}) VALUES ({', '.join('?' * len(k))})",
                    list(k.values()))
    return bid


def yeni_belge_no(con, ayar, b):
    if b["tur"] == "IRSALIYE":
        seri = ayar.get("seri_eirsaliye", "IRS")
    elif b["senaryo"] == "EARSIVFATURA":
        seri = ayar.get("seri_earsiv", "ARS")
    else:
        seri = ayar.get("seri_efatura", "FTR")
    seri = (seri.upper() + "XXX")[:3]
    yil = b["tarih"][:4]
    prefix = f"{seri}{yil}"
    son = con.execute("SELECT MAX(belge_no) FROM belgeler WHERE belge_no LIKE ? AND length(belge_no)=16",
                      (prefix + "%",)).fetchone()[0]
    sira = int(son[7:]) + 1 if son else 1
    return f"{prefix}{sira:09d}"


def belge_onayla(con, ayar, bid):
    b = belge_get(con, bid)
    if b["durum"] != "TASLAK":
        raise ApiError("Belge zaten onaylanmış.")
    if not b["belge_no"]:
        if b["yon"] == "ALIS":
            raise ApiError("Alış belgelerinde tedarikçinin belge numarasını giriniz.")
        b["belge_no"] = yeni_belge_no(con, ayar, b)
    stok_hareket = b["tur"] == "IRSALIYE" or not b["kaynak_irsaliye_id"]
    if stok_hareket:
        stok_yon = "CIKIS" if b["yon"] == "SATIS" else "GIRIS"
        sebep = "IADE" if b["tip"] == "IADE" else b["yon"]
        if stok_yon == "CIKIS":
            cik = {}
            for k in b["kalemler"]:
                if k["urun_id"]:
                    cik[k["urun_id"]] = cik.get(k["urun_id"], 0) + k["miktar"]
            eksi_stok_kontrol(con, ayar, cik, b["depo_id"])
        for k in b["kalemler"]:
            if not k["urun_id"]:
                continue  # hizmet kalemi
            fiyat = r2(k["tutar"] / k["miktar"]) if k["miktar"] else 0
            con.execute("""INSERT INTO stok_hareketleri(tarih, urun_id, depo_id, yon, sebep, miktar, birim_fiyat,
                           cari_id, belge_id, aciklama) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (b["tarih"], k["urun_id"], b["depo_id"], stok_yon, sebep, k["miktar"], fiyat,
                         b["cari_id"], bid, f"{b['tur'].title()} {b['belge_no']}"))
    con.execute("UPDATE belgeler SET durum='ONAYLI', belge_no=? WHERE id=?", (b["belge_no"], bid))
    return belge_get(con, bid)


def belge_iptal(con, bid):
    b = belge_get(con, bid)
    if b["durum"] == "IPTAL":
        raise ApiError("Belge zaten iptal.")
    if any(f["durum"] != "IPTAL" for f in b["faturalar"]):
        raise ApiError("Bu irsaliyeye bağlı fatura var. Önce faturayı iptal ediniz.")
    if b["tahsilatlar"]:
        raise ApiError("Belgeye bağlı tahsilat/ödeme var. Önce onları siliniz.")
    con.execute("DELETE FROM stok_hareketleri WHERE belge_id=?", (bid,))
    if b["durum"] == "TASLAK":
        con.execute("DELETE FROM belgeler WHERE id=?", (bid,))
        return {"silindi": True}
    con.execute("UPDATE belgeler SET durum='IPTAL' WHERE id=?", (bid,))
    msg = "Belge iptal edildi, stok hareketleri geri alındı."
    if b["durum"] == "GONDERILDI":
        msg += (" DİKKAT: Belge GİB'e iletilmişti. e-Fatura için alıcıyla birlikte GİB portalından / "
                "entegratörden iptal talebi yapılmalı veya iade faturası düzenlenmelidir.")
    return {"mesaj": msg}


def cari_dict(con, cid):
    return one(con.execute("SELECT * FROM cariler WHERE id=?", (cid,)))


def belge_xml(con, ayar, bid):
    b = belge_get(con, bid)
    if not b["belge_no"]:
        raise ApiError("XML için belgenin onaylanmış (numara almış) olması gerekir.")
    cari = cari_dict(con, b["cari_id"])
    if b["tur"] == "FATURA":
        irs = None
        if b.get("kaynak_irsaliye_id"):
            irs = one(con.execute("SELECT belge_no, tarih FROM belgeler WHERE id=?", (b["kaynak_irsaliye_id"],)))
        return b, cari, ubl.fatura_xml(b, b["kalemler"], cari, ayar, irs)
    return b, cari, ubl.irsaliye_xml(b, b["kalemler"], cari, ayar)


def belge_gonder(con, ayar, bid):
    b, cari, xml_text = belge_xml(con, ayar, bid)
    if b["yon"] != "SATIS":
        raise ApiError("Sadece firmanızın düzenlediği belgeler gönderilebilir.")
    if b["durum"] not in ("ONAYLI", "HATA"):
        raise ApiError("Belge önce onaylanmalı (veya zaten gönderilmiş).")
    if not ayar.get("firma_vkn") or ayar.get("firma_vkn") == "1234567890":
        raise ApiError("Ayarlar > Firma bölümünde gerçek VKN ve firma bilgilerini giriniz.")
    if not cari.get("vkn_tckn"):
        raise ApiError("Carinin VKN/TCKN bilgisi eksik.")
    if b["tur"] == "FATURA" and b["senaryo"] in ("TEMELFATURA", "TICARIFATURA") and not cari["efatura_mukellefi"]:
        raise ApiError("Cari e-Fatura mükellefi işaretli değil. e-Arşiv senaryosunu seçin veya cari kartını güncelleyin.")
    sonuc = entegrator.get(ayar).gonder(b, xml_text, cari)
    con.execute("UPDATE belgeler SET durum=?, gonderim_mesaji=?, xml_dosya=? WHERE id=?",
                (sonuc.durum if sonuc.basarili and sonuc.durum == "GONDERILDI" else
                 ("ONAYLI" if sonuc.basarili else "HATA"),
                 sonuc.mesaj, sonuc.referans if sonuc.referans.endswith(".xml") else b.get("xml_dosya", ""), bid))
    return {"basarili": sonuc.basarili, "mesaj": sonuc.mesaj}


def irsaliyeden_fatura(con, bid, senaryo=None):
    i = belge_get(con, bid)
    if i["tur"] != "IRSALIYE" or i["durum"] not in ("ONAYLI", "GONDERILDI"):
        raise ApiError("Sadece onaylı irsaliyeler faturaya dönüştürülebilir.")
    if any(f["durum"] != "IPTAL" for f in i["faturalar"]):
        raise ApiError("Bu irsaliye zaten faturalanmış.")
    cari = cari_dict(con, i["cari_id"])
    d = dict(tur="FATURA", yon=i["yon"], tarih=today(), cari_id=i["cari_id"], depo_id=i["depo_id"],
             senaryo=senaryo or ("TEMELFATURA" if cari["efatura_mukellefi"] else "EARSIVFATURA"),
             tip="SATIS", kaynak_irsaliye_id=bid, aciklama=f"{i['belge_no']} nolu irsaliyeye istinaden",
             kalemler=i["kalemler"])
    if i["yon"] == "ALIS":
        d["belge_no"] = ""
    return belge_save(con, d)


# ---------------------------------------------------------------- Cari
def cari_bakiyeler(con, q=None):
    q = q or {}
    sql = """SELECT c.id, c.unvan, c.tip, c.telefon, c.vkn_tckn,
        c.acilis_bakiye
        + COALESCE((SELECT SUM(CASE WHEN yon='SATIS' THEN genel_toplam ELSE -genel_toplam END) FROM belgeler b
                    WHERE b.cari_id=c.id AND b.tur='FATURA' AND b.durum IN ('ONAYLI','GONDERILDI')),0)
        - COALESCE((SELECT SUM(CASE WHEN yon='GIRIS' THEN tutar ELSE -tutar END) FROM kasa_hareketleri k
                    WHERE k.cari_id=c.id),0) AS bakiye
        FROM cariler c WHERE c.aktif=1"""
    args = []
    if q.get("tip"):
        sql += " AND (c.tip=? OR c.tip='HER_IKISI')"
        args.append(q["tip"])
    sql += " ORDER BY c.unvan"
    out = rows(con.execute(sql, args))
    for r in out:
        r["bakiye"] = r2(r["bakiye"])
    return out


def cari_ekstre(con, cid, q):
    c = cari_dict(con, cid)
    if not c:
        raise ApiError("Cari bulunamadı.", 404)
    hareketler = []
    for b in rows(con.execute("""SELECT id, tarih, belge_no, yon, tip, genel_toplam FROM belgeler WHERE cari_id=?
                                 AND tur='FATURA' AND durum IN ('ONAYLI','GONDERILDI')""", (cid,))):
        borc = b["genel_toplam"] if b["yon"] == "SATIS" else 0
        alacak = b["genel_toplam"] if b["yon"] == "ALIS" else 0
        ad = ("Satış" if b["yon"] == "SATIS" else "Alış") + (" İade" if b["tip"] == "IADE" else "") + " Faturası"
        hareketler.append(dict(tarih=b["tarih"], islem=ad, belge_no=b["belge_no"], borc=borc, alacak=alacak,
                               belge_id=b["id"]))
    for k in rows(con.execute("""SELECT k.*, h.ad AS hesap_ad FROM kasa_hareketleri k JOIN hesaplar h
                                 ON h.id=k.hesap_id WHERE cari_id=?""", (cid,))):
        hareketler.append(dict(tarih=k["tarih"], islem=("Tahsilat" if k["yon"] == "GIRIS" else "Ödeme") +
                               f" ({k['hesap_ad']})", belge_no=k["belge_no"],
                               borc=k["tutar"] if k["yon"] == "CIKIS" else 0,
                               alacak=k["tutar"] if k["yon"] == "GIRIS" else 0, aciklama=k["aciklama"]))
    hareketler.sort(key=lambda h: h["tarih"])
    bakiye = c["acilis_bakiye"] or 0
    out = [dict(tarih="", islem="Açılış bakiyesi", belge_no="", borc=max(bakiye, 0), alacak=max(-bakiye, 0),
                bakiye=r2(bakiye))]
    for h in hareketler:
        bakiye += h["borc"] - h["alacak"]
        h["bakiye"] = r2(bakiye)
        out.append(h)
    if q.get("bas"):
        out = [out[0]] + [h for h in out[1:] if h["tarih"] >= q["bas"]]
    return {"cari": c, "hareketler": out, "bakiye": r2(bakiye)}


# ---------------------------------------------------------------- Kasa / Banka
def hesap_bakiyeler(con):
    out = rows(con.execute("""SELECT h.*, h.acilis_bakiye + COALESCE((SELECT SUM(CASE WHEN yon='GIRIS' THEN tutar
                              ELSE -tutar END) FROM kasa_hareketleri k WHERE k.hesap_id=h.id),0) AS bakiye
                              FROM hesaplar h WHERE aktif=1 ORDER BY h.id"""))
    for r in out:
        r["bakiye"] = r2(r["bakiye"])
    return out


def kasa_list(con, q):
    sql = """SELECT k.*, h.ad AS hesap_ad, c.unvan AS cari_unvan, p.ad || ' ' || p.soyad AS personel_ad,
             b.belge_no AS fatura_no FROM kasa_hareketleri k JOIN hesaplar h ON h.id=k.hesap_id
             LEFT JOIN cariler c ON c.id=k.cari_id LEFT JOIN personel p ON p.id=k.personel_id
             LEFT JOIN belgeler b ON b.id=k.belge_id WHERE 1=1"""
    args = []
    for k in ("hesap_id", "yon", "kategori", "cari_id", "personel_id"):
        if q.get(k):
            sql += f" AND k.{k}=?"
            args.append(q[k])
    if q.get("bas"):
        sql += " AND k.tarih>=?"
        args.append(q["bas"])
    if q.get("bit"):
        sql += " AND k.tarih<=?"
        args.append(q["bit"])
    if q.get("q"):
        sql += " AND (k.aciklama LIKE ? OR c.unvan LIKE ? OR k.belge_no LIKE ?)"
        args += [f"%{q['q']}%"] * 3
    sql += " ORDER BY k.tarih DESC, k.id DESC LIMIT 3000"
    return rows(con.execute(sql, args))


def kasa_ekle(con, d):
    if d.get("yon") not in ("GIRIS", "CIKIS"):
        raise ApiError("Giriş veya çıkış seçiniz.")
    t = num(d.get("tutar"))
    if t <= 0:
        raise ApiError("Tutar sıfırdan büyük olmalıdır.")
    if not d.get("hesap_id"):
        raise ApiError("Kasa/banka hesabı seçiniz.")
    if not d.get("kategori"):
        raise ApiError("Kategori seçiniz.")
    cari_id = d.get("cari_id") or None
    belge_id = d.get("belge_id") or None
    if belge_id:
        b = one(con.execute("SELECT cari_id, durum FROM belgeler WHERE id=?", (belge_id,)))
        if not b or b["durum"] not in ("ONAYLI", "GONDERILDI"):
            raise ApiError("Tahsilat/ödeme sadece onaylı faturaya bağlanabilir.")
        cari_id = b["cari_id"]
    cur = con.execute("""INSERT INTO kasa_hareketleri(tarih, hesap_id, yon, tutar, kategori, cari_id, personel_id,
                         belge_id, belge_no, aciklama) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                      (d.get("tarih") or today(), int(d["hesap_id"]), d["yon"], r2(t), d["kategori"], cari_id,
                       d.get("personel_id") or None, belge_id, d.get("belge_no", ""), d.get("aciklama", "")))
    return cur.lastrowid


def kasa_sil(con, kid):
    k = one(con.execute("SELECT * FROM kasa_hareketleri WHERE id=?", (kid,)))
    if not k:
        raise ApiError("Kayıt bulunamadı.", 404)
    if k["transfer_kodu"]:
        con.execute("DELETE FROM kasa_hareketleri WHERE transfer_kodu=?", (k["transfer_kodu"],))
    else:
        con.execute("DELETE FROM kasa_hareketleri WHERE id=?", (kid,))
    if k["bordro_id"]:
        con.execute("UPDATE bordrolar SET odendi=0 WHERE id=?", (k["bordro_id"],))
    return {"silindi": True}


def kasa_transfer(con, d):
    a, b = int(d.get("kaynak_hesap_id") or 0), int(d.get("hedef_hesap_id") or 0)
    t = num(d.get("tutar"))
    if not a or not b or a == b or t <= 0:
        raise ApiError("Farklı iki hesap ve pozitif tutar giriniz.")
    kod = uuid.uuid4().hex[:12]
    for h, yon in ((a, "CIKIS"), (b, "GIRIS")):
        con.execute("""INSERT INTO kasa_hareketleri(tarih, hesap_id, yon, tutar, kategori, transfer_kodu, aciklama)
                       VALUES (?,?,?,?, 'Virman', ?, ?)""", (d.get("tarih") or today(), h, yon, r2(t), kod,
                                                             d.get("aciklama", "Hesaplar arası virman")))
    return {"ok": True}


# ---------------------------------------------------------------- Raporlar
def gelir_gider(con, q):
    bas = q.get("bas") or today()[:4] + "-01-01"
    bit = q.get("bit") or today()
    kat = rows(con.execute("""SELECT yon, kategori, SUM(tutar) AS tutar, COUNT(*) AS adet FROM kasa_hareketleri
                              WHERE tarih BETWEEN ? AND ? AND kategori<>'Virman' GROUP BY yon, kategori
                              ORDER BY yon, tutar DESC""", (bas, bit)))
    aylik = rows(con.execute("""SELECT substr(tarih,1,7) AS ay,
                                SUM(CASE WHEN yon='GIRIS' THEN tutar ELSE 0 END) AS giris,
                                SUM(CASE WHEN yon='CIKIS' THEN tutar ELSE 0 END) AS cikis
                                FROM kasa_hareketleri WHERE tarih BETWEEN ? AND ? AND kategori<>'Virman'
                                GROUP BY ay ORDER BY ay""", (bas, bit)))
    fat = rows(con.execute("""SELECT yon, tip, COUNT(*) AS adet, SUM(ara_toplam-iskonto_toplam) AS matrah,
                              SUM(kdv_toplam) AS kdv, SUM(genel_toplam) AS toplam FROM belgeler
                              WHERE tur='FATURA' AND durum IN ('ONAYLI','GONDERILDI') AND tarih BETWEEN ? AND ?
                              GROUP BY yon, tip""", (bas, bit)))
    bord = one(con.execute("""SELECT SUM(toplam_brut) AS brut, SUM(net_ucret) AS net,
                              SUM(sgk_isci+issizlik_isci+sgk_isveren+issizlik_isveren) AS sgk,
                              SUM(gelir_vergisi+damga_vergisi) AS vergi, SUM(isveren_maliyet) AS maliyet
                              FROM bordrolar WHERE printf('%04d-%02d-01', yil, ay) BETWEEN ? AND ?""",
                           (bas[:8] + "01", bit)))
    giris = sum(r["tutar"] for r in kat if r["yon"] == "GIRIS")
    cikis = sum(r["tutar"] for r in kat if r["yon"] == "CIKIS")
    satis = sum((r["matrah"] or 0) * (-1 if r["tip"] == "IADE" else 1) for r in fat if r["yon"] == "SATIS")
    alis = sum((r["matrah"] or 0) * (-1 if r["tip"] == "IADE" else 1) for r in fat if r["yon"] == "ALIS")
    kdv_h = sum((r["kdv"] or 0) * (-1 if r["tip"] == "IADE" else 1) for r in fat if r["yon"] == "SATIS")
    kdv_i = sum((r["kdv"] or 0) * (-1 if r["tip"] == "IADE" else 1) for r in fat if r["yon"] == "ALIS")
    return dict(bas=bas, bit=bit, kategoriler=kat, aylik=aylik, faturalar=fat, bordro=bord,
                nakit_giris=r2(giris), nakit_cikis=r2(cikis), nakit_net=r2(giris - cikis),
                satis_matrah=r2(satis), alis_matrah=r2(alis), hesaplanan_kdv=r2(kdv_h), indirilecek_kdv=r2(kdv_i),
                odenecek_kdv=r2(kdv_h - kdv_i))


def dashboard(con):
    t = today()
    ay_bas = t[:8] + "01"
    hes = hesap_bakiyeler(con)
    cb = cari_bakiyeler(con)
    kritik = [r for r in stok_durum(con, {}) if r["kritik"]]
    ay = one(con.execute("""SELECT SUM(CASE WHEN yon='GIRIS' THEN tutar ELSE 0 END) AS giris,
                            SUM(CASE WHEN yon='CIKIS' THEN tutar ELSE 0 END) AS cikis FROM kasa_hareketleri
                            WHERE tarih>=? AND kategori<>'Virman'""", (ay_bas,)))
    satis = con.execute("""SELECT COALESCE(SUM(genel_toplam),0) FROM belgeler WHERE tur='FATURA' AND yon='SATIS'
                           AND tip<>'IADE' AND durum IN ('ONAYLI','GONDERILDI') AND tarih>=?""", (ay_bas,)).fetchone()[0]
    taslak = con.execute("SELECT COUNT(*) FROM belgeler WHERE durum='TASLAK'").fetchone()[0]
    gonderilmemis = con.execute("""SELECT COUNT(*) FROM belgeler WHERE yon='SATIS' AND durum IN ('ONAYLI','HATA')
                                   """).fetchone()[0]
    vadesi = rows(con.execute("""SELECT b.id, b.belge_no, b.vade_tarihi, b.genel_toplam, c.unvan AS cari_unvan,
                   b.genel_toplam - COALESCE((SELECT SUM(tutar) FROM kasa_hareketleri k WHERE k.belge_id=b.id),0)
                   AS kalan FROM belgeler b JOIN cariler c ON c.id=b.cari_id WHERE b.tur='FATURA' AND b.yon='SATIS'
                   AND b.durum IN ('ONAYLI','GONDERILDI') AND b.vade_tarihi<>'' AND b.vade_tarihi<=?
                   AND kalan > 0.01 ORDER BY b.vade_tarihi LIMIT 10""", (t,)))
    bugun_icerde = con.execute("""SELECT COUNT(*) FROM puantaj WHERE tarih=? AND giris_saati<>''
                                  AND (cikis_saati='' OR cikis_saati IS NULL)""", (t,)).fetchone()[0]
    son_hareket = stok_hareket_list(con, {})[:8]
    return dict(hesaplar=hes, toplam_nakit=r2(sum(h["bakiye"] for h in hes)),
                alacak=r2(sum(c["bakiye"] for c in cb if c["bakiye"] > 0)),
                borc=r2(-sum(c["bakiye"] for c in cb if c["bakiye"] < 0)),
                kritik_stok=kritik[:15], kritik_sayi=len(kritik), ay_giris=r2(ay["giris"] or 0),
                ay_cikis=r2(ay["cikis"] or 0), ay_satis=r2(satis), taslak=taslak, gonderilmemis=gonderilmemis,
                vadesi_gecen=vadesi, icerdeki_personel=bugun_icerde, son_stok=son_hareket)


# ---------------------------------------------------------------- Personel / Puantaj / Bordro
EKSIK_GUN_DURUMLARI = ("UCRETSIZ_IZIN", "DEVAMSIZ", "RAPORLU")


def saat_fark(giris, cikis):
    try:
        g = datetime.datetime.strptime(giris, "%H:%M")
        c = datetime.datetime.strptime(cikis, "%H:%M")
    except (ValueError, TypeError):
        return None
    if c < g:
        c += datetime.timedelta(days=1)
    return (c - g).total_seconds() / 3600


def otomatik_fm(ayar, giris, cikis):
    h = saat_fark(giris, cikis)
    if h is None:
        return 0.0
    calisma = h - num(ayar.get("mola_saat"), 1)
    return round(max(0.0, calisma - num(ayar.get("gunluk_calisma_saati"), 7.5)) * 2) / 2  # yarım saat yuvarla


def puantaj_ay(con, yil, ay):
    import calendar
    gun_sayisi = calendar.monthrange(yil, ay)[1]
    bas, bit = f"{yil:04d}-{ay:02d}-01", f"{yil:04d}-{ay:02d}-{gun_sayisi:02d}"
    pers = rows(con.execute("""SELECT id, ad, soyad, gorev, ise_giris, isten_cikis FROM personel
                               WHERE ise_giris<=? AND (isten_cikis='' OR isten_cikis IS NULL OR isten_cikis>=?)
                               ORDER BY ad, soyad""", (bit, bas)))
    kayit = rows(con.execute("SELECT * FROM puantaj WHERE tarih BETWEEN ? AND ?", (bas, bit)))
    m = {}
    for k in kayit:
        m.setdefault(k["personel_id"], {})[k["tarih"]] = k
    for p in pers:
        p["gunler"] = m.get(p["id"], {})
        p["fazla_mesai"] = sum(k["fazla_mesai_saat"] or 0 for k in p["gunler"].values())
        p["eksik_gun"] = sum(1 for k in p["gunler"].values() if k["durum"] in EKSIK_GUN_DURUMLARI)
    return {"yil": yil, "ay": ay, "gun_sayisi": gun_sayisi, "personel": pers}


def puantaj_kaydet(con, ayar, d):
    n = 0
    for k in d.get("kayitlar", []):
        pid, tarih = int(k["personel_id"]), k["tarih"]
        durum = k.get("durum") or "CALISTI"
        if durum == "SIL":
            con.execute("DELETE FROM puantaj WHERE personel_id=? AND tarih=?", (pid, tarih))
            continue
        g, c = k.get("giris_saati", "") or "", k.get("cikis_saati", "") or ""
        fm = k.get("fazla_mesai_saat")
        fm = otomatik_fm(ayar, g, c) if fm in (None, "") and g and c else num(fm)
        con.execute("""INSERT INTO puantaj(personel_id, tarih, durum, giris_saati, cikis_saati, fazla_mesai_saat,
                       aciklama) VALUES (?,?,?,?,?,?,?) ON CONFLICT(personel_id, tarih) DO UPDATE SET
                       durum=excluded.durum, giris_saati=excluded.giris_saati, cikis_saati=excluded.cikis_saati,
                       fazla_mesai_saat=excluded.fazla_mesai_saat, aciklama=excluded.aciklama""",
                    (pid, tarih, durum, g, c, fm, k.get("aciklama", "")))
        n += 1
    return {"kaydedilen": n}


def giris_cikis_bugun(con):
    t = today()
    pers = rows(con.execute("""SELECT p.id, p.ad, p.soyad, p.gorev, z.giris_saati, z.cikis_saati, z.durum,
                               z.fazla_mesai_saat FROM personel p LEFT JOIN puantaj z ON z.personel_id=p.id
                               AND z.tarih=? WHERE p.aktif=1 AND (p.isten_cikis='' OR p.isten_cikis IS NULL)
                               ORDER BY p.ad""", (t,)))
    return {"tarih": t, "personel": pers}


def giris_cikis_bas(con, ayar, d):
    pid = int(d["personel_id"])
    t = today()
    saat = d.get("saat") or datetime.datetime.now().strftime("%H:%M")
    k = one(con.execute("SELECT * FROM puantaj WHERE personel_id=? AND tarih=?", (pid, t)))
    if d.get("islem") == "GIRIS":
        if k:
            con.execute("UPDATE puantaj SET giris_saati=?, durum='CALISTI' WHERE id=?", (saat, k["id"]))
        else:
            con.execute("INSERT INTO puantaj(personel_id, tarih, durum, giris_saati) VALUES (?,?, 'CALISTI', ?)",
                        (pid, t, saat))
    else:
        if not k or not k["giris_saati"]:
            raise ApiError("Bugün için giriş kaydı yok.")
        fm = otomatik_fm(ayar, k["giris_saati"], saat)
        con.execute("UPDATE puantaj SET cikis_saati=?, fazla_mesai_saat=? WHERE id=?", (saat, fm, k["id"]))
    return giris_cikis_bugun(con)


def bordro_list(con, yil, ay):
    return rows(con.execute("""SELECT b.*, p.ad, p.soyad, p.tckn, p.gorev, p.iban FROM bordrolar b
                               JOIN personel p ON p.id=b.personel_id WHERE yil=? AND ay=? ORDER BY p.ad, p.soyad""",
                            (yil, ay)))


def bordro_hesapla(con, ayar, d):
    yil, ay = int(d["yil"]), int(d["ay"])
    p = bordro.Parametreler(ayar)
    ekler = {str(k): v for k, v in (d.get("ekler") or {}).items()}
    import calendar
    son = calendar.monthrange(yil, ay)[1]
    bas, bit = f"{yil:04d}-{ay:02d}-01", f"{yil:04d}-{ay:02d}-{son:02d}"
    pers = rows(con.execute("""SELECT * FROM personel WHERE ise_giris<=? AND
                               (isten_cikis='' OR isten_cikis IS NULL OR isten_cikis>=?)""", (bit, bas)))
    sonuc = []
    for per in pers:
        mevcut = one(con.execute("SELECT * FROM bordrolar WHERE yil=? AND ay=? AND personel_id=?",
                                 (yil, ay, per["id"])))
        if mevcut and mevcut["odendi"]:
            sonuc.append(mevcut)
            continue
        pz = one(con.execute(f"""SELECT COALESCE(SUM(fazla_mesai_saat),0) AS fm,
                     SUM(CASE WHEN durum IN ({','.join('?' * len(EKSIK_GUN_DURUMLARI))}) THEN 1 ELSE 0 END) AS eksik
                     FROM puantaj WHERE personel_id=? AND tarih BETWEEN ? AND ?""",
                             (*EKSIK_GUN_DURUMLARI, per["id"], bas, bit)))
        gun = bordro.calisma_gunu(yil, ay, per["ise_giris"], per["isten_cikis"], pz["eksik"] or 0)
        onceki = con.execute("""SELECT COALESCE(SUM(gv_matrah),0) FROM bordrolar WHERE personel_id=? AND yil=?
                                AND ay<?""", (per["id"], yil, ay)).fetchone()[0]
        if int(per.get("devir_yili") or 0) == yil:
            onceki += per.get("devir_kum_matrah") or 0
        avans = con.execute("""SELECT COALESCE(SUM(tutar),0) FROM kasa_hareketleri WHERE personel_id=?
                               AND kategori='Personel Avansı' AND yon='CIKIS' AND tarih BETWEEN ? AND ?""",
                            (per["id"], bas, bit)).fetchone()[0]
        e = ekler.get(str(per["id"]), {})
        brut = per["ucret"]
        if per["ucret_tipi"] == "NET":
            brut = bordro.netten_brute(p, ay, 30, per["ucret"], onceki)
        fm_saat = num(e.get("fazla_mesai_saat"), pz["fm"] or 0)
        r = bordro.hesapla(p, ay, gun, brut, fazla_mesai_saat=fm_saat, ek_odeme=num(e.get("ek_odeme")),
                           onceki_kum_matrah=onceki, avans=avans, diger_kesinti=num(e.get("diger_kesinti")))
        r.update(yil=yil, ay=ay, personel_id=per["id"])
        if mevcut:
            con.execute("DELETE FROM bordrolar WHERE id=?", (mevcut["id"],))
        con.execute(f"INSERT INTO bordrolar ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})", list(r.values()))
    # sonraki ayların kümülatifi değişmiş olabilir: uyarı
    sonraki = con.execute("SELECT COUNT(*) FROM bordrolar WHERE yil=? AND ay>?", (yil, ay)).fetchone()[0]
    return {"bordrolar": bordro_list(con, yil, ay),
            "uyari": "Sonraki aylara ait bordrolar var; kümülatif matrah için onları da yeniden hesaplayın."
            if sonraki else ""}


def bordro_ode(con, bid, d):
    b = one(con.execute("""SELECT b.*, p.ad, p.soyad FROM bordrolar b JOIN personel p ON p.id=b.personel_id
                           WHERE b.id=?""", (bid,)))
    if not b:
        raise ApiError("Bordro bulunamadı.", 404)
    if b["odendi"]:
        raise ApiError("Bu maaş zaten ödenmiş.")
    if not d.get("hesap_id"):
        raise ApiError("Ödemenin yapılacağı kasa/banka hesabını seçiniz.")
    if b["odenecek_net"] > 0:
        con.execute("""INSERT INTO kasa_hareketleri(tarih, hesap_id, yon, tutar, kategori, personel_id, bordro_id,
                       aciklama) VALUES (?,?, 'CIKIS', ?, 'Maaş', ?, ?, ?)""",
                    (d.get("tarih") or today(), int(d["hesap_id"]), b["odenecek_net"], b["personel_id"], bid,
                     f"{b['ay']:02d}/{b['yil']} maaşı - {b['ad']} {b['soyad']}"))
    con.execute("UPDATE bordrolar SET odendi=1 WHERE id=?", (bid,))
    return {"ok": True}


def bordro_sil(con, yil, ay):
    n = con.execute("DELETE FROM bordrolar WHERE yil=? AND ay=? AND odendi=0", (yil, ay)).rowcount
    return {"silinen": n}


# ---------------------------------------------------------------- Yazdırma (HTML)
def fmt(x, dec=2):
    s = f"{float(x or 0):,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def h(x):
    from html import escape
    return escape(str(x if x is not None else ""))


PRINT_CSS = """body{font-family:Segoe UI,Arial,sans-serif;font-size:12px;margin:24px;color:#111}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #999;padding:4px 6px}th{background:#eee}
.r{text-align:right}.box{display:flex;justify-content:space-between;gap:24px;margin-bottom:16px}
.box div{flex:1}.no-border td{border:none;padding:2px}h2{margin:0 0 8px}
@media print{.np{display:none}}"""


def yazdir_belge(con, ayar, bid):
    b = belge_get(con, bid)
    c = cari_dict(con, b["cari_id"])
    baslik = {"FATURA": "FATURA", "IRSALIYE": "SEVK İRSALİYESİ"}[b["tur"]]
    if b["tur"] == "FATURA":
        baslik = {"EARSIVFATURA": "e-ARŞİV FATURA", "TEMELFATURA": "e-FATURA", "TICARIFATURA": "e-FATURA"}.get(
            b["senaryo"], "FATURA")
    if b["yon"] == "ALIS":
        baslik = "ALIŞ " + baslik
    satirlar = "".join(
        f"<tr><td>{i}</td><td>{h(k['urun_kod'] or '')}</td><td>{h(k['aciklama'])}</td>"
        f"<td class=r>{fmt(k['miktar'], 3)} {h(k['birim'])}</td>"
        + (f"<td class=r>{fmt(k['birim_fiyat'], 4)}</td><td class=r>%{fmt(k['iskonto_orani'])}</td>"
           f"<td class=r>%{fmt(k['kdv_orani'], 0)}</td><td class=r>{fmt(k['tutar'])}</td>" if b["tur"] == "FATURA" else "")
        + "</tr>" for i, k in enumerate(b["kalemler"], 1))
    fiyat_bas = "<th>Birim Fiyat</th><th>İsk.</th><th>KDV</th><th>Tutar</th>" if b["tur"] == "FATURA" else ""
    toplam = ""
    if b["tur"] == "FATURA":
        toplam = f"""<table style="width:320px;margin-left:auto;margin-top:12px">
        <tr><td>Mal/Hizmet Toplamı</td><td class=r>{fmt(b['ara_toplam'])}</td></tr>
        <tr><td>İskonto</td><td class=r>{fmt(b['iskonto_toplam'])}</td></tr>
        <tr><td>KDV</td><td class=r>{fmt(b['kdv_toplam'])}</td></tr>
        <tr><th>Ödenecek Tutar</th><th class=r>{fmt(b['genel_toplam'])} {h(b['para_birimi'])}</th></tr></table>"""
    sevk = ""
    if b["tur"] == "IRSALIYE":
        sevk = (f"<p><b>Sevk Tarihi:</b> {h(b['sevk_tarihi'] or b['tarih'])} &nbsp; <b>Plaka:</b> {h(b['plaka'])} "
                f"{h(b['dorse_plaka'])} &nbsp; <b>Şoför:</b> {h(b['sofor_ad'])} {h(b['sofor_soyad'])} "
                f"{h(b['sofor_tckn'])}<br><b>Teslim Adresi:</b> {h(b['teslim_adresi'] or c['adres'])}</p>")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{h(b['belge_no'] or 'Taslak')}</title>
<style>{PRINT_CSS}</style></head><body>
<p class=np><button onclick="print()">Yazdır</button></p>
<div class=box><div><h2>{h(ayar.get('firma_unvan'))}</h2>{h(ayar.get('firma_adres'))} {h(ayar.get('firma_ilce'))}/{h(ayar.get('firma_il'))}<br>
Tel: {h(ayar.get('firma_telefon'))}<br>V.D.: {h(ayar.get('firma_vergi_dairesi'))} VKN: {h(ayar.get('firma_vkn'))}</div>
<div style="text-align:right"><h2>{baslik}</h2>
<table class=no-border style="width:auto;margin-left:auto"><tr><td>Belge No:</td><td><b>{h(b['belge_no'] or 'TASLAK')}</b></td></tr>
<tr><td>Tarih:</td><td>{h(b['tarih'])} {h(b['saat'])}</td></tr><tr><td>Senaryo:</td><td>{h(b['senaryo'])} / {h(b['tip'])}</td></tr>
<tr><td>ETTN:</td><td style="font-size:10px">{h(b['uuid'])}</td></tr>
{f"<tr><td>Vade:</td><td>{h(b['vade_tarihi'])}</td></tr>" if b['vade_tarihi'] else ''}
{f"<tr><td>İrsaliye:</td><td>{h(b['kaynak_irsaliye']['belge_no'])}</td></tr>" if b.get('kaynak_irsaliye') else ''}
</table></div></div>
<div style="border:1px solid #999;padding:8px;margin-bottom:12px"><b>SAYIN</b><br>{h(c['unvan'])}<br>{h(c['adres'])} {h(c['ilce'])}/{h(c['il'])}<br>
V.D.: {h(c['vergi_dairesi'])} VKN/TCKN: {h(c['vkn_tckn'])}</div>
{sevk}
<table><tr><th>#</th><th>Kod</th><th>Açıklama</th><th>Miktar</th>{fiyat_bas}</tr>{satirlar}</table>
{toplam}
<p>{h(b['aciklama']).replace(chr(10), '<br>')}</p>
{f'<p>IBAN: {h(ayar.get("firma_iban"))}</p>' if ayar.get('firma_iban') and b['tur'] == 'FATURA' else ''}
</body></html>"""


def yazdir_bordro(con, ayar, yil, ay):
    liste = bordro_list(con, yil, ay)
    if not liste:
        return "<p>Bu ay için bordro yok.</p>"
    kol = [("Gün", "gun", 0), ("Brüt", "toplam_brut", 2), ("F.Mesai", "fazla_mesai_tutar", 2),
           ("SGK İşçi", "sgk_isci", 2), ("İşsizlik", "issizlik_isci", 2), ("GV Matrahı", "gv_matrah", 2),
           ("Gelir V.", "gelir_vergisi", 2), ("Damga V.", "damga_vergisi", 2), ("Net", "net_ucret", 2),
           ("Avans", "avans_kesinti", 2), ("Ödenecek", "odenecek_net", 2), ("SGK İşveren", "sgk_isveren", 2),
           ("İşsizlik İşv.", "issizlik_isveren", 2), ("Maliyet", "isveren_maliyet", 2)]
    bas = "".join(f"<th>{k}</th>" for k, _, _ in kol)
    sat = "".join("<tr><td>" + h(f"{b['ad']} {b['soyad']}") + "</td><td>" + h(b['tckn']) + "</td>" +
                  "".join(f"<td class=r>{fmt(b[c], d)}</td>" for _, c, d in kol) + "</tr>" for b in liste)
    top = "".join(f"<th class=r>{fmt(sum(b[c] for b in liste), d)}</th>" for _, c, d in kol)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Bordro {ay:02d}/{yil}</title>
<style>{PRINT_CSS} body{{font-size:11px}}</style></head><body><p class=np><button onclick="print()">Yazdır</button></p>
<h2>{h(ayar.get('firma_unvan'))} - {ay:02d}/{yil} Ücret Bordrosu</h2>
<table><tr><th>Personel</th><th>TCKN</th>{bas}</tr>{sat}<tr><th colspan=2>TOPLAM</th>{top}</tr></table>
<p style="margin-top:40px">Hazırlayan: ____________ &nbsp;&nbsp;&nbsp; Onaylayan: ____________</p></body></html>"""


# ---------------------------------------------------------------- Kullanıcılar
def kullanici_islem(con, method, p, body, ben):
    if method == "GET" and len(p) == 1:
        return rows(con.execute("SELECT id, kullanici_adi, ad, rol, aktif, son_giris, olusturma FROM kullanicilar "
                                "ORDER BY kullanici_adi"))
    if method == "POST" and len(p) == 1:
        ka = (body.get("kullanici_adi") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{3,32}", ka):
            raise ApiError("Kullanıcı adı 3-32 karakter olmalı; harf, rakam, nokta, tire içerebilir.")
        hata = auth.sifre_kontrol(body.get("sifre"))
        if hata:
            raise ApiError(hata)
        rol = body.get("rol") if body.get("rol") in auth.ROLLER else "KULLANICI"
        try:
            cur = con.execute("INSERT INTO kullanicilar(kullanici_adi, ad, sifre, rol) VALUES (?,?,?,?)",
                              (ka, body.get("ad", ""), auth.sifre_hash(body["sifre"]), rol))
        except sqlite3.IntegrityError:
            raise ApiError("Bu kullanıcı adı zaten var.")
        return {"id": cur.lastrowid}
    if len(p) == 2:
        kid = int(p[1])
        k = one(con.execute("SELECT * FROM kullanicilar WHERE id=?", (kid,)))
        if not k:
            raise ApiError("Kullanıcı bulunamadı.", 404)
        yoneticiler = con.execute("SELECT COUNT(*) FROM kullanicilar WHERE rol='YONETICI' AND aktif=1").fetchone()[0]
        if method == "PUT":
            rol = body.get("rol", k["rol"])
            aktif = 1 if body.get("aktif", k["aktif"]) in (1, True, "1") else 0
            if k["rol"] == "YONETICI" and (rol != "YONETICI" or not aktif) and yoneticiler <= 1:
                raise ApiError("En az bir aktif yönetici kalmalıdır.")
            if kid == ben["id"] and not aktif:
                raise ApiError("Kendi hesabınızı pasif yapamazsınız.")
            con.execute("UPDATE kullanicilar SET ad=?, rol=?, aktif=? WHERE id=?",
                        (body.get("ad", k["ad"]), rol if rol in auth.ROLLER else k["rol"], aktif, kid))
            if body.get("sifre"):
                hata = auth.sifre_kontrol(body["sifre"])
                if hata:
                    raise ApiError(hata)
                con.execute("UPDATE kullanicilar SET sifre=? WHERE id=?", (auth.sifre_hash(body["sifre"]), kid))
                con.execute("DELETE FROM oturumlar WHERE kullanici_id=? AND ?<>?", (kid, kid, ben["id"]))
            if not aktif:
                con.execute("DELETE FROM oturumlar WHERE kullanici_id=?", (kid,))
            return {"ok": True}
        if method == "DELETE":
            if kid == ben["id"]:
                raise ApiError("Kendi hesabınızı silemezsiniz.")
            if k["rol"] == "YONETICI" and yoneticiler <= 1:
                raise ApiError("En az bir aktif yönetici kalmalıdır.")
            con.execute("DELETE FROM kullanicilar WHERE id=?", (kid,))
            return {"silindi": True}
    raise ApiError("Bulunamadı.", 404)


def sifre_degistir(con, ben, body):
    k = one(con.execute("SELECT sifre FROM kullanicilar WHERE id=?", (ben["id"],)))
    if not auth.sifre_dogrula(body.get("eski", ""), k["sifre"]):
        raise ApiError("Mevcut şifre hatalı.")
    hata = auth.sifre_kontrol(body.get("yeni"))
    if hata:
        raise ApiError(hata)
    con.execute("UPDATE kullanicilar SET sifre=? WHERE id=?", (auth.sifre_hash(body["yeni"]), ben["id"]))
    ilk = os.path.join(db.DATA_DIR, "ilk_yonetici_sifresi.txt")
    if os.path.exists(ilk):
        os.remove(ilk)
    return {"ok": True}


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = f"{APP_NAME}/{VERSION}"

    def log_message(self, fmt_, *args):
        pass

    def _send(self, status, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        if self._https():
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status=200):
        self._send(status, json.dumps(obj, ensure_ascii=False, default=str))

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except ValueError:
            raise ApiError("Geçersiz istek gövdesi.")

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def do_DELETE(self):
        self._handle("DELETE")

    def _https(self):
        return (self.headers.get("X-Forwarded-Proto", "").lower() == "https"
                or os.environ.get("SAKLAZKOBI_HTTPS") == "1")

    def _ip(self):
        fwd = self.headers.get("X-Forwarded-For", "")
        return fwd.split(",")[0].strip() if fwd and os.environ.get("SAKLAZKOBI_PROXY") == "1" else self.client_address[0]

    def _token(self):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return c[COOKIE].value if COOKIE in c else None

    def _cookie(self, token, sil=False):
        attrs = ["Path=/", "HttpOnly", "SameSite=Strict"]
        if self._https():
            attrs.append("Secure")
        if sil:
            return f"{COOKIE}=; Max-Age=0; " + "; ".join(attrs)
        return f"{COOKIE}={token}; Max-Age={auth.OTURUM_SURESI_SAAT * 3600}; " + "; ".join(attrs)

    def _origin_ok(self):
        """Durum değiştiren isteklerde başka siteden gelen istekleri (CSRF) reddet."""
        origin = self.headers.get("Origin")
        if not origin:
            return True
        host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host", "")
        return urlparse(origin).netloc == host

    def _giris(self, con, body):
        ka = (body.get("kullanici_adi") or "").strip().lower()
        ip = self._ip()
        if auth.deneme.engelli("ip:" + ip, "ka:" + ka):
            raise ApiError("Çok fazla hatalı deneme. 15 dakika sonra tekrar deneyin.", 429)
        k = one(con.execute("SELECT * FROM kullanicilar WHERE kullanici_adi=? AND aktif=1", (ka,)))
        if not k or not auth.sifre_dogrula(body.get("sifre", ""), k["sifre"]):
            auth.deneme.hata("ip:" + ip, "ka:" + ka)
            time.sleep(0.5)
            raise ApiError("Kullanıcı adı veya şifre hatalı.", 401)
        auth.deneme.basari("ka:" + ka)
        token = auth.oturum_ac(con, k["id"], ip)
        return token, {"kullanici_adi": k["kullanici_adi"], "ad": k["ad"], "rol": k["rol"]}

    def _handle(self, method):
        u = urlparse(self.path)
        path = u.path
        q = {k: v[-1] for k, v in parse_qs(u.query).items()}
        try:
            if method != "GET" and not self._origin_ok():
                raise ApiError("Geçersiz istek kaynağı.", 403)
            if path == "/saglik":
                self._send(200, "ok", "text/plain")
                return
            if path == "/api/giris" and method == "POST":
                con = db.connect()
                try:
                    with con:
                        token, k = self._giris(con, self._body())
                finally:
                    con.close()
                self._send(200, json.dumps(k, ensure_ascii=False), extra={"Set-Cookie": self._cookie(token)})
                return
            if path == "/api/cikis" and method == "POST":
                con = db.connect()
                try:
                    with con:
                        auth.oturum_kapat(con, self._token())
                finally:
                    con.close()
                self._send(200, "{}", extra={"Set-Cookie": self._cookie("", sil=True)})
                return
            if path.startswith("/api/") or path.startswith("/yazdir/"):
                con = db.connect()
                try:
                    with con:
                        kullanici = auth.oturum_kullanici(con, self._token())
                finally:
                    con.close()
                if not kullanici:
                    raise ApiError("Oturum açmanız gerekiyor.", 401)
                yol = path[5:].strip("/") if path.startswith("/api/") else path.strip("/").split("/")[1]
                if path.startswith("/yazdir/bordro"):
                    yol = "bordro"
                if not auth.yetkili_mi(kullanici, method, yol):
                    raise ApiError("Bu işlem için yetkiniz yok.", 403)
                self.kullanici = kullanici
            if path == "/api/ben":
                self._json(self.kullanici)
                return
            if path.startswith("/api/"):
                con = db.connect()
                try:
                    with con:
                        res = route(con, method, path[5:].strip("/"), q,
                                    self._body() if method in ("POST", "PUT") else {}, self.kullanici)
                finally:
                    con.close()
                if isinstance(res, tuple) and res[0] == "__raw__":
                    _, body, ctype, extra = res
                    self._send(200, body, ctype, extra)
                else:
                    self._json(res)
            elif path.startswith("/yazdir/"):
                con = db.connect()
                try:
                    ayar = db.settings(con)
                    parts = path.strip("/").split("/")
                    if parts[1] == "belge":
                        html = yazdir_belge(con, ayar, int(parts[2]))
                    elif parts[1] == "bordro":
                        html = yazdir_bordro(con, ayar, int(parts[2]), int(parts[3]))
                    else:
                        raise ApiError("Bulunamadı", 404)
                finally:
                    con.close()
                self._send(200, html, "text/html; charset=utf-8")
            else:
                self._static(path)
        except ApiError as ex:
            self._json({"hata": str(ex)}, ex.status)
        except Exception as ex:
            traceback.print_exc()
            self._json({"hata": f"Beklenmeyen hata: {ex}"}, 500)

    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        full = os.path.normpath(os.path.join(STATIC_DIR, path.lstrip("/")))
        if not full.startswith(STATIC_DIR) or not os.path.isfile(full):
            full = os.path.join(STATIC_DIR, "index.html")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(200, f.read(), ctype)


def route(con, method, path, q, body, kullanici):
    ayar = db.settings(con)
    p = path.split("/")
    n = len(p)

    if path == "meta":
        return dict(app=APP_NAME, versiyon=VERSION, birimler=ubl.BIRIMLER, stok_sebepleri=STOK_SEBEPLERI,
                    gelir_kategorileri=[x for x in ayar.get("gelir_kategorileri", "").split(";") if x],
                    gider_kategorileri=[x for x in ayar.get("gider_kategorileri", "").split(";") if x],
                    entegratorler={k: v.ad for k, v in entegrator.SAGLAYICILAR.items()},
                    firma=ayar.get("firma_unvan"), bugun=today())
    if path == "dashboard":
        return dashboard(con)
    if path == "ayarlar":
        if method == "GET":
            out = dict(ayar)
            if out.get("entegrator_sifre"):
                out["entegrator_sifre"] = "********"
            if kullanici["rol"] != "YONETICI":
                out = {k: v for k, v in out.items() if k.startswith("firma_") or k in ("entegrator", "bordro_yil")}
            return out
        if method == "PUT":
            for k, v in body.items():
                if k == "entegrator_sifre" and v == "********":
                    continue
                con.execute("INSERT INTO ayarlar(anahtar, deger) VALUES (?,?) ON CONFLICT(anahtar) DO UPDATE "
                            "SET deger=excluded.deger", (k, str(v)))
            return {"ok": True}

    # Basit CRUD tabloları
    if p[0] in CRUD:
        t = p[0]
        if n == 1 and method == "GET":
            return crud_list(con, t, q)
        if n == 1 and method == "POST":
            return {"id": crud_save(con, t, body)}
        if n == 2:
            rid = int(p[1])
            if method == "GET":
                r = one(con.execute(f"SELECT * FROM {t} WHERE id=?", (rid,)))
                if not r:
                    raise ApiError("Kayıt bulunamadı.", 404)
                return r
            if method == "PUT":
                return {"id": crud_save(con, t, body, rid)}
            if method == "DELETE":
                return crud_delete(con, t, rid)

    # Stok
    if p[0] == "stok":
        if path == "stok/durum":
            return stok_durum(con, q)
        if path == "stok/hareketler":
            if method == "GET":
                return stok_hareket_list(con, q)
            if method == "POST":
                return stok_hareket_ekle(con, ayar, body)
        if path == "stok/transfer" and method == "POST":
            return stok_transfer(con, ayar, body)
        if path == "stok/sayim" and method == "POST":
            return stok_sayim(con, body)
        if n == 3 and p[1] == "hareketler" and method == "DELETE":
            h_ = one(con.execute("SELECT * FROM stok_hareketleri WHERE id=?", (int(p[2]),)))
            if not h_:
                raise ApiError("Kayıt yok.", 404)
            if h_["belge_id"]:
                raise ApiError("Bu hareket bir belgeye bağlı. Belgeyi iptal ediniz.")
            if h_["transfer_kodu"]:
                con.execute("DELETE FROM stok_hareketleri WHERE transfer_kodu=?", (h_["transfer_kodu"],))
            else:
                con.execute("DELETE FROM stok_hareketleri WHERE id=?", (h_["id"],))
            return {"silindi": True}

    # Belgeler
    if p[0] == "belgeler":
        if n == 1:
            if method == "GET":
                return belge_list(con, q)
            if method == "POST":
                return {"id": belge_save(con, body)}
        bid = int(p[1])
        if n == 2:
            if method == "GET":
                return belge_get(con, bid)
            if method == "PUT":
                return {"id": belge_save(con, body, bid)}
            if method == "DELETE":
                return belge_iptal(con, bid)
        if n == 3:
            act = p[2]
            if act == "onayla":
                return belge_onayla(con, ayar, bid)
            if act == "iptal":
                return belge_iptal(con, bid)
            if act == "gonder":
                return belge_gonder(con, ayar, bid)
            if act == "gonderildi":
                b = belge_get(con, bid)
                if b["durum"] not in ("ONAYLI", "HATA") or b["yon"] != "SATIS":
                    raise ApiError("Sadece onaylı satış belgeleri işaretlenebilir.")
                con.execute("UPDATE belgeler SET durum='GONDERILDI', gonderim_mesaji=? WHERE id=?",
                            (f"Elle GİB'e/entegratöre yüklendi olarak işaretlendi ({today()}).", bid))
                return {"mesaj": "Belge gönderildi olarak işaretlendi."}
            if act == "faturala":
                return {"id": irsaliyeden_fatura(con, bid, body.get("senaryo"))}
            if act == "xml":
                b, _, x = belge_xml(con, ayar, bid)
                return ("__raw__", x, "application/xml; charset=utf-8",
                        {"Content-Disposition": f'attachment; filename="{b["belge_no"]}.xml"'})

    # Cari
    if path == "cari/bakiyeler":
        return cari_bakiyeler(con, q)
    if p[0] == "cari" and n == 3 and p[2] == "ekstre":
        return cari_ekstre(con, int(p[1]), q)
    if path == "cari/mukellef-sorgula":
        r = entegrator.get(ayar).mukellef_sorgula(q.get("vkn", ""))
        return r or {"mesaj": "Seçili entegratör mükellef sorgulamayı desteklemiyor."}

    # Kasa
    if path == "kasa/bakiyeler":
        return hesap_bakiyeler(con)
    if path == "kasa/hareketler":
        if method == "GET":
            return kasa_list(con, q)
        if method == "POST":
            return {"id": kasa_ekle(con, body)}
    if p[0] == "kasa" and n == 3 and p[1] == "hareketler" and method == "DELETE":
        return kasa_sil(con, int(p[2]))
    if path == "kasa/transfer" and method == "POST":
        return kasa_transfer(con, body)

    # Raporlar
    if path == "rapor/gelir-gider":
        return gelir_gider(con, q)

    # Personel işlemleri
    if path == "puantaj":
        if method == "GET":
            return puantaj_ay(con, int(q["yil"]), int(q["ay"]))
        if method == "POST":
            return puantaj_kaydet(con, ayar, body)
    if path == "giris-cikis":
        if method == "GET":
            return giris_cikis_bugun(con)
        if method == "POST":
            return giris_cikis_bas(con, ayar, body)
    if path == "bordro":
        if method == "GET":
            return bordro_list(con, int(q["yil"]), int(q["ay"]))
        if method == "DELETE":
            return bordro_sil(con, int(q["yil"]), int(q["ay"]))
    if path == "bordro/hesapla" and method == "POST":
        return bordro_hesapla(con, ayar, body)
    if path == "bordro/simule":
        pr = bordro.Parametreler(ayar)
        ay = int(q.get("ay") or 1)
        brut = num(q.get("brut"))
        if q.get("net"):
            brut = bordro.netten_brute(pr, ay, 30, num(q["net"]), num(q.get("kum")))
        return bordro.hesapla(pr, ay, int(q.get("gun") or 30), brut, onceki_kum_matrah=num(q.get("kum")))
    if p[0] == "bordro" and n == 3 and p[2] == "ode" and method == "POST":
        return bordro_ode(con, int(p[1]), body)

    # Kullanıcılar
    if path == "kullanicilar/sifre" and method == "POST":
        return sifre_degistir(con, kullanici, body)
    if p[0] == "kullanicilar":
        return kullanici_islem(con, method, p, body, kullanici)

    # Yedek
    if path == "yedek" and method == "POST":
        f = db.backup("elle")
        return {"dosya": f}
    if path == "yedek/indir":
        f = db.backup("indirme")
        with open(f, "rb") as fh:
            data = fh.read()
        return ("__raw__", data, "application/octet-stream",
                {"Content-Disposition": f'attachment; filename="{os.path.basename(f)}"'})

    raise ApiError("Bulunamadı.", 404)


def run():
    db.init_db()
    db.backup("acilis")
    con = db.connect()
    ayar = db.settings(con)
    con.close()
    host = os.environ.get("HOST") or ayar.get("dinleme_adresi") or "127.0.0.1"
    port = int(os.environ.get("PORT") or ayar.get("port") or 8765)
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.daemon_threads = True

    def gunluk_yedek():
        while True:
            time.sleep(24 * 3600)
            try:
                db.backup("gunluk")
            except Exception:
                traceback.print_exc()
    threading.Thread(target=gunluk_yedek, daemon=True).start()
    url = f"http://127.0.0.1:{port}/"
    print(f"{APP_NAME} çalışıyor: {url}")
    if host == "0.0.0.0":
        print("Ağdaki diğer bilgisayarlar bu bilgisayarın IP adresi ile bağlanabilir.")
    print("Kapatmak için bu pencereyi kapatın.")
    return srv, url
