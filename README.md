# SaklazKobi

Döküm / taş işleri yapan küçük işletmeler için ön muhasebe, stok, e-Fatura / e-İrsaliye, personel ve bordro programı.

Program internette (bulut sunucu) veya tek bir bilgisayarda çalışır, tarayıcıda açılır ve kullanıcı adı/şifre ile girilir. Bütün veriler bilgisayardaki `veri/isletme.db` dosyasında durur. Hiçbir veri dışarı gönderilmez (e-Fatura gönderimi hariç).

## Modüller

| Modül | Neler yapılır |
|---|---|
| **Stok** | Ürün kartları (kod, birim: adet/kg/ton/m²/m³…), çoklu depo, stok giriş/çıkış (alış, satış, üretim, üretime sarf, fire, iade, numune), depo transferi, sayım ve sayım farkı, kritik stok uyarısı, ortalama maliyet ve stok değeri, Excel'e aktarma. Eksi stoğa düşmeyi engeller (ayarlardan açılabilir). |
| **Fatura / İrsaliye** | Satış ve alış faturaları, iade faturası, e-Fatura (Temel/Ticari) ve e-Arşiv senaryoları, sevk irsaliyesi (plaka, dorse, şoför), irsaliyeden tek tıkla fatura, iskonto, çoklu KDV oranı, vade. Onaylanınca stok ve cari hesap otomatik işlenir, GİB formatında numara verilir (ör. `DTF2026000000001`). Yazdırma ve UBL-TR XML indirme. |
| **Cariler** | Müşteri ve tedarikçi kartları, açılış bakiyesi, cari ekstre, alacak/borç bakiyeleri, faturaya bağlı tahsilat ve ödeme. |
| **Kasa / Banka** | Birden çok kasa ve banka hesabı, para girişi (gelir) ve çıkışı (gider) kategorileriyle, virman, Excel'e aktarma. |
| **Gelir-Gider Raporu** | Kategori bazında gelir ve giderler, aylık nakit akışı, satış ve alış faturası toplamları, KDV özeti (hesaplanan − indirilecek), personel maliyeti. |
| **Personel** | Personel kartları, günlük **giriş / çıkış** düğmeleri (saat otomatik), aylık puantaj (çalıştı, izin, rapor, ücretsiz izin, devamsız, tatil), fazla mesai otomatik hesabı. |
| **Bordro** | 2026 parametreleriyle brüt ve net maaş: SGK işçi/işveren, işsizlik, kümülatif gelir vergisi dilimleri, asgari ücret GV ve damga vergisi istisnası, eksik gün, fazla mesai, prim, avans kesintisi. Net ücretli personel için netten brüte hesap. Maaş ödemesi kasaya işlenir. Bordro yazdırma. |
| **Yedekleme** | Her açılışta otomatik yedek (`veri/yedekler`, son 60 yedek), elle yedek alma ve indirme. |

## İnternette yayınlama (Render.com)

Program internette çalışırken herkes kullanıcı adı ve şifreyle girer. Şifreler güvenli şekilde (PBKDF2) saklanır, 8 hatalı denemeden sonra 15 dakika kilitlenir, bağlantı HTTPS ile şifrelidir.

1. [render.com](https://render.com) adresinde GitHub hesabınızla üye olun.
2. **New → Blueprint** seçin, `SaklazKobi` deposunu seçin. Render `render.yaml` dosyasını okur.
3. `SAKLAZKOBI_ADMIN_SIFRE` değerini sorduğunda yönetici şifrenizi yazın (en az 8 karakter, harf ve rakam).
4. **Apply** deyin. Birkaç dakika sonra `https://saklazkobi-xxxx.onrender.com` adresi verilir.
5. Adrese girip `admin` kullanıcı adı ve belirlediğiniz şifreyle giriş yapın. **Ayarlar → Kullanıcılar**'dan çalışanlar için ayrı hesaplar açın.

Notlar:
- Starter plan (aylık yaklaşık 7 USD) ve 1 GB disk (aylık yaklaşık 0,25 USD) gerekir; ücretsiz planda veriler silinir.
- Veriler `/var/data` diskindedir. Program her açılışta ve her gün otomatik yedek alır; **Ayarlar → Yedeği İndir** ile ayda bir yedeği kendi bilgisayarınıza indirin.
- GitHub'a her yeni sürüm yüklendiğinde Render programı kendiliğinden günceller.
- Kendi alan adınızı (ör. `program.firmaniz.com`) Render panelinden **Custom Domain** ile bağlayabilirsiniz.

Docker ile başka bir sunucuda çalıştırmak için:
```
docker build -t saklazkobi .
docker run -d -p 8765:8765 -v saklazkobi-veri:/var/data -e SAKLAZKOBI_ADMIN_SIFRE=GucluSifre123 saklazkobi
```
Sunucunun önüne HTTPS sağlayan bir ters vekil (Caddy, Nginx) koyun ve `SAKLAZKOBI_HTTPS=1` verin.

| Ortam değişkeni | Açıklama |
|---|---|
| `SAKLAZKOBI_ADMIN_SIFRE` | İlk açılışta oluşturulan `admin` hesabının şifresi |
| `SAKLAZKOBI_VERI` | Veri klasörü (varsayılan: `veri`) |
| `HOST`, `PORT` | Dinleme adresi ve portu |
| `SAKLAZKOBI_HTTPS` | `1`: çerezleri yalnızca HTTPS üzerinden gönder |
| `SAKLAZKOBI_PROXY` | `1`: ters vekilin `X-Forwarded-For` başlığına güven |

## Kurulum (Windows, tek bilgisayar)

İlk açılışta `admin` kullanıcısı için rastgele bir şifre üretilir ve `veri/ilk_yonetici_sifresi.txt` dosyasına yazılır. Bu şifreyle girip **Şifre** bağlantısından değiştirin.

### Seçenek A: Hazır EXE (önerilen)
GitHub'da **Actions → Windows EXE** iş akışı her güncellemede `SaklazKobi.exe` üretir. Dosyayı indirip bir klasöre (ör. `C:\SaklazKobi`) koyun ve çift tıklayın. Python kurmak gerekmez. Veriler EXE'nin yanındaki `veri` klasöründe tutulur.

### Seçenek B: Python ile
1. [python.org](https://www.python.org/downloads/) adresinden Python 3.10 veya üstünü kurun. Kurulumda **"Add python.exe to PATH"** kutusunu işaretleyin.
2. Bu klasörü bilgisayara kopyalayın.
3. `SaklazKobi.bat` dosyasına çift tıklayın. Tarayıcıda program açılır (`http://127.0.0.1:8765`).

Ek kütüphane gerekmez; program yalnızca Python'un kendi kütüphanelerini kullanır.

Kendi EXE'nizi üretmek için `exe_olustur.bat` dosyasını çalıştırın; sonuç `dist\SaklazKobi.exe` olur.

### Ofisteki diğer bilgisayarlardan kullanmak
Ayarlar → Genel → **Ağ Erişimi** seçeneğini "Ofis ağındaki diğer bilgisayarlar da bağlanabilsin" yapıp programı yeniden başlatın. Diğer bilgisayarlar tarayıcıdan `http://<ana-bilgisayarın-IP-adresi>:8765` adresine girer. Windows Güvenlik Duvarı izin isterse "Özel ağ" için izin verin. Program yalnızca bir bilgisayarda (sunucu) çalışmalıdır.

## İlk kullanım
1. **Ayarlar → Firma Bilgileri**: ünvan, VKN, vergi dairesi, adres, IBAN.
2. **Ayarlar → e-Fatura seri** önekleri (3 harf). Entegratörünüzde kullandığınız seriyle aynı olmalı.
3. **Depolar** ve **Kasa/Banka** hesaplarını tanımlayın (açılış bakiyeleriyle).
4. **Ürün kartlarını** girin, açılış stoklarını **Stok Giriş → Açılış stoğu** ile girin.
5. **Carileri** açılış bakiyeleriyle girin.
6. **Personel kartlarını** girin. Yıl ortasında geçiyorsanız "Programa Geçiş Yılı" ve "Önceki Kümülatif GV Matrahı" alanlarını eski bordrodan doldurun (doğru vergi dilimi için).

## e-Fatura / e-İrsaliye hakkında önemli bilgi

GİB kuralları gereği hiçbir program e-Fatura / e-İrsaliye'yi tek başına GİB'e gönderemez. Belgenin mali mühürle imzalanıp iletilmesi için şu yollardan biri gerekir:

1. **Özel entegratör (API ile)**: SaklazKobi belgeyi hazırlar ve entegratörün web servisine otomatik gönderir. Entegratöre yalnızca entegrasyon + kontör ücreti ödenir, ayrıca bir arayüz/program lisansı gerekmez.
2. **GİB e-Belge Portalı**: Program XML'i `veri/giden_belgeler` klasörüne kaydeder ("Dosyaya kaydet" yöntemi), dosya portala elle yüklenir, sonra belgede **"Elle Yüklendi Olarak İşaretle"** denir. Portal belgeleri sınırlı süre saklar; yasal saklama süresi 10 yıldır.
3. **GİB'e doğrudan entegrasyon**: GİB'in ayrıca izin verdiği, yüksek teknik şartları olan yöntem. Küçük işletmeler için uygun değildir.

Ayarlar → **e-Fatura / e-İrsaliye Entegratörü** bölümünde yöntem seçilir:

| Yöntem | Durum |
|---|---|
| Dosyaya kaydet | Hazır. UBL-TR 1.2 XML üretir. |
| Uyumsoft (web servis) | Bağlantı kodu hazır; Uyumsoft'tan alınacak **API kullanıcı bilgileri ve dokümanı** ile **TEST ortamında doğrulanmalı**. |
| API ile gönder (şablon) | Başka bir entegratör (İzibiz, Mikro, Sovos, Nilvera, QNB vb.) için uyarlanacak şablon. |

Yeni bir entegratör eklemek için `erp/entegrator.py` içinde `Entegrator` sınıfından türetip `SAGLAYICILAR` sözlüğüne eklemek yeterlidir.

> Üretilen XML imzasızdır; mali mühür/imzayı entegratör ekler. Canlıya geçmeden önce entegratörün test ortamında birkaç belge gönderip GİB doğrulamasından geçtiğini kontrol edin.

## Bordro parametreleri (2026)

| Parametre | Değer |
|---|---|
| Brüt asgari ücret | 33.030,00 TL (net 28.075,50 TL) |
| SGK tavanı | 297.270,00 TL |
| SGK işçi / işsizlik işçi | %14 / %1 |
| SGK işveren / işsizlik işveren | %21,75 teşviksiz (imalat 5 puan teşvikli %16,75) / %2 |
| Damga vergisi | binde 7,59 |
| GV dilimleri | 190.000 %15 · 400.000 %20 · 1.500.000 %27 · 5.300.000 %35 · üstü %40 |

Yasal değişikliklerde değerler **Ayarlar → Bordro Parametreleri** bölümünden güncellenir. Bordro sonuçlarını resmi beyan öncesi mali müşavirinizle kontrol ediniz.

## Geliştirme

```
python SaklazKobi.py              # sunucuyu başlatır ve tarayıcıyı açar
python -m unittest discover -s tests -v
```

Yapı:
```
SaklazKobi.py        başlatıcı
erp/db.py            SQLite şeması, ayarlar, yedekleme
erp/auth.py          kullanıcılar, şifreler, oturumlar, yetkiler
erp/server.py        HTTP sunucu ve iş kuralları (stok, belge, cari, kasa, bordro)
erp/bordro.py        Türkiye bordro hesaplaması
erp/ubl.py           UBL-TR e-Fatura ve e-İrsaliye XML üretimi
erp/entegrator.py    entegratör bağlantı katmanı
static/              arayüz (HTML/CSS/JS, bağımlılıksız)
```
