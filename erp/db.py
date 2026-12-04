"""Veritabanı (SQLite) bağlantısı ve şema."""
import os
import shutil
import sqlite3
import datetime

import sys

if getattr(sys, "frozen", False):          # PyInstaller ile paketlenmiş .exe
    BASE_DIR = os.path.dirname(sys.executable)
    RESOURCE_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    RESOURCE_DIR = BASE_DIR
DATA_DIR = os.environ.get("SAKLAZKOBI_VERI") or os.path.join(BASE_DIR, "veri")
DB_PATH = os.path.join(DATA_DIR, "isletme.db")
BACKUP_DIR = os.path.join(DATA_DIR, "yedekler")
OUTBOX_DIR = os.path.join(DATA_DIR, "giden_belgeler")

SCHEMA = """
CREATE TABLE IF NOT EXISTS ayarlar (
    anahtar TEXT PRIMARY KEY,
    deger   TEXT
);

CREATE TABLE IF NOT EXISTS depolar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ad TEXT NOT NULL UNIQUE,
    aciklama TEXT DEFAULT '',
    aktif INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS urunler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kod TEXT NOT NULL UNIQUE,
    ad TEXT NOT NULL,
    kategori TEXT DEFAULT '',
    birim TEXT NOT NULL DEFAULT 'ADET',
    alis_fiyat REAL DEFAULT 0,
    satis_fiyat REAL DEFAULT 0,
    kdv_orani REAL DEFAULT 20,
    kritik_stok REAL DEFAULT 0,
    barkod TEXT DEFAULT '',
    aciklama TEXT DEFAULT '',
    aktif INTEGER DEFAULT 1,
    olusturma TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS cariler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tip TEXT NOT NULL DEFAULT 'MUSTERI',      -- MUSTERI / TEDARIKCI / HER_IKISI
    unvan TEXT NOT NULL,
    vkn_tckn TEXT DEFAULT '',
    vergi_dairesi TEXT DEFAULT '',
    adres TEXT DEFAULT '',
    ilce TEXT DEFAULT '',
    il TEXT DEFAULT '',
    ulke TEXT DEFAULT 'Türkiye',
    posta_kodu TEXT DEFAULT '',
    telefon TEXT DEFAULT '',
    eposta TEXT DEFAULT '',
    efatura_mukellefi INTEGER DEFAULT 0,
    posta_kutusu TEXT DEFAULT '',             -- e-Fatura etiket (urn:mail:...)
    acilis_bakiye REAL DEFAULT 0,             -- + : müşteri bize borçlu
    aciklama TEXT DEFAULT '',
    aktif INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS stok_hareketleri (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tarih TEXT NOT NULL,
    urun_id INTEGER NOT NULL REFERENCES urunler(id),
    depo_id INTEGER NOT NULL REFERENCES depolar(id),
    yon TEXT NOT NULL CHECK (yon IN ('GIRIS','CIKIS')),
    sebep TEXT NOT NULL,                      -- ALIS, SATIS, URETIM, URETIM_SARF, FIRE, SAYIM, IADE, TRANSFER, ACILIS
    miktar REAL NOT NULL CHECK (miktar > 0),
    birim_fiyat REAL DEFAULT 0,
    cari_id INTEGER REFERENCES cariler(id),
    belge_id INTEGER REFERENCES belgeler(id),
    transfer_kodu TEXT,
    aciklama TEXT DEFAULT '',
    olusturma TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_stok_urun ON stok_hareketleri(urun_id, depo_id);
CREATE INDEX IF NOT EXISTS ix_stok_belge ON stok_hareketleri(belge_id);

-- Fatura ve irsaliyeler tek tabloda
CREATE TABLE IF NOT EXISTS belgeler (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tur TEXT NOT NULL CHECK (tur IN ('FATURA','IRSALIYE')),
    yon TEXT NOT NULL CHECK (yon IN ('SATIS','ALIS')),
    senaryo TEXT DEFAULT 'TEMELFATURA',       -- TEMELFATURA, TICARIFATURA, EARSIVFATURA, TEMELIRSALIYE
    tip TEXT DEFAULT 'SATIS',                 -- SATIS, IADE, TEVKIFAT, ISTISNA / SEVK
    belge_no TEXT DEFAULT '',
    uuid TEXT NOT NULL,
    tarih TEXT NOT NULL,
    saat TEXT DEFAULT '12:00:00',
    vade_tarihi TEXT DEFAULT '',
    cari_id INTEGER NOT NULL REFERENCES cariler(id),
    depo_id INTEGER REFERENCES depolar(id),
    para_birimi TEXT DEFAULT 'TRY',
    aciklama TEXT DEFAULT '',
    -- irsaliye / sevk bilgileri
    sevk_tarihi TEXT DEFAULT '',
    plaka TEXT DEFAULT '',
    dorse_plaka TEXT DEFAULT '',
    sofor_ad TEXT DEFAULT '',
    sofor_soyad TEXT DEFAULT '',
    sofor_tckn TEXT DEFAULT '',
    teslim_adresi TEXT DEFAULT '',
    kaynak_irsaliye_id INTEGER REFERENCES belgeler(id),
    -- toplamlar
    ara_toplam REAL DEFAULT 0,
    iskonto_toplam REAL DEFAULT 0,
    kdv_toplam REAL DEFAULT 0,
    genel_toplam REAL DEFAULT 0,
    -- durum
    durum TEXT DEFAULT 'TASLAK',              -- TASLAK, ONAYLI, GONDERILDI, HATA, IPTAL
    gonderim_mesaji TEXT DEFAULT '',
    xml_dosya TEXT DEFAULT '',
    olusturma TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_belge_cari ON belgeler(cari_id);

CREATE TABLE IF NOT EXISTS belge_kalemleri (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    belge_id INTEGER NOT NULL REFERENCES belgeler(id) ON DELETE CASCADE,
    sira INTEGER DEFAULT 1,
    urun_id INTEGER REFERENCES urunler(id),
    aciklama TEXT DEFAULT '',
    miktar REAL NOT NULL DEFAULT 1,
    birim TEXT DEFAULT 'ADET',
    birim_fiyat REAL DEFAULT 0,
    iskonto_orani REAL DEFAULT 0,
    kdv_orani REAL DEFAULT 20,
    tutar REAL DEFAULT 0,          -- iskonto sonrası, KDV hariç
    iskonto_tutar REAL DEFAULT 0,
    kdv_tutar REAL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS hesaplar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ad TEXT NOT NULL,
    tur TEXT NOT NULL DEFAULT 'KASA',          -- KASA, BANKA, POS, KREDI_KARTI
    iban TEXT DEFAULT '',
    acilis_bakiye REAL DEFAULT 0,
    aktif INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS kasa_hareketleri (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tarih TEXT NOT NULL,
    hesap_id INTEGER NOT NULL REFERENCES hesaplar(id),
    yon TEXT NOT NULL CHECK (yon IN ('GIRIS','CIKIS')),
    tutar REAL NOT NULL CHECK (tutar > 0),
    kategori TEXT NOT NULL,
    cari_id INTEGER REFERENCES cariler(id),
    personel_id INTEGER REFERENCES personel(id),
    bordro_id INTEGER REFERENCES bordrolar(id),
    belge_id INTEGER REFERENCES belgeler(id),
    transfer_kodu TEXT,
    belge_no TEXT DEFAULT '',
    aciklama TEXT DEFAULT '',
    olusturma TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_kasa_tarih ON kasa_hareketleri(tarih);

CREATE TABLE IF NOT EXISTS personel (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tckn TEXT DEFAULT '',
    ad TEXT NOT NULL,
    soyad TEXT NOT NULL,
    gorev TEXT DEFAULT '',
    departman TEXT DEFAULT '',
    ise_giris TEXT NOT NULL,
    isten_cikis TEXT DEFAULT '',
    ucret REAL NOT NULL DEFAULT 0,
    ucret_tipi TEXT NOT NULL DEFAULT 'BRUT',   -- BRUT / NET
    iban TEXT DEFAULT '',
    telefon TEXT DEFAULT '',
    adres TEXT DEFAULT '',
    sgk_no TEXT DEFAULT '',
    devir_yili INTEGER DEFAULT 0,             -- programa geçilen yıl
    devir_kum_matrah REAL DEFAULT 0,          -- o yıl programdan önceki kümülatif GV matrahı
    aciklama TEXT DEFAULT '',
    aktif INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS puantaj (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    personel_id INTEGER NOT NULL REFERENCES personel(id),
    tarih TEXT NOT NULL,
    durum TEXT NOT NULL DEFAULT 'CALISTI',      -- CALISTI, IZINLI, RAPORLU, UCRETSIZ_IZIN, DEVAMSIZ, HAFTA_TATILI, RESMI_TATIL
    giris_saati TEXT DEFAULT '',
    cikis_saati TEXT DEFAULT '',
    fazla_mesai_saat REAL DEFAULT 0,
    aciklama TEXT DEFAULT '',
    UNIQUE(personel_id, tarih)
);

CREATE TABLE IF NOT EXISTS bordrolar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    yil INTEGER NOT NULL,
    ay INTEGER NOT NULL,
    personel_id INTEGER NOT NULL REFERENCES personel(id),
    gun INTEGER NOT NULL,
    brut_ucret REAL,          -- aylık sözleşme brütü
    brut_hak REAL,            -- gün karşılığı
    fazla_mesai_saat REAL DEFAULT 0,
    fazla_mesai_tutar REAL DEFAULT 0,
    ek_odeme REAL DEFAULT 0,
    toplam_brut REAL,
    sgk_matrah REAL,
    sgk_isci REAL,
    issizlik_isci REAL,
    gv_matrah REAL,
    kumulatif_matrah REAL,
    hesaplanan_gv REAL,
    gv_istisna REAL,
    gelir_vergisi REAL,
    hesaplanan_damga REAL,
    damga_istisna REAL,
    damga_vergisi REAL,
    net_ucret REAL,
    avans_kesinti REAL DEFAULT 0,
    diger_kesinti REAL DEFAULT 0,
    odenecek_net REAL,
    sgk_isveren REAL,
    issizlik_isveren REAL,
    isveren_maliyet REAL,
    odendi INTEGER DEFAULT 0,
    olusturma TEXT DEFAULT (datetime('now','localtime')),
    UNIQUE(yil, ay, personel_id)
);
"""

DEFAULT_SETTINGS = {
    # Firma
    "firma_unvan": "Örnek Döküm Taş San. ve Tic. Ltd. Şti.",
    "firma_vkn": "1234567890",
    "firma_vergi_dairesi": "",
    "firma_adres": "",
    "firma_ilce": "",
    "firma_il": "",
    "firma_posta_kodu": "",
    "firma_telefon": "",
    "firma_eposta": "",
    "firma_web": "",
    "firma_mersis": "",
    "firma_ticaret_sicil": "",
    "firma_iban": "",
    # Belge numaralama (GİB: 3 karakter seri + yıl + 9 hane sıra)
    "seri_efatura": "DTF",
    "seri_earsiv": "DTA",
    "seri_eirsaliye": "DTI",
    # Entegratör
    "entegrator": "dosya",
    "entegrator_url": "",
    "entegrator_kullanici": "",
    "entegrator_sifre": "",
    "entegrator_gonderici_etiket": "",
    "entegrator_test_modu": "1",
    # Bordro parametreleri (2026 - Ocak; yasal değişiklikte Ayarlar'dan güncelleyin)
    "bordro_yil": "2026",
    "asgari_ucret_brut": "33030.00",
    "sgk_tavan_brut": "297270.00",
    "sgk_isci_orani": "14",
    "issizlik_isci_orani": "1",
    "sgk_isveren_orani": "21.75",   # teşviksiz. 5 puan teşvikli imalat: 16.75, 2 puan: 19.75
    "issizlik_isveren_orani": "2",
    "damga_orani": "0.759",
    "gv_dilimleri": "190000:15;400000:20;1500000:27;5300000:35;0:40",
    "fazla_mesai_carpani": "1.5",
    "aylik_calisma_saati": "225",
    "gunluk_calisma_saati": "7.5",
    "mola_saat": "1",
    "eksi_stok_izin": "0",
    # Genel
    "dinleme_adresi": "127.0.0.1",
    "port": "8765",
    "gelir_kategorileri": "Satış Tahsilatı;Diğer Gelir;Faiz Geliri;Hurda Satışı",
    "gider_kategorileri": "Hammadde;Maaş;SGK Primi;Vergi;Kira;Elektrik;Doğalgaz;Su;Yakıt;Nakliye;Bakım-Onarım;Kalıp;Tedarikçi Ödemesi;Personel Avansı;Yemek;Kırtasiye;Diğer Gider",
}


def connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


# Eski veritabanlarına sonradan eklenen sütunlar (tablo, sütun, tanım)
MIGRATIONS = [
    ("personel", "devir_yili", "INTEGER DEFAULT 0"),
    ("personel", "devir_kum_matrah", "REAL DEFAULT 0"),
]


def migrate(con):
    for table, col, decl in MIGRATIONS:
        cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if col not in cols:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(BACKUP_DIR, exist_ok=True)
    os.makedirs(OUTBOX_DIR, exist_ok=True)
    from . import auth
    con = connect()
    with con:
        con.executescript(SCHEMA)
        migrate(con)
        auth.init(con, os.path.join(DATA_DIR, "ilk_yonetici_sifresi.txt"))
        for k, v in DEFAULT_SETTINGS.items():
            con.execute("INSERT OR IGNORE INTO ayarlar(anahtar, deger) VALUES (?,?)", (k, v))
        if con.execute("SELECT COUNT(*) FROM depolar").fetchone()[0] == 0:
            con.execute("INSERT INTO depolar(ad, aciklama) VALUES ('Ana Depo','Varsayılan depo')")
        if con.execute("SELECT COUNT(*) FROM hesaplar").fetchone()[0] == 0:
            con.execute("INSERT INTO hesaplar(ad, tur) VALUES ('Merkez Kasa','KASA')")
    con.close()


def backup(reason="otomatik"):
    """Veritabanının zaman damgalı kopyasını alır, son 60 yedeği saklar."""
    if not os.path.exists(DB_PATH):
        return None
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    target = os.path.join(BACKUP_DIR, f"isletme_{stamp}_{reason}.db")
    src = connect()
    dst = sqlite3.connect(target)
    with dst:
        src.backup(dst)
    dst.close()
    src.close()
    files = sorted(f for f in os.listdir(BACKUP_DIR) if f.endswith(".db"))
    for old in files[:-60]:
        try:
            os.remove(os.path.join(BACKUP_DIR, old))
        except OSError:
            pass
    return target


def settings(con):
    return {r["anahtar"]: r["deger"] for r in con.execute("SELECT anahtar, deger FROM ayarlar")}
