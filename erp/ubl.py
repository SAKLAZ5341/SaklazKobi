"""UBL-TR 1.2 e-Fatura (Invoice) ve e-İrsaliye (DespatchAdvice) XML üretimi.

Üretilen XML imzasızdır. Mali mühür / e-imza ve GİB'e iletim özel entegratör
(veya GİB portal) tarafından yapılır; bkz. entegrator.py.
"""
from xml.sax.saxutils import escape

BIRIM_KODLARI = {
    "ADET": "C62", "KG": "KGM", "TON": "TNE", "M": "MTR", "M2": "MTK", "M3": "MTQ",
    "LT": "LTR", "PAKET": "PA", "KOLI": "CT", "SET": "SET", "SAAT": "HUR", "GUN": "DAY",
}
BIRIMLER = list(BIRIM_KODLARI.keys())

NS_INVOICE = (
    'xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" '
    'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
    'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2" '
    'xmlns:ext="urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
)
NS_DESPATCH = (
    'xmlns="urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2" '
    'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
    'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2" '
    'xmlns:ext="urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
)


def e(v):
    return escape(str(v if v is not None else ""))


def amt(v):
    return f"{float(v or 0):.2f}"


def qty(v):
    s = f"{float(v or 0):.4f}".rstrip("0").rstrip(".")
    return s or "0"


def _opt(tag, val):
    return f"<cbc:{tag}>{e(val)}</cbc:{tag}>" if (val or "").strip() else ""


def _party(p, tag):
    """p: dict(unvan, vkn_tckn, vergi_dairesi, adres, ilce, il, ulke, posta_kodu, telefon, eposta)"""
    vkn = (p.get("vkn_tckn") or "").strip()
    scheme = "TCKN" if len(vkn) == 11 else "VKN"
    person = ""
    if scheme == "TCKN":
        parts = (p.get("unvan") or "").strip().split()
        first = " ".join(parts[:-1]) if len(parts) > 1 else (parts[0] if parts else "")
        family = parts[-1] if len(parts) > 1 else ""
        person = (f"<cac:Person><cbc:FirstName>{e(first)}</cbc:FirstName>"
                  f"<cbc:FamilyName>{e(family)}</cbc:FamilyName></cac:Person>")
    contact = ""
    if p.get("telefon") or p.get("eposta"):
        contact = "<cac:Contact>"
        if p.get("telefon"):
            contact += f"<cbc:Telephone>{e(p['telefon'])}</cbc:Telephone>"
        if p.get("eposta"):
            contact += f"<cbc:ElectronicMail>{e(p['eposta'])}</cbc:ElectronicMail>"
        contact += "</cac:Contact>"
    extra_ids = ""
    if p.get("mersis"):
        extra_ids += f'<cac:PartyIdentification><cbc:ID schemeID="MERSISNO">{e(p["mersis"])}</cbc:ID></cac:PartyIdentification>'
    if p.get("ticaret_sicil"):
        extra_ids += f'<cac:PartyIdentification><cbc:ID schemeID="TICARETSICILNO">{e(p["ticaret_sicil"])}</cbc:ID></cac:PartyIdentification>'
    return f"""<cac:{tag}><cac:Party>
{_opt('WebsiteURI', p.get('web'))}
<cac:PartyIdentification><cbc:ID schemeID="{scheme}">{e(vkn)}</cbc:ID></cac:PartyIdentification>{extra_ids}
<cac:PartyName><cbc:Name>{e(p.get('unvan'))}</cbc:Name></cac:PartyName>
<cac:PostalAddress>
{_opt('StreetName', p.get('adres'))}
<cbc:CitySubdivisionName>{e(p.get('ilce'))}</cbc:CitySubdivisionName>
<cbc:CityName>{e(p.get('il'))}</cbc:CityName>
{_opt('PostalZone', p.get('posta_kodu'))}
<cac:Country><cbc:Name>{e(p.get('ulke') or 'Türkiye')}</cbc:Name></cac:Country>
</cac:PostalAddress>
<cac:PartyTaxScheme><cac:TaxScheme><cbc:Name>{e(p.get('vergi_dairesi'))}</cbc:Name></cac:TaxScheme></cac:PartyTaxScheme>
{contact}{person}
</cac:Party></cac:{tag}>"""


def firma_party(ayar):
    return dict(
        unvan=ayar.get("firma_unvan"), vkn_tckn=ayar.get("firma_vkn"),
        vergi_dairesi=ayar.get("firma_vergi_dairesi"), adres=ayar.get("firma_adres"),
        ilce=ayar.get("firma_ilce"), il=ayar.get("firma_il"),
        posta_kodu=ayar.get("firma_posta_kodu"), telefon=ayar.get("firma_telefon"),
        eposta=ayar.get("firma_eposta"), web=ayar.get("firma_web"),
        mersis=ayar.get("firma_mersis"), ticaret_sicil=ayar.get("firma_ticaret_sicil"),
        ulke="Türkiye",
    )


def fatura_xml(belge, kalemler, cari, ayar, irsaliye=None):
    cur = belge.get("para_birimi") or "TRY"
    # KDV oranına göre grupla
    kdv_grup = {}
    for k in kalemler:
        g = kdv_grup.setdefault(float(k["kdv_orani"]), [0.0, 0.0])
        g[0] += float(k["tutar"])
        g[1] += float(k["kdv_tutar"])
    subtotals = "".join(
        f"""<cac:TaxSubtotal><cbc:TaxableAmount currencyID="{cur}">{amt(v[0])}</cbc:TaxableAmount>
<cbc:TaxAmount currencyID="{cur}">{amt(v[1])}</cbc:TaxAmount><cbc:Percent>{qty(o)}</cbc:Percent>
<cac:TaxCategory>{'<cbc:TaxExemptionReasonCode>351</cbc:TaxExemptionReasonCode><cbc:TaxExemptionReason>KDV - İstisna Olmayan Diğer</cbc:TaxExemptionReason>' if o == 0 else ''}<cac:TaxScheme><cbc:Name>KDV</cbc:Name><cbc:TaxTypeCode>0015</cbc:TaxTypeCode></cac:TaxScheme></cac:TaxCategory>
</cac:TaxSubtotal>"""
        for o, v in sorted(kdv_grup.items()))

    lines = []
    for i, k in enumerate(kalemler, 1):
        unit = BIRIM_KODLARI.get(k.get("birim") or "ADET", "C62")
        brut = float(k["miktar"]) * float(k["birim_fiyat"])
        allowance = ""
        if float(k.get("iskonto_tutar") or 0) > 0:
            allowance = (f'<cac:AllowanceCharge><cbc:ChargeIndicator>false</cbc:ChargeIndicator>'
                         f'<cbc:MultiplierFactorNumeric>{float(k["iskonto_orani"]) / 100:.4f}</cbc:MultiplierFactorNumeric>'
                         f'<cbc:Amount currencyID="{cur}">{amt(k["iskonto_tutar"])}</cbc:Amount>'
                         f'<cbc:BaseAmount currencyID="{cur}">{amt(brut)}</cbc:BaseAmount></cac:AllowanceCharge>')
        lines.append(f"""<cac:InvoiceLine>
<cbc:ID>{i}</cbc:ID>
<cbc:InvoicedQuantity unitCode="{unit}">{qty(k['miktar'])}</cbc:InvoicedQuantity>
<cbc:LineExtensionAmount currencyID="{cur}">{amt(k['tutar'])}</cbc:LineExtensionAmount>
{allowance}
<cac:TaxTotal><cbc:TaxAmount currencyID="{cur}">{amt(k['kdv_tutar'])}</cbc:TaxAmount>
<cac:TaxSubtotal><cbc:TaxableAmount currencyID="{cur}">{amt(k['tutar'])}</cbc:TaxableAmount>
<cbc:TaxAmount currencyID="{cur}">{amt(k['kdv_tutar'])}</cbc:TaxAmount><cbc:Percent>{qty(k['kdv_orani'])}</cbc:Percent>
<cac:TaxCategory><cac:TaxScheme><cbc:Name>KDV</cbc:Name><cbc:TaxTypeCode>0015</cbc:TaxTypeCode></cac:TaxScheme></cac:TaxCategory>
</cac:TaxSubtotal></cac:TaxTotal>
<cac:Item><cbc:Name>{e(k.get('aciklama'))}</cbc:Name>{f"<cac:SellersItemIdentification><cbc:ID>{e(k['urun_kod'])}</cbc:ID></cac:SellersItemIdentification>" if k.get('urun_kod') else ''}</cac:Item>
<cac:Price><cbc:PriceAmount currencyID="{cur}">{float(k['birim_fiyat']):.4f}</cbc:PriceAmount></cac:Price>
</cac:InvoiceLine>""")

    despatch = ""
    if irsaliye:
        despatch = (f"<cac:DespatchDocumentReference><cbc:ID>{e(irsaliye['belge_no'])}</cbc:ID>"
                    f"<cbc:IssueDate>{e(irsaliye['tarih'])}</cbc:IssueDate></cac:DespatchDocumentReference>")

    notes = "".join(f"<cbc:Note>{e(n)}</cbc:Note>" for n in (belge.get("aciklama") or "").splitlines() if n.strip())
    if belge.get("senaryo") == "EARSIVFATURA":
        notes += "<cbc:Note>Gönderim Şekli: ELEKTRONIK</cbc:Note>"
    sup = firma_party(ayar)

    ara = float(belge["ara_toplam"])
    isk = float(belge["iskonto_toplam"])
    net = ara - isk
    payment = ""
    if belge.get("vade_tarihi"):
        payment = (f"<cac:PaymentMeans><cbc:PaymentMeansCode>1</cbc:PaymentMeansCode>"
                   f"<cbc:PaymentDueDate>{e(belge['vade_tarihi'])}</cbc:PaymentDueDate>"
                   + (f"<cac:PayeeFinancialAccount><cbc:ID>{e(ayar.get('firma_iban'))}</cbc:ID></cac:PayeeFinancialAccount>" if ayar.get('firma_iban') else "")
                   + "</cac:PaymentMeans>")

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice {NS_INVOICE}>
<ext:UBLExtensions><ext:UBLExtension><ext:ExtensionContent/></ext:UBLExtension></ext:UBLExtensions>
<cbc:UBLVersionID>2.1</cbc:UBLVersionID>
<cbc:CustomizationID>TR1.2</cbc:CustomizationID>
<cbc:ProfileID>{e(belge.get('senaryo') or 'TEMELFATURA')}</cbc:ProfileID>
<cbc:ID>{e(belge['belge_no'])}</cbc:ID>
<cbc:CopyIndicator>false</cbc:CopyIndicator>
<cbc:UUID>{e(belge['uuid'])}</cbc:UUID>
<cbc:IssueDate>{e(belge['tarih'])}</cbc:IssueDate>
<cbc:IssueTime>{e(belge.get('saat') or '12:00:00')}</cbc:IssueTime>
<cbc:InvoiceTypeCode>{e(belge.get('tip') or 'SATIS')}</cbc:InvoiceTypeCode>
{notes}
<cbc:DocumentCurrencyCode>{cur}</cbc:DocumentCurrencyCode>
<cbc:LineCountNumeric>{len(kalemler)}</cbc:LineCountNumeric>
{despatch}
{_party(sup, 'AccountingSupplierParty')}
{_party(cari, 'AccountingCustomerParty')}
{payment}
<cac:TaxTotal><cbc:TaxAmount currencyID="{cur}">{amt(belge['kdv_toplam'])}</cbc:TaxAmount>
{subtotals}
</cac:TaxTotal>
<cac:LegalMonetaryTotal>
<cbc:LineExtensionAmount currencyID="{cur}">{amt(net)}</cbc:LineExtensionAmount>
<cbc:TaxExclusiveAmount currencyID="{cur}">{amt(net)}</cbc:TaxExclusiveAmount>
<cbc:TaxInclusiveAmount currencyID="{cur}">{amt(belge['genel_toplam'])}</cbc:TaxInclusiveAmount>
<cbc:AllowanceTotalAmount currencyID="{cur}">{amt(isk)}</cbc:AllowanceTotalAmount>
<cbc:PayableAmount currencyID="{cur}">{amt(belge['genel_toplam'])}</cbc:PayableAmount>
</cac:LegalMonetaryTotal>
{''.join(lines)}
</Invoice>
"""


def irsaliye_xml(belge, kalemler, cari, ayar):
    lines = []
    for i, k in enumerate(kalemler, 1):
        unit = BIRIM_KODLARI.get(k.get("birim") or "ADET", "C62")
        lines.append(f"""<cac:DespatchLine>
<cbc:ID>{i}</cbc:ID>
<cbc:DeliveredQuantity unitCode="{unit}">{qty(k['miktar'])}</cbc:DeliveredQuantity>
<cac:OrderLineReference><cbc:LineID>{i}</cbc:LineID></cac:OrderLineReference>
<cac:Item><cbc:Name>{e(k.get('aciklama'))}</cbc:Name>{f"<cac:SellersItemIdentification><cbc:ID>{e(k['urun_kod'])}</cbc:ID></cac:SellersItemIdentification>" if k.get('urun_kod') else ''}</cac:Item>
</cac:DespatchLine>""")

    sup = firma_party(ayar)
    notes = "".join(f"<cbc:Note>{e(n)}</cbc:Note>" for n in (belge.get("aciklama") or "").splitlines() if n.strip())
    sevk_tarihi = belge.get("sevk_tarihi") or belge["tarih"]
    driver = ""
    if belge.get("sofor_ad"):
        driver = (f"<cac:DriverPerson><cbc:FirstName>{e(belge['sofor_ad'])}</cbc:FirstName>"
                  f"<cbc:FamilyName>{e(belge.get('sofor_soyad'))}</cbc:FamilyName>"
                  f"<cbc:Title>Şoför</cbc:Title>"
                  f"<cbc:NationalityID>{e(belge.get('sofor_tckn'))}</cbc:NationalityID></cac:DriverPerson>")
    equipment = ""
    if belge.get("dorse_plaka"):
        equipment = (f'<cac:TransportHandlingUnit><cac:TransportEquipment><cbc:ID schemeID="DORSEPLAKA">'
                     f'{e(belge["dorse_plaka"])}</cbc:ID></cac:TransportEquipment></cac:TransportHandlingUnit>')
    road = ""
    if belge.get("plaka"):
        road = (f'<cac:ShipmentStage><cac:TransportMeans><cac:RoadTransport>'
                f'<cbc:LicensePlateID schemeID="PLAKA">{e(belge["plaka"])}</cbc:LicensePlateID>'
                f'</cac:RoadTransport></cac:TransportMeans>{driver}</cac:ShipmentStage>')
    elif driver:
        road = f"<cac:ShipmentStage>{driver}</cac:ShipmentStage>"
    teslim = belge.get("teslim_adresi") or cari.get("adres") or ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<DespatchAdvice {NS_DESPATCH}>
<ext:UBLExtensions><ext:UBLExtension><ext:ExtensionContent/></ext:UBLExtension></ext:UBLExtensions>
<cbc:UBLVersionID>2.1</cbc:UBLVersionID>
<cbc:CustomizationID>TR1.2.1</cbc:CustomizationID>
<cbc:ProfileID>TEMELIRSALIYE</cbc:ProfileID>
<cbc:ID>{e(belge['belge_no'])}</cbc:ID>
<cbc:CopyIndicator>false</cbc:CopyIndicator>
<cbc:UUID>{e(belge['uuid'])}</cbc:UUID>
<cbc:IssueDate>{e(belge['tarih'])}</cbc:IssueDate>
<cbc:IssueTime>{e(belge.get('saat') or '12:00:00')}</cbc:IssueTime>
<cbc:DespatchAdviceTypeCode>SEVK</cbc:DespatchAdviceTypeCode>
{notes}
<cbc:LineCountNumeric>{len(kalemler)}</cbc:LineCountNumeric>
{_party(sup, 'DespatchSupplierParty')}
{_party(cari, 'DeliveryCustomerParty')}
<cac:Shipment>
<cbc:ID>1</cbc:ID>
<cac:GoodsItem><cbc:ValueAmount currencyID="TRY">{amt(belge.get('ara_toplam'))}</cbc:ValueAmount></cac:GoodsItem>
{road}
<cac:Delivery>
<cac:DeliveryAddress>
<cbc:StreetName>{e(teslim)}</cbc:StreetName>
<cbc:CitySubdivisionName>{e(cari.get('ilce'))}</cbc:CitySubdivisionName>
<cbc:CityName>{e(cari.get('il'))}</cbc:CityName>
<cac:Country><cbc:Name>{e(cari.get('ulke') or 'Türkiye')}</cbc:Name></cac:Country>
</cac:DeliveryAddress>
<cac:Despatch><cbc:ActualDespatchDate>{e(sevk_tarihi)}</cbc:ActualDespatchDate><cbc:ActualDespatchTime>{e(belge.get("saat") or "12:00:00")}</cbc:ActualDespatchTime></cac:Despatch>
</cac:Delivery>
{equipment}
</cac:Shipment>
{''.join(lines)}
</DespatchAdvice>
"""
