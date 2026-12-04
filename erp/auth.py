"""Kullanıcı girişi, şifreler, oturumlar ve deneme sınırı."""
import datetime
import hashlib
import hmac
import os
import secrets
import threading
import time

ROLLER = {"YONETICI": "Yönetici", "KULLANICI": "Kullanıcı"}
OTURUM_SURESI_SAAT = 12
PBKDF2_TUR = 240_000

# Kullanıcı rolüne kapalı API yolları (önek)
YONETICI_YOLLARI = ("ayarlar", "kullanicilar", "bordro", "yedek", "personel", "puantaj")
# KULLANICI rolü yalnızca okuyabilir mi? Hayır: puantaj ve giriş-çıkış hariç personel/bordroya erişemez.
KULLANICI_IZINLI_GET = ("ayarlar",)  # menüdeki firma adı vb. için maskeli okuma


def sifre_hash(sifre, tuz=None):
    tuz = tuz or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", sifre.encode("utf-8"), bytes.fromhex(tuz), PBKDF2_TUR).hex()
    return f"pbkdf2_sha256${PBKDF2_TUR}${tuz}${h}"


def sifre_dogrula(sifre, kayit):
    try:
        _, tur, tuz, h = kayit.split("$")
        yeni = hashlib.pbkdf2_hmac("sha256", sifre.encode("utf-8"), bytes.fromhex(tuz), int(tur)).hex()
        return hmac.compare_digest(yeni, h)
    except (ValueError, AttributeError):
        return False


def sifre_kontrol(sifre):
    if len(sifre or "") < 8:
        return "Şifre en az 8 karakter olmalıdır."
    if sifre.isdigit() or sifre.isalpha():
        return "Şifre hem harf hem rakam içermelidir."
    return None


SCHEMA = """
CREATE TABLE IF NOT EXISTS kullanicilar (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kullanici_adi TEXT NOT NULL UNIQUE COLLATE NOCASE,
    ad TEXT DEFAULT '',
    sifre TEXT NOT NULL,
    rol TEXT NOT NULL DEFAULT 'KULLANICI',
    aktif INTEGER DEFAULT 1,
    son_giris TEXT DEFAULT '',
    olusturma TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS oturumlar (
    token_hash TEXT PRIMARY KEY,
    kullanici_id INTEGER NOT NULL REFERENCES kullanicilar(id) ON DELETE CASCADE,
    bitis REAL NOT NULL,
    ip TEXT DEFAULT ''
);
"""


def init(con, ilk_sifre_dosyasi):
    """Hiç kullanıcı yoksa 'admin' yöneticisini oluşturur.

    Şifre SAKLAZKOBI_ADMIN_SIFRE ortam değişkeninden alınır; yoksa rastgele
    üretilip ekrana ve ilk_sifre dosyasına yazılır.
    """
    con.executescript(SCHEMA)
    if con.execute("SELECT COUNT(*) FROM kullanicilar").fetchone()[0]:
        return None
    sifre = os.environ.get("SAKLAZKOBI_ADMIN_SIFRE") or ""
    uretildi = False
    if sifre_kontrol(sifre):
        sifre = secrets.token_urlsafe(9) + "7a"
        uretildi = True
    con.execute("INSERT INTO kullanicilar(kullanici_adi, ad, sifre, rol) VALUES ('admin','Yönetici',?, 'YONETICI')",
                (sifre_hash(sifre),))
    if uretildi:
        with open(ilk_sifre_dosyasi, "w", encoding="utf-8") as f:
            f.write(f"Kullanıcı adı: admin\nŞifre: {sifre}\nİlk girişten sonra şifreyi değiştirip bu dosyayı silin.\n")
        _yaz("=" * 60)
        _yaz(" İLK YÖNETİCİ HESABI OLUŞTURULDU")
        _yaz(f" Kullanıcı adı: admin   Şifre: {sifre}")
        _yaz(" Girişten sonra sol menüdeki 'Şifre' bağlantısından değiştirin.")
        _yaz("=" * 60)
    return sifre


def _yaz(metin):
    """Windows konsolunda Türkçe karakterler hata vermesin."""
    try:
        print(metin)
    except UnicodeEncodeError:
        print(metin.encode("ascii", "replace").decode("ascii"))


def _th(token):
    return hashlib.sha256(token.encode()).hexdigest()


def oturum_ac(con, kullanici_id, ip):
    token = secrets.token_urlsafe(32)
    con.execute("DELETE FROM oturumlar WHERE bitis < ?", (time.time(),))
    con.execute("INSERT INTO oturumlar(token_hash, kullanici_id, bitis, ip) VALUES (?,?,?,?)",
                (_th(token), kullanici_id, time.time() + OTURUM_SURESI_SAAT * 3600, ip))
    con.execute("UPDATE kullanicilar SET son_giris=? WHERE id=?",
                (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), kullanici_id))
    return token


def oturum_kullanici(con, token):
    if not token:
        return None
    r = con.execute("""SELECT k.id, k.kullanici_adi, k.ad, k.rol FROM oturumlar o JOIN kullanicilar k
                       ON k.id=o.kullanici_id WHERE o.token_hash=? AND o.bitis>? AND k.aktif=1""",
                    (_th(token), time.time())).fetchone()
    if not r:
        return None
    # kayan süre
    con.execute("UPDATE oturumlar SET bitis=? WHERE token_hash=?",
                (time.time() + OTURUM_SURESI_SAAT * 3600, _th(token)))
    return dict(r)


def oturum_kapat(con, token):
    if token:
        con.execute("DELETE FROM oturumlar WHERE token_hash=?", (_th(token),))


def yetkili_mi(kullanici, method, yol):
    if kullanici["rol"] == "YONETICI":
        return True
    ilk = yol.split("/")[0]
    if ilk == "ayarlar" and method == "GET":
        return True
    if yol == "kullanicilar/sifre":
        return True
    return ilk not in YONETICI_YOLLARI


class DenemeSiniri:
    """Aynı IP veya kullanıcı adı için 15 dakikada 8 hatalı denemeden sonra 15 dakika kilit."""

    def __init__(self, limit=8, pencere=900):
        self.limit, self.pencere = limit, pencere
        self.kayit = {}
        self.kilit = threading.Lock()

    def _temizle(self, anahtar, simdi):
        self.kayit[anahtar] = [t for t in self.kayit.get(anahtar, []) if simdi - t < self.pencere]

    def engelli(self, *anahtarlar):
        simdi = time.time()
        with self.kilit:
            for a in anahtarlar:
                self._temizle(a, simdi)
                if len(self.kayit[a]) >= self.limit:
                    return True
        return False

    def hata(self, *anahtarlar):
        with self.kilit:
            for a in anahtarlar:
                self.kayit.setdefault(a, []).append(time.time())

    def basari(self, *anahtarlar):
        with self.kilit:
            for a in anahtarlar:
                self.kayit.pop(a, None)


deneme = DenemeSiniri()
