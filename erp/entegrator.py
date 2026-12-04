"""e-Fatura / e-Arşiv / e-İrsaliye gönderim katmanı.

GİB'e doğrudan gönderim için mali mühür ve GİB onaylı bir ÖZEL ENTEGRATÖR
(ör. Uyumsoft, Logo, Foriba/Sovos, İzibiz, QNB eSolutions, Nilvera ...) ya da
GİB e-Belge portalı gerekir. Bu program faturayı/irsaliyeyi resmi UBL-TR XML
formatında üretir ve aşağıdaki "Entegrator" arayüzü üzerinden iletir.

Mevcut sağlayıcılar:
  - DosyaEntegrator: XML'i veri/giden_belgeler klasörüne kaydeder. Bu dosya
    entegratörün web paneline ya da GİB portalına "XML yükle" ile yüklenebilir.
  - OrnekApiEntegrator: Bir entegratörün REST/SOAP API'sine bağlanmak için
    şablon. Firmanın kullandığı entegratörün API dokümanına göre
    `gonder` ve `durum_sorgula` metotları doldurulur.

Yeni entegratör eklemek için Entegrator sınıfından türetip SAGLAYICILAR
sözlüğüne kaydetmek yeterlidir.
"""
import base64
import json
import os
import urllib.error
import urllib.request

from . import db


class GonderimSonucu:
    def __init__(self, basarili, mesaj, durum="GONDERILDI", referans=""):
        self.basarili = basarili
        self.mesaj = mesaj
        self.durum = durum if basarili else "HATA"
        self.referans = referans


class Entegrator:
    ad = "Temel"

    def __init__(self, ayar):
        self.ayar = ayar

    def gonder(self, belge, xml_text, alici):
        raise NotImplementedError

    def durum_sorgula(self, belge):
        return GonderimSonucu(True, "Durum sorgulama bu sağlayıcıda desteklenmiyor.", belge.get("durum", ""))

    def mukellef_sorgula(self, vkn):
        """Alıcının e-Fatura mükellefi olup olmadığını ve posta kutusu etiketini döner."""
        return None


class DosyaEntegrator(Entegrator):
    ad = "Dosyaya kaydet (manuel yükleme)"

    def gonder(self, belge, xml_text, alici):
        os.makedirs(db.OUTBOX_DIR, exist_ok=True)
        tur = "efatura" if belge["tur"] == "FATURA" else "eirsaliye"
        if belge["tur"] == "FATURA" and belge.get("senaryo") == "EARSIVFATURA":
            tur = "earsiv"
        dosya = os.path.join(db.OUTBOX_DIR, f"{tur}_{belge['belge_no']}_{belge['uuid']}.xml")
        with open(dosya, "w", encoding="utf-8") as f:
            f.write(xml_text)
        return GonderimSonucu(
            True,
            f"XML kaydedildi: {dosya}. Entegratör panelinize veya GİB portalına yükleyiniz.",
            durum="ONAYLI",
            referans=dosya,
        )


class OrnekApiEntegrator(Entegrator):
    """Şablon: Entegratörünüzün API dokümanına göre uyarlayın."""
    ad = "API ile gönder (şablon)"

    def gonder(self, belge, xml_text, alici):
        url = (self.ayar.get("entegrator_url") or "").strip()
        if not url:
            return GonderimSonucu(False, "Ayarlar > Entegratör bölümünde API adresi tanımlı değil.")
        payload = json.dumps({
            "belgeTuru": belge["tur"],
            "senaryo": belge.get("senaryo"),
            "uuid": belge["uuid"],
            "belgeNo": belge["belge_no"],
            "gondericiEtiket": self.ayar.get("entegrator_gonderici_etiket"),
            "aliciEtiket": alici.get("posta_kutusu"),
            "aliciVkn": alici.get("vkn_tckn"),
            "testModu": self.ayar.get("entegrator_test_modu") == "1",
            "xmlBase64": base64.b64encode(xml_text.encode("utf-8")).decode("ascii"),
        }).encode("utf-8")
        req = urllib.request.Request(url, data=payload, method="POST",
                                     headers={"Content-Type": "application/json"})
        kul, sif = self.ayar.get("entegrator_kullanici", ""), self.ayar.get("entegrator_sifre", "")
        if kul:
            token = base64.b64encode(f"{kul}:{sif}".encode()).decode()
            req.add_header("Authorization", f"Basic {token}")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read().decode("utf-8", "replace")
                return GonderimSonucu(True, f"Entegratör yanıtı: {body[:500]}", referans=belge["uuid"])
        except Exception as ex:  # ağ, kimlik doğrulama vb.
            return GonderimSonucu(False, f"Gönderim hatası: {ex}")


class UyumsoftEntegrator(Entegrator):
    """Uyumsoft özel entegratör SOAP servisi.

    ÖNEMLİ: Bu bağlayıcı Uyumsoft'un genel bilinen "Integration" servis yapısına
    göre yazılmıştır. Canlıya almadan önce Uyumsoft'tan alınacak API dokümanı ve
    TEST hesabı ile mutlaka denenmelidir. Ayarlar:
      entegrator_url       : boşsa test/canlı adresi otomatik seçilir
      entegrator_kullanici : Uyumsoft web servis kullanıcı adı
      entegrator_sifre     : Uyumsoft web servis şifresi
      entegrator_test_modu : 1 = test ortamı
    """
    ad = "Uyumsoft (web servis)"
    TEST_URL = "https://efatura-test.uyumsoft.com.tr/Services/Integration"
    CANLI_URL = "https://efatura.uyumsoft.com.tr/Services/Integration"

    def _url(self):
        u = (self.ayar.get("entegrator_url") or "").strip()
        if u:
            return u
        return self.TEST_URL if self.ayar.get("entegrator_test_modu", "1") == "1" else self.CANLI_URL

    def _soap(self, action, body):
        from xml.sax.saxutils import escape as esc
        kul = esc(self.ayar.get("entegrator_kullanici") or "")
        sif = esc(self.ayar.get("entegrator_sifre") or "")
        env = f"""<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">
<s:Header><o:Security s:mustUnderstand="1" xmlns:o="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd">
<o:UsernameToken><o:Username>{kul}</o:Username><o:Password>{sif}</o:Password></o:UsernameToken></o:Security></s:Header>
<s:Body>{body}</s:Body></s:Envelope>"""
        req = urllib.request.Request(self._url(), data=env.encode("utf-8"), method="POST", headers={
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": f"http://tempuri.org/IIntegration/{action}",
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return True, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as ex:
            return False, ex.read().decode("utf-8", "replace")
        except Exception as ex:
            return False, str(ex)

    @staticmethod
    def _ubl_govdesi(xml_text, kok):
        """UBL belgesinin kök elemanının içini döner (XML başlığı olmadan)."""
        import re
        m = re.search(rf"<{kok}[^>]*>(.*)</{kok}>", xml_text, re.S)
        return m.group(1) if m else ""

    def gonder(self, belge, xml_text, alici):
        from xml.sax.saxutils import quoteattr
        if not self.ayar.get("entegrator_kullanici"):
            return GonderimSonucu(False, "Uyumsoft kullanıcı adı/şifresi Ayarlar'da tanımlı değil.")
        ns = ('xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
              'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2" '
              'xmlns:ext="urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2"')
        if belge["tur"] == "FATURA":
            earsiv = belge.get("senaryo") == "EARSIVFATURA"
            govde = self._ubl_govdesi(xml_text, "Invoice")
            body = (f'<SendInvoice xmlns="http://tempuri.org/"><invoices>'
                    f'<InvoiceInfo LocalDocumentId={quoteattr(str(belge["id"]))}>'
                    f'<Invoice {ns}>{govde}</Invoice>'
                    f'<TargetCustomer VknTckn={quoteattr(alici.get("vkn_tckn") or "")} '
                    f'Alias={quoteattr(alici.get("posta_kutusu") or "")} Title={quoteattr(alici.get("unvan") or "")}/>'
                    + ('<EArchiveInvoiceInfo DeliveryType="Electronic"/>' if earsiv else '')
                    + f'<Scenario>{"eArchive" if earsiv else "eInvoice"}</Scenario>'
                    f'</InvoiceInfo></invoices></SendInvoice>')
            ok, yanit = self._soap("SendInvoice", body)
        else:
            govde = self._ubl_govdesi(xml_text, "DespatchAdvice")
            body = (f'<SendDespatchAdvice xmlns="http://tempuri.org/"><despatchAdvices>'
                    f'<DespatchAdviceInfo LocalDocumentId={quoteattr(str(belge["id"]))}>'
                    f'<DespatchAdvice {ns}>{govde}</DespatchAdvice>'
                    f'<TargetCustomer VknTckn={quoteattr(alici.get("vkn_tckn") or "")} '
                    f'Alias={quoteattr(alici.get("posta_kutusu") or "")} Title={quoteattr(alici.get("unvan") or "")}/>'
                    f'</DespatchAdviceInfo></despatchAdvices></SendDespatchAdvice>')
            ok, yanit = self._soap("SendDespatchAdvice", body)
        basarili = ok and 'IsSucceded="true"' in yanit
        return GonderimSonucu(basarili, ("Uyumsoft: " if basarili else "Uyumsoft hata: ") + yanit[:800],
                              referans=belge["uuid"])

    def mukellef_sorgula(self, vkn):
        ok, yanit = self._soap("IsEInvoiceUser",
                               f'<IsEInvoiceUser xmlns="http://tempuri.org/"><vknTckn>{vkn}</vknTckn><alias></alias></IsEInvoiceUser>')
        return {"basarili": ok, "yanit": yanit[:800]}


SAGLAYICILAR = {
    "dosya": DosyaEntegrator,
    "uyumsoft": UyumsoftEntegrator,
    "api": OrnekApiEntegrator,
}


def get(ayar):
    cls = SAGLAYICILAR.get(ayar.get("entegrator") or "dosya", DosyaEntegrator)
    return cls(ayar)
