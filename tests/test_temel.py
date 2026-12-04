"""Temel testler: python -m unittest discover -s tests -v"""
import os
import sys
import tempfile
import unittest
import xml.dom.minidom

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from erp import auth, bordro, db, server  # noqa: E402


class AuthTest(unittest.TestCase):
    def test_sifre(self):
        h = auth.sifre_hash("Deneme123")
        self.assertTrue(auth.sifre_dogrula("Deneme123", h))
        self.assertFalse(auth.sifre_dogrula("deneme123", h))
        self.assertIsNotNone(auth.sifre_kontrol("1234567"))
        self.assertIsNotNone(auth.sifre_kontrol("12345678"))
        self.assertIsNone(auth.sifre_kontrol("abc12345"))

    def test_yetki(self):
        k = {"rol": "KULLANICI"}
        self.assertTrue(auth.yetkili_mi(k, "GET", "belgeler"))
        self.assertFalse(auth.yetkili_mi(k, "GET", "bordro"))
        self.assertFalse(auth.yetkili_mi(k, "PUT", "ayarlar"))
        self.assertTrue(auth.yetkili_mi(k, "GET", "ayarlar"))
        self.assertTrue(auth.yetkili_mi({"rol": "YONETICI"}, "PUT", "ayarlar"))

    def test_deneme_siniri(self):
        d = auth.DenemeSiniri(limit=3)
        for _ in range(3):
            self.assertFalse(d.engelli("x"))
            d.hata("x")
        self.assertTrue(d.engelli("x"))


class BordroTest(unittest.TestCase):
    def setUp(self):
        self.p = bordro.Parametreler(db.DEFAULT_SETTINGS)

    def test_asgari_ucret_net(self):
        kum = 0
        for ay in range(1, 13):
            r = bordro.hesapla(self.p, ay, 30, 33030, onceki_kum_matrah=kum)
            kum = r["kumulatif_matrah"]
            self.assertEqual(r["net_ucret"], 28075.50, ay)
            self.assertEqual(r["gelir_vergisi"], 0)
            self.assertEqual(r["damga_vergisi"], 0)

    def test_netten_brute(self):
        brut = bordro.netten_brute(self.p, 3, 30, 40000)
        self.assertAlmostEqual(bordro.hesapla(self.p, 3, 30, brut)["net_ucret"], 40000, delta=0.02)

    def test_kumulatif_vergi(self):
        d = bordro.parse_dilimler("190000:15;400000:20;0:27")
        self.assertAlmostEqual(bordro.kumulatif_vergi(200000, d), 190000 * .15 + 10000 * .20)

    def test_calisma_gunu(self):
        self.assertEqual(bordro.calisma_gunu(2026, 2, "2020-01-01", "", 0), 30)
        self.assertEqual(bordro.calisma_gunu(2026, 3, "2026-03-10", "", 0), 21)
        self.assertEqual(bordro.calisma_gunu(2026, 3, "2020-01-01", "2026-03-15", 2), 13)


class AkisTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        db.DATA_DIR = self.tmp
        db.DB_PATH = os.path.join(self.tmp, "t.db")
        db.BACKUP_DIR = os.path.join(self.tmp, "y")
        db.OUTBOX_DIR = os.path.join(self.tmp, "o")
        db.init_db()
        self.con = db.connect()
        self.ayar = db.settings(self.con)

    def tearDown(self):
        self.con.close()

    def test_irsaliye_fatura_stok_cari(self):
        c = self.con
        u = server.crud_save(c, "urunler", {"kod": "A1", "ad": "Taş", "birim": "M2", "satis_fiyat": 100})
        m = server.crud_save(c, "cariler", {"unvan": "Müşteri", "vkn_tckn": "1234567890", "efatura_mukellefi": 1})
        server.stok_hareket_ekle(c, self.ayar, {"yon": "GIRIS", "depo_id": 1, "urun_id": u, "miktar": 10})
        with self.assertRaises(server.ApiError):
            server.stok_hareket_ekle(c, self.ayar, {"yon": "CIKIS", "depo_id": 1, "urun_id": u, "miktar": 11})
        i = server.belge_save(c, {"tur": "IRSALIYE", "yon": "SATIS", "cari_id": m, "tarih": "2026-05-05",
                                  "kalemler": [{"urun_id": u, "miktar": 4, "birim_fiyat": 100}]})
        server.belge_onayla(c, self.ayar, i)
        self.assertEqual(server.stok_miktari(c, u), 6)
        f = server.irsaliyeden_fatura(c, i)
        fb = server.belge_onayla(c, self.ayar, f)
        self.assertEqual(server.stok_miktari(c, u), 6)  # irsaliyeli fatura stoğu tekrar düşmez
        self.assertEqual(fb["genel_toplam"], 480)
        self.assertEqual(fb["belge_no"], "DTF2026000000001")
        _, _, x = server.belge_xml(c, self.ayar, f)
        xml.dom.minidom.parseString(x.encode())
        _, _, x = server.belge_xml(c, self.ayar, i)
        xml.dom.minidom.parseString(x.encode())
        self.assertEqual(server.cari_ekstre(c, m, {})["bakiye"], 480)
        server.kasa_ekle(c, {"yon": "GIRIS", "hesap_id": 1, "tutar": 200, "kategori": "Satış Tahsilatı", "belge_id": f})
        self.assertEqual(server.cari_ekstre(c, m, {})["bakiye"], 280)


if __name__ == "__main__":
    unittest.main()
