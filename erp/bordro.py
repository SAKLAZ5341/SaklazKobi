"""Türkiye ücret bordrosu hesaplama.

Kurallar (2026):
- SGK işçi payı %14, işsizlik işçi %1 (SGK matrahı üzerinden; taban = asgari ücret, tavan = asgari ücretin 9 katı)
- Gelir vergisi matrahı = toplam brüt - SGK işçi - işsizlik işçi; kümülatif matraha göre dilimli tarife
- Asgari ücret istisnası: asgari ücretin kümülatif matrahına isabet eden vergi kadar GV istisnası,
  asgari ücretin damga vergisi kadar DV istisnası (gün oranlı)
- Damga vergisi binde 7,59 (toplam brüt üzerinden)
Bütün oranlar Ayarlar tablosundan gelir; yasal değişiklikte oradan güncellenir.
"""
import calendar
import datetime


def r2(x):
    return round(x + 1e-9, 2) if x >= 0 else -round(-x + 1e-9, 2)


def parse_dilimler(text):
    """'190000:15;400000:20;...;0:40' -> [(ust_sinir veya None, oran)]"""
    out = []
    for part in text.split(";"):
        part = part.strip()
        if not part:
            continue
        lim, rate = part.split(":")
        lim = float(lim)
        out.append((lim if lim > 0 else None, float(rate) / 100))
    return out


def kumulatif_vergi(matrah, dilimler):
    """Toplam (kümülatif) matrah için yıllık vergi."""
    vergi = 0.0
    alt = 0.0
    for ust, oran in dilimler:
        if ust is None or matrah <= ust:
            vergi += (matrah - alt) * oran
            return vergi
        vergi += (ust - alt) * oran
        alt = ust
    return vergi


def donem_vergisi(onceki_kum, bu_ay_matrah, dilimler):
    return kumulatif_vergi(onceki_kum + bu_ay_matrah, dilimler) - kumulatif_vergi(onceki_kum, dilimler)


class Parametreler:
    def __init__(self, ayar):
        f = lambda k: float(str(ayar.get(k, "0")).replace(",", "."))
        self.asgari = f("asgari_ucret_brut")
        self.tavan = f("sgk_tavan_brut")
        self.sgk_isci = f("sgk_isci_orani") / 100
        self.issizlik_isci = f("issizlik_isci_orani") / 100
        self.sgk_isveren = f("sgk_isveren_orani") / 100
        self.issizlik_isveren = f("issizlik_isveren_orani") / 100
        self.damga = f("damga_orani") / 1000
        self.dilimler = parse_dilimler(ayar.get("gv_dilimleri", ""))
        self.fm_carpan = f("fazla_mesai_carpani") or 1.5
        self.aylik_saat = f("aylik_calisma_saati") or 225


def hesapla(p, ay, gun, brut_aylik, fazla_mesai_saat=0.0, ek_odeme=0.0,
            onceki_kum_matrah=0.0, avans=0.0, diger_kesinti=0.0):
    """Tek personel, tek ay bordrosu. Sözlük döner."""
    gun = max(0, min(30, int(gun)))
    oran = gun / 30.0
    brut_hak = brut_aylik * oran
    fm_tutar = fazla_mesai_saat * (brut_aylik / p.aylik_saat) * p.fm_carpan
    toplam_brut = brut_hak + fm_tutar + ek_odeme

    # SGK matrahı: taban ve tavan gün oranlı
    taban = p.asgari * oran
    tavan = p.tavan * oran
    sgk_matrah = min(max(toplam_brut, taban), tavan) if gun > 0 else 0.0
    sgk_isci = sgk_matrah * p.sgk_isci
    issizlik_isci = sgk_matrah * p.issizlik_isci

    gv_matrah = max(0.0, toplam_brut - sgk_isci - issizlik_isci)
    hesaplanan_gv = donem_vergisi(onceki_kum_matrah, gv_matrah, p.dilimler)

    # Asgari ücret istisnası (asgari ücretin kendi kümülatif matrahı üzerinden)
    asg_aylik_matrah = p.asgari * (1 - p.sgk_isci - p.issizlik_isci)
    asg_onceki = asg_aylik_matrah * (ay - 1)
    gv_istisna = donem_vergisi(asg_onceki, asg_aylik_matrah, p.dilimler) * oran
    gv_istisna = min(gv_istisna, hesaplanan_gv)
    gelir_vergisi = max(0.0, hesaplanan_gv - gv_istisna)

    hesaplanan_damga = toplam_brut * p.damga
    damga_istisna = min(p.asgari * oran * p.damga, hesaplanan_damga)
    damga_vergisi = max(0.0, hesaplanan_damga - damga_istisna)

    net = toplam_brut - sgk_isci - issizlik_isci - gelir_vergisi - damga_vergisi
    odenecek = net - avans - diger_kesinti

    sgk_isveren = sgk_matrah * p.sgk_isveren
    issizlik_isveren = sgk_matrah * p.issizlik_isveren

    res = dict(
        gun=gun, brut_ucret=brut_aylik, brut_hak=brut_hak,
        fazla_mesai_saat=fazla_mesai_saat, fazla_mesai_tutar=fm_tutar, ek_odeme=ek_odeme,
        toplam_brut=toplam_brut, sgk_matrah=sgk_matrah, sgk_isci=sgk_isci,
        issizlik_isci=issizlik_isci, gv_matrah=gv_matrah,
        kumulatif_matrah=onceki_kum_matrah + gv_matrah,
        hesaplanan_gv=hesaplanan_gv, gv_istisna=gv_istisna, gelir_vergisi=gelir_vergisi,
        hesaplanan_damga=hesaplanan_damga, damga_istisna=damga_istisna,
        damga_vergisi=damga_vergisi, net_ucret=net, avans_kesinti=avans,
        diger_kesinti=diger_kesinti, odenecek_net=odenecek,
        sgk_isveren=sgk_isveren, issizlik_isveren=issizlik_isveren,
        isveren_maliyet=toplam_brut + sgk_isveren + issizlik_isveren,
    )
    for k, v in res.items():
        if isinstance(v, float) and k not in ("fazla_mesai_saat",):
            res[k] = r2(v)
    return res


def netten_brute(p, ay, gun, hedef_net, onceki_kum_matrah=0.0):
    """Tam ay için istenen nete karşılık gelen aylık brütü bulur (ikili arama)."""
    lo, hi = 0.0, max(hedef_net * 3, p.asgari * 3)
    for _ in range(80):
        mid = (lo + hi) / 2
        net = hesapla(p, ay, 30, mid, onceki_kum_matrah=onceki_kum_matrah)["net_ucret"]
        if net < hedef_net:
            lo = mid
        else:
            hi = mid
    return r2(hi)


def calisma_gunu(yil, ay, ise_giris, isten_cikis, eksik_gun):
    """SGK usulü 30 gün üzerinden prim günü."""
    son_gun = calendar.monthrange(yil, ay)[1]
    bas = datetime.date(yil, ay, 1)
    bit = datetime.date(yil, ay, son_gun)
    g = datetime.date.fromisoformat(ise_giris) if ise_giris else bas
    c = datetime.date.fromisoformat(isten_cikis) if isten_cikis else None
    if g > bit or (c and c < bas):
        return 0
    basla = max(bas, g)
    bitir = min(bit, c) if c else bit
    if basla == bas and bitir == bit:
        gun = 30
    else:
        gun = (bitir - basla).days + 1
        if bitir == bit and son_gun == 31:
            gun -= 1  # 31 çeken ayda 30'a tamamla mantığı
        elif bitir == bit and son_gun < 30:
            gun += 30 - son_gun
        gun = min(gun, 30)
    return max(0, gun - eksik_gun)
