/* SaklazKobi arayüzü (bağımlılıksız) */
"use strict";
let META = {};
const $ = (s, el = document) => el.querySelector(s);
const app = () => $("#app");

// ---------------------------------------------------------------- yardımcılar
function esc(s) { return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
function money(v, d = 2) { return Number(v || 0).toLocaleString("tr-TR", { minimumFractionDigits: d, maximumFractionDigits: d }); }
function qty(v) { return Number(v || 0).toLocaleString("tr-TR", { maximumFractionDigits: 3 }); }
function today() { return new Date().toISOString().slice(0, 10); }
function trDate(s) { return s ? s.split("-").reverse().join(".") : ""; }
function n(v) { if (v === "" || v == null) return 0; return Number(String(v).replace(/\./g, "").replace(",", ".")) || Number(v) || 0; }
const AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];

async function api(method, url, body) {
  const r = await fetch("/api/" + url, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  const j = await r.json().catch(() => ({ hata: "Sunucu yanıtı okunamadı" }));
  if (r.status === 401 && url !== "giris") { girisEkrani(); throw new Error(j.hata); }
  if (!r.ok || j.hata) { toast(j.hata || "Hata", true); throw new Error(j.hata); }
  return j;
}
const GET = u => api("GET", u), POST = (u, b) => api("POST", u, b), PUT = (u, b) => api("PUT", u, b), DEL = u => api("DELETE", u);
function qs(o) { return Object.entries(o).filter(([, v]) => v !== "" && v != null).map(([k, v]) => k + "=" + encodeURIComponent(v)).join("&"); }

function toast(msg, err) {
  const d = document.createElement("div"); d.textContent = msg; if (err) d.className = "err";
  $("#toast").appendChild(d); setTimeout(() => d.remove(), err ? 8000 : 3500);
}
function openModal(title, html) { $("#modalTitle").textContent = title; $("#modalBody").innerHTML = html; $("#modal").classList.remove("hidden"); const f = $("#modalBody input,#modalBody select"); if (f) f.focus(); }
function closeModal() { $("#modal").classList.add("hidden"); $("#modalBody").innerHTML = ""; }
document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });

function opts(list, sel, empty) {
  let h = empty !== undefined ? `<option value="">${esc(empty)}</option>` : "";
  for (const o of list) { const [v, l] = Array.isArray(o) ? o : [o, o]; h += `<option value="${esc(v)}" ${String(v) === String(sel ?? "") ? "selected" : ""}>${esc(l)}</option>`; }
  return h;
}
function field(f, val) {
  const v = val ?? f.def ?? "";
  let inp;
  if (f.t === "select") inp = `<select name="${f.k}">${opts(f.o, v, f.empty)}</select>`;
  else if (f.t === "textarea") inp = `<textarea name="${f.k}">${esc(v)}</textarea>`;
  else if (f.t === "check") inp = `<input type="checkbox" name="${f.k}" ${v == 1 || v === true ? "checked" : ""}>`;
  else inp = `<input name="${f.k}" type="${f.t || "text"}" ${f.t === "number" ? 'step="any"' : ""} value="${esc(v)}" ${f.ph ? `placeholder="${esc(f.ph)}"` : ""}>`;
  return `<div class="${f.wide ? "wide" : ""}"><label>${esc(f.l)}${f.req ? " *" : ""}</label>${inp}${f.help ? `<div class="muted">${esc(f.help)}</div>` : ""}</div>`;
}
function readForm(root) {
  const o = {};
  root.querySelectorAll("[name]").forEach(el => { o[el.name] = el.type === "checkbox" ? (el.checked ? 1 : 0) : el.value; });
  return o;
}
function formModal(title, fields, data, onSave) {
  openModal(title, `<div class="form" id="mf">${fields.map(f => field(f, data?.[f.k])).join("")}</div>
    <div class="actions"><button class="s" onclick="closeModal()">Vazgeç</button><button id="mfSave">Kaydet</button></div>`);
  $("#mfSave").onclick = async () => { try { await onSave(readForm($("#mf"))); closeModal(); } catch (e) { } };
}
function table(cols, data, opt = {}) {
  if (!data.length) return `<div class="card muted">${opt.empty || "Kayıt yok."}</div>`;
  const head = cols.map(c => `<th class="${c.r ? "r" : ""}">${esc(c.l)}</th>`).join("");
  const body = data.map((r, i) => `<tr ${opt.click ? `style="cursor:pointer" onclick="${opt.click(r)}"` : ""}>` + cols.map(c => `<td class="${c.r ? "r" : ""}">${c.f ? c.f(r, i) : esc(r[c.k])}</td>`).join("") + "</tr>").join("");
  const foot = opt.foot ? `<tfoot><tr>${cols.map(c => `<td class="${c.r ? "r" : ""}">${opt.foot[c.k] ?? ""}</td>`).join("")}</tr></tfoot>` : "";
  return `<div class="tw"><table class="t"><thead><tr>${head}</tr></thead><tbody>${body}</tbody>${foot}</table></div>`;
}
function csvExport(name, cols, data) {
  const lines = [cols.map(c => c.l).join(";")].concat(data.map(r => cols.map(c => { let v = c.csv ? c.csv(r) : r[c.k]; if (typeof v === "number") v = String(v).replace(".", ","); return '"' + String(v ?? "").replace(/"/g, '""') + '"'; }).join(";")));
  const blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name + ".csv"; a.click();
}
const badge = (s, txt) => `<span class="badge b-${esc(s)}">${esc(txt || s)}</span>`;
const DURUM_TR = { TASLAK: "Taslak", ONAYLI: "Onaylı", GONDERILDI: "Gönderildi", HATA: "Hata", IPTAL: "İptal" };
const SEBEP_TR = { ALIS: "Alış", SATIS: "Satış", URETIM: "Üretimden giriş", URETIM_SARF: "Üretime sarf", FIRE: "Fire / Kırık", IADE: "İade", SAYIM: "Sayım farkı", ACILIS: "Açılış stoğu", NUMUNE: "Numune", TRANSFER: "Depo transferi", DIGER: "Diğer" };
const SENARYO_TR = { TEMELFATURA: "e-Fatura (Temel)", TICARIFATURA: "e-Fatura (Ticari)", EARSIVFATURA: "e-Arşiv", TEMELIRSALIYE: "e-İrsaliye" };

// cache
const cache = {};
async function list(name, force) { if (force || !cache[name]) cache[name] = await GET(name + "?aktif=1"); return cache[name]; }
function invalidate(...names) { names.forEach(x => delete cache[x]); }

// ---------------------------------------------------------------- yönlendirme
const routes = [];
function route(re, fn) { routes.push([re, fn]); }
async function render() {
  const h = location.hash.slice(1) || "/";
  document.querySelectorAll("#menu nav a").forEach(a => a.classList.toggle("active", a.getAttribute("href") === "#" + h || (h.startsWith("/belge") && a.getAttribute("href").startsWith("#" + h.split("/").slice(0, 3).join("/")))));
  for (const [re, fn] of routes) { const m = h.match(re); if (m) { app().innerHTML = '<div class="muted">Yükleniyor...</div>'; try { await fn(...m.slice(1)); } catch (e) { console.error(e); app().innerHTML = `<div class="card">Hata: ${esc(e.message)}</div>`; } return; } }
  app().innerHTML = "<h1>Sayfa bulunamadı</h1>";
}
window.addEventListener("hashchange", render);

// ---------------------------------------------------------------- Gösterge paneli
route(/^\/$/, async () => {
  const d = await GET("dashboard");
  app().innerHTML = `<h1>Gösterge Paneli<span class="sp"></span><span class="muted">${trDate(META.bugun)}</span></h1>
  <div class="grid">
    <div class="stat"><div class="l">Toplam Kasa + Banka</div><div class="v">${money(d.toplam_nakit)} ₺</div></div>
    <div class="stat"><div class="l">Müşterilerden Alacak</div><div class="v pos">${money(d.alacak)} ₺</div></div>
    <div class="stat"><div class="l">Tedarikçilere Borç</div><div class="v neg">${money(d.borc)} ₺</div></div>
    <div class="stat"><div class="l">Bu Ay Satış (KDV dahil)</div><div class="v">${money(d.ay_satis)} ₺</div></div>
    <div class="stat"><div class="l">Bu Ay Para Girişi / Çıkışı</div><div class="v"><span class="pos">${money(d.ay_giris)}</span> / <span class="neg">${money(d.ay_cikis)}</span></div></div>
    <div class="stat"><div class="l">Şu An İçerideki Personel</div><div class="v">${d.icerdeki_personel}</div></div>
  </div>
  ${d.taslak || d.gonderilmemis ? `<div class="note">${d.taslak ? `${d.taslak} adet taslak belge var. ` : ""}${d.gonderilmemis ? `${d.gonderilmemis} adet onaylanmış ama GİB'e gönderilmemiş belge var.` : ""} <a href="#/belgeler/FATURA">Belgelere git</a></div>` : ""}
  <div class="grid" style="grid-template-columns:1fr 1fr">
    <div><h2>Kritik Stok (${d.kritik_sayi})</h2>${table([{ l: "Kod", k: "kod" }, { l: "Ürün", k: "ad" }, { l: "Mevcut", r: 1, f: r => qty(r.miktar) + " " + r.birim }, { l: "Kritik", r: 1, f: r => qty(r.kritik_stok) }], d.kritik_stok, { empty: "Kritik seviyede ürün yok." })}</div>
    <div><h2>Vadesi Geçen Alacaklar</h2>${table([{ l: "Fatura", k: "belge_no" }, { l: "Cari", k: "cari_unvan" }, { l: "Vade", f: r => trDate(r.vade_tarihi) }, { l: "Kalan", r: 1, f: r => money(r.kalan) }], d.vadesi_gecen, { empty: "Vadesi geçen alacak yok.", click: r => `location.hash='#/belge/${r.id}'` })}</div>
  </div>
  <h2>Kasa / Banka Bakiyeleri</h2>${table([{ l: "Hesap", k: "ad" }, { l: "Tür", k: "tur" }, { l: "Bakiye", r: 1, f: r => money(r.bakiye) + " ₺" }], d.hesaplar)}
  <h2>Son Stok Hareketleri</h2>${stokHareketTablo(d.son_stok)}`;
});

// ---------------------------------------------------------------- Ürünler
const URUN_FIELDS = () => [
  { k: "kod", l: "Ürün Kodu", req: 1 }, { k: "ad", l: "Ürün Adı", req: 1 }, { k: "kategori", l: "Kategori", ph: "Hammadde, Mamul, Yarı Mamul..." },
  { k: "birim", l: "Birim", t: "select", o: META.birimler, def: "ADET" }, { k: "alis_fiyat", l: "Alış Fiyatı (KDV hariç)", t: "number" },
  { k: "satis_fiyat", l: "Satış Fiyatı (KDV hariç)", t: "number" }, { k: "kdv_orani", l: "KDV %", t: "select", o: ["20", "10", "1", "0"], def: "20" },
  { k: "kritik_stok", l: "Kritik Stok Seviyesi", t: "number" }, { k: "barkod", l: "Barkod" }, { k: "aktif", l: "Aktif", t: "check", def: 1 },
  { k: "aciklama", l: "Açıklama", t: "textarea", wide: 1 }];
route(/^\/urunler$/, async () => {
  const data = await GET("urunler");
  const cols = [{ l: "Kod", k: "kod" }, { l: "Ürün Adı", k: "ad" }, { l: "Kategori", k: "kategori" }, { l: "Birim", k: "birim" },
  { l: "Alış", r: 1, f: r => money(r.alis_fiyat) }, { l: "Satış", r: 1, f: r => money(r.satis_fiyat) }, { l: "KDV", r: 1, f: r => "%" + r.kdv_orani },
  { l: "Kritik", r: 1, f: r => qty(r.kritik_stok) }, { l: "", f: r => r.aktif ? "" : badge("IPTAL", "Pasif") },
  { l: "", f: r => `<button class="sm s" onclick="event.stopPropagation();urunForm(${r.id})">Düzenle</button> <button class="sm d" onclick="event.stopPropagation();silKayit('urunler',${r.id})">Sil</button>` }];
  app().innerHTML = `<h1>Ürün Kartları<span class="sp"></span><input id="ara" placeholder="Ara..." style="width:220px"><button onclick="urunForm()">+ Yeni Ürün</button></h1><div id="lst">${table(cols, data)}</div>`;
  $("#ara").oninput = e => { const q = e.target.value.toLocaleLowerCase("tr"); $("#lst").innerHTML = table(cols, data.filter(r => (r.kod + " " + r.ad + " " + r.kategori).toLocaleLowerCase("tr").includes(q))); };
});
async function urunForm(id) {
  const d = id ? await GET("urunler/" + id) : {};
  formModal(id ? "Ürün Düzenle" : "Yeni Ürün", URUN_FIELDS(), d, async f => { id ? await PUT("urunler/" + id, f) : await POST("urunler", f); invalidate("urunler"); toast("Kaydedildi"); render(); });
}
async function silKayit(t, id) {
  if (!confirm("Silinsin mi?")) return;
  const r = await DEL(`${t}/${id}`); toast(r.mesaj || "Silindi"); invalidate(t); render();
}

// ---------------------------------------------------------------- Depolar
route(/^\/depolar$/, async () => {
  const data = await GET("depolar");
  app().innerHTML = `<h1>Depolar<span class="sp"></span><button onclick="depoForm()">+ Yeni Depo</button></h1>` + table([{ l: "Depo", k: "ad" }, { l: "Açıklama", k: "aciklama" }, { l: "", f: r => r.aktif ? "" : badge("IPTAL", "Pasif") },
  { l: "", f: r => `<button class="sm s" onclick="depoForm(${r.id})">Düzenle</button> <button class="sm d" onclick="silKayit('depolar',${r.id})">Sil</button>` }], data);
});
async function depoForm(id) {
  const d = id ? await GET("depolar/" + id) : {};
  formModal("Depo", [{ k: "ad", l: "Depo Adı", req: 1 }, { k: "aciklama", l: "Açıklama" }, { k: "aktif", l: "Aktif", t: "check", def: 1 }], d,
    async f => { id ? await PUT("depolar/" + id, f) : await POST("depolar", f); invalidate("depolar"); render(); });
}

// ---------------------------------------------------------------- Stok durumu
route(/^\/stok$/, async () => {
  const depolar = await list("depolar");
  app().innerHTML = `<h1>Stok Durumu<span class="sp"></span><button class="s" id="csv">Excel'e Aktar</button><button class="s" onclick="sayimForm()">Sayım Gir</button><button class="s" onclick="transferForm()">Depo Transferi</button></h1>
  <div class="filters"><div><label>Depo</label><select id="fdepo">${opts(depolar.map(d => [d.id, d.ad]), "", "Tüm depolar")}</select></div>
  <div><label>Ara</label><input id="fq"></div><div><label><input type="checkbox" id="fkritik"> Sadece kritik</label></div></div><div id="lst"></div>`;
  const cols = [{ l: "Kod", k: "kod" }, { l: "Ürün", k: "ad" }, { l: "Kategori", k: "kategori" }, { l: "Giriş", r: 1, f: r => qty(r.giris), csv: r => r.giris },
  { l: "Çıkış", r: 1, f: r => qty(r.cikis), csv: r => r.cikis }, { l: "Mevcut", r: 1, f: r => `<b class="${r.kritik ? "neg" : ""}">${qty(r.miktar)}</b> ${r.birim}`, csv: r => r.miktar },
  { l: "Birim", k: "birim" }, { l: "Depolar", f: r => r.depolar.map(d => `${esc(d.ad)}: ${qty(d.miktar)}`).join("<br>"), csv: r => r.depolar.map(d => d.ad + ": " + d.miktar).join(", ") },
  { l: "Ort. Maliyet", r: 1, f: r => money(r.ort_maliyet), csv: r => r.ort_maliyet }, { l: "Stok Değeri", r: 1, f: r => money(r.deger), csv: r => r.deger },
  { l: "", f: r => `<a href="#/stok-hareket?urun_id=${r.id}">Hareketler</a>`, csv: () => "" }];
  let data = [];
  const load = async () => {
    data = await GET("stok/durum?" + qs({ depo_id: $("#fdepo").value, q: $("#fq").value, kritik: $("#fkritik").checked ? 1 : "" }));
    $("#lst").innerHTML = table(cols, data, { foot: { ad: data.length + " ürün", deger: money(data.reduce((a, r) => a + r.deger, 0)) } });
  };
  $("#fdepo").onchange = load; $("#fkritik").onchange = load; $("#fq").oninput = load;
  $("#csv").onclick = () => csvExport("stok_durumu_" + today(), cols.slice(0, -1), data);
  await load();
});

// ---------------------------------------------------------------- Stok hareketleri
function stokHareketTablo(data, silinebilir) {
  return table([{ l: "Tarih", f: r => trDate(r.tarih) }, { l: "Yön", f: r => badge(r.yon, r.yon === "GIRIS" ? "Giriş" : "Çıkış") }, { l: "Sebep", f: r => SEBEP_TR[r.sebep] || r.sebep },
  { l: "Ürün", f: r => `${esc(r.urun_kod)} - ${esc(r.urun_ad)}` }, { l: "Depo", k: "depo_ad" }, { l: "Miktar", r: 1, f: r => qty(r.miktar) + " " + r.birim },
  { l: "Birim Fiyat", r: 1, f: r => r.birim_fiyat ? money(r.birim_fiyat) : "" }, { l: "Cari / Belge", f: r => esc(r.cari_unvan || "") + (r.belge_no ? `<br><a href="#/belge/${r.belge_id}">${esc(r.belge_no)}</a>` : "") },
  { l: "Açıklama", k: "aciklama" }, ...(silinebilir ? [{ l: "", f: r => r.belge_id ? "" : `<button class="sm d" onclick="stokSil(${r.id})">Sil</button>` }] : [])], data, { empty: "Hareket yok." });
}
async function stokSil(id) { if (!confirm("Hareket silinsin mi?")) return; await DEL("stok/hareketler/" + id); toast("Silindi"); render(); }
route(/^\/stok-hareket(?:\?(.*))?$/, async (q) => {
  const params = Object.fromEntries(new URLSearchParams(q || ""));
  const [urunler, depolar] = await Promise.all([list("urunler"), list("depolar")]);
  app().innerHTML = `<h1>Stok Giriş / Çıkış<span class="sp"></span><button class="g" onclick="stokForm('GIRIS')">+ Stok Girişi</button><button class="d" onclick="stokForm('CIKIS')">− Stok Çıkışı</button><button class="s" onclick="transferForm()">Depo Transferi</button></h1>
  <div class="note">Fatura ve irsaliyeler onaylandığında stok otomatik düşer/artar. Buradan üretim, fire, sayım, açılış stoğu gibi belgesiz hareketleri girebilirsiniz.</div>
  <div class="filters"><div><label>Ürün</label><select id="furun">${opts(urunler.map(u => [u.id, u.kod + " - " + u.ad]), params.urun_id, "Tümü")}</select></div>
  <div><label>Depo</label><select id="fdepo">${opts(depolar.map(d => [d.id, d.ad]), "", "Tümü")}</select></div>
  <div><label>Yön</label><select id="fyon">${opts([["GIRIS", "Giriş"], ["CIKIS", "Çıkış"]], "", "Tümü")}</select></div>
  <div><label>Başlangıç</label><input type="date" id="fbas"></div><div><label>Bitiş</label><input type="date" id="fbit"></div>
  <div><button class="s" id="csv">Excel'e Aktar</button></div></div><div id="lst"></div>`;
  let data = [];
  const load = async () => { data = await GET("stok/hareketler?" + qs({ urun_id: $("#furun").value, depo_id: $("#fdepo").value, yon: $("#fyon").value, bas: $("#fbas").value, bit: $("#fbit").value })); $("#lst").innerHTML = stokHareketTablo(data, true); };
  ["#furun", "#fdepo", "#fyon", "#fbas", "#fbit"].forEach(s => $(s).onchange = load);
  $("#csv").onclick = () => csvExport("stok_hareketleri", [{ l: "Tarih", k: "tarih" }, { l: "Yön", k: "yon" }, { l: "Sebep", k: "sebep" }, { l: "Kod", k: "urun_kod" }, { l: "Ürün", k: "urun_ad" }, { l: "Depo", k: "depo_ad" }, { l: "Miktar", k: "miktar" }, { l: "Birim", k: "birim" }, { l: "Birim Fiyat", k: "birim_fiyat" }, { l: "Cari", k: "cari_unvan" }, { l: "Belge", k: "belge_no" }, { l: "Açıklama", k: "aciklama" }], data);
  await load();
});
async function stokForm(yon) {
  const [urunler, depolar, cariler] = await Promise.all([list("urunler"), list("depolar"), list("cariler")]);
  const uo = urunler.map(u => [u.id, `${u.kod} - ${u.ad} (${u.birim})`]);
  const line = () => `<tr><td><select name="urun_id">${opts(uo, "", "Ürün seçin")}</select></td><td><input name="miktar" type="number" step="any"></td><td><input name="birim_fiyat" type="number" step="any"></td><td><button class="sm s" onclick="this.closest('tr').remove()">×</button></td></tr>`;
  openModal(yon === "GIRIS" ? "Stok Girişi" : "Stok Çıkışı", `<div class="form" id="sh">
    ${field({ k: "tarih", l: "Tarih", t: "date", def: today() })}
    ${field({ k: "depo_id", l: "Depo", t: "select", o: depolar.map(d => [d.id, d.ad]) })}
    ${field({ k: "sebep", l: "Sebep", t: "select", o: META.stok_sebepleri[yon].map(s => [s, SEBEP_TR[s]]) })}
    ${field({ k: "cari_id", l: "Cari (isteğe bağlı)", t: "select", o: cariler.map(c => [c.id, c.unvan]), empty: "-" })}
    ${field({ k: "aciklama", l: "Açıklama", wide: 1 })}</div>
    <table class="t lines" style="margin-top:12px"><thead><tr><th>Ürün</th><th style="width:120px">Miktar</th><th style="width:130px">Birim Fiyat</th><th></th></tr></thead><tbody id="shl">${line()}${line()}${line()}</tbody></table>
    <button class="sm s" id="addl" style="margin-top:6px">+ Satır</button>
    <div class="actions"><button class="s" onclick="closeModal()">Vazgeç</button><button id="shs" class="${yon === "GIRIS" ? "g" : "d"}">Kaydet</button></div>`);
  $("#addl").onclick = () => $("#shl").insertAdjacentHTML("beforeend", line());
  $("#shl").addEventListener("change", e => { if (e.target.name === "urun_id") { const u = urunler.find(x => x.id == e.target.value); const fp = e.target.closest("tr").querySelector("[name=birim_fiyat]"); if (u && !fp.value) fp.value = yon === "GIRIS" ? u.alis_fiyat : u.satis_fiyat; } });
  $("#shs").onclick = async () => {
    const d = readForm($("#sh")); d.yon = yon;
    d.kalemler = [...$("#shl").querySelectorAll("tr")].map(tr => readForm(tr)).filter(k => k.urun_id && n(k.miktar) > 0);
    await POST("stok/hareketler", d); closeModal(); toast("Stok hareketi kaydedildi"); render();
  };
}
async function transferForm() {
  const [urunler, depolar] = await Promise.all([list("urunler"), list("depolar")]);
  const dop = depolar.map(d => [d.id, d.ad]);
  formModal("Depolar Arası Transfer", [{ k: "tarih", l: "Tarih", t: "date", def: today() }, { k: "urun_id", l: "Ürün", t: "select", o: urunler.map(u => [u.id, u.kod + " - " + u.ad]) },
  { k: "kaynak_depo_id", l: "Çıkan Depo", t: "select", o: dop }, { k: "hedef_depo_id", l: "Giren Depo", t: "select", o: dop }, { k: "miktar", l: "Miktar", t: "number" }, { k: "aciklama", l: "Açıklama" }], {},
    async f => { await POST("stok/transfer", f); toast("Transfer yapıldı"); render(); });
}
async function sayimForm() {
  const depolar = await list("depolar");
  openModal("Stok Sayımı", `<div class="form"><div><label>Depo</label><select id="sdepo">${opts(depolar.map(d => [d.id, d.ad]))}</select></div><div><label>Tarih</label><input type="date" id="star" value="${today()}"></div></div>
  <p class="muted">Sadece saydığınız ürünlerin "Sayılan" alanını doldurun. Program farkı otomatik giriş/çıkış olarak kaydeder.</p><div id="sl"></div>
  <div class="actions"><button class="s" onclick="closeModal()">Vazgeç</button><button id="ss">Sayımı Kaydet</button></div>`);
  const load = async () => {
    const d = await GET("stok/durum?depo_id=" + $("#sdepo").value);
    $("#sl").innerHTML = `<table class="t lines"><thead><tr><th>Kod</th><th>Ürün</th><th class="r">Sistemde</th><th style="width:130px">Sayılan</th></tr></thead><tbody>${d.map(r => `<tr data-id="${r.id}"><td>${esc(r.kod)}</td><td>${esc(r.ad)}</td><td class="r">${qty(r.miktar)} ${r.birim}</td><td><input type="number" step="any"></td></tr>`).join("")}</tbody></table>`;
  };
  $("#sdepo").onchange = load; await load();
  $("#ss").onclick = async () => {
    const kalemler = [...$("#sl").querySelectorAll("tr[data-id]")].map(tr => ({ urun_id: tr.dataset.id, sayilan: tr.querySelector("input").value })).filter(k => k.sayilan !== "");
    const r = await POST("stok/sayim", { depo_id: $("#sdepo").value, tarih: $("#star").value, kalemler }); closeModal(); toast(r.duzeltilen + " üründe fark kaydedildi"); render();
  };
}

// ---------------------------------------------------------------- Cariler
const CARI_FIELDS = [
  { k: "unvan", l: "Ünvan / Ad Soyad", req: 1, wide: 1 }, { k: "tip", l: "Tip", t: "select", o: [["MUSTERI", "Müşteri"], ["TEDARIKCI", "Tedarikçi"], ["HER_IKISI", "Müşteri + Tedarikçi"]] },
  { k: "vkn_tckn", l: "VKN (10) / TCKN (11)" }, { k: "vergi_dairesi", l: "Vergi Dairesi" }, { k: "telefon", l: "Telefon" }, { k: "eposta", l: "E-posta" },
  { k: "adres", l: "Adres", wide: 1 }, { k: "ilce", l: "İlçe" }, { k: "il", l: "İl" }, { k: "posta_kodu", l: "Posta Kodu" }, { k: "ulke", l: "Ülke", def: "Türkiye" },
  { k: "efatura_mukellefi", l: "e-Fatura mükellefi", t: "check" }, { k: "posta_kutusu", l: "e-Fatura Posta Kutusu (etiket)", ph: "urn:mail:defaultpk@..." },
  { k: "acilis_bakiye", l: "Açılış Bakiyesi", t: "number", help: "+ müşteri bize borçlu, − biz ona borçluyuz" }, { k: "aktif", l: "Aktif", t: "check", def: 1 },
  { k: "aciklama", l: "Not", t: "textarea", wide: 1 }];
route(/^\/cariler$/, async () => {
  const data = await GET("cari/bakiyeler");
  const cols = [{ l: "Ünvan", k: "unvan" }, { l: "Tip", f: r => ({ MUSTERI: "Müşteri", TEDARIKCI: "Tedarikçi", HER_IKISI: "Her ikisi" })[r.tip] }, { l: "VKN/TCKN", k: "vkn_tckn" }, { l: "Telefon", k: "telefon" },
  { l: "Bakiye", r: 1, f: r => `<span class="${r.bakiye > 0 ? "pos" : r.bakiye < 0 ? "neg" : ""}">${money(Math.abs(r.bakiye))} ${r.bakiye > 0 ? "(A)" : r.bakiye < 0 ? "(B)" : ""}</span>` },
  { l: "", f: r => `<button class="sm s" onclick="event.stopPropagation();cariForm(${r.id})">Düzenle</button>` }];
  app().innerHTML = `<h1>Cariler<span class="sp"></span><input id="ara" placeholder="Ara..." style="width:220px"><button onclick="cariForm()">+ Yeni Cari</button></h1>
  <p class="muted">(A) = Alacağımız var, (B) = Borcumuz var. Satıra tıklayarak cari ekstresini görün.</p><div id="lst"></div>`;
  const show = d => $("#lst").innerHTML = table(cols, d, { click: r => `location.hash='#/cari/${r.id}'`, foot: { unvan: d.length + " cari", bakiye: money(d.reduce((a, r) => a + r.bakiye, 0)) } });
  show(data);
  $("#ara").oninput = e => { const q = e.target.value.toLocaleLowerCase("tr"); show(data.filter(r => (r.unvan + " " + r.vkn_tckn).toLocaleLowerCase("tr").includes(q))); };
});
async function cariForm(id) {
  const d = id ? await GET("cariler/" + id) : {};
  formModal(id ? "Cari Düzenle" : "Yeni Cari", CARI_FIELDS, d, async f => { id ? await PUT("cariler/" + id, f) : await POST("cariler", f); invalidate("cariler"); toast("Kaydedildi"); render(); });
}
route(/^\/cari\/(\d+)$/, async id => {
  const d = await GET(`cari/${id}/ekstre`);
  app().innerHTML = `<h1>${esc(d.cari.unvan)}<span class="sp"></span><button class="g" onclick="kasaForm('GIRIS',{cari_id:${id},kategori:'Satış Tahsilatı'})">Tahsilat Al</button><button class="d" onclick="kasaForm('CIKIS',{cari_id:${id},kategori:'Tedarikçi Ödemesi'})">Ödeme Yap</button><button class="s" onclick="cariForm(${id})">Düzenle</button><button class="s" onclick="print()">Yazdır</button></h1>
  <div class="card">VKN/TCKN: ${esc(d.cari.vkn_tckn)} · V.D.: ${esc(d.cari.vergi_dairesi)} · Tel: ${esc(d.cari.telefon)} · ${esc(d.cari.adres)} ${esc(d.cari.ilce)}/${esc(d.cari.il)}<br>
  <b>Bakiye: <span class="${d.bakiye >= 0 ? "pos" : "neg"}">${money(Math.abs(d.bakiye))} ₺ ${d.bakiye > 0 ? "(Bize borçlu)" : d.bakiye < 0 ? "(Biz borçluyuz)" : ""}</span></b></div>
  <h2>Cari Ekstre</h2>` + table([{ l: "Tarih", f: r => trDate(r.tarih) }, { l: "İşlem", f: r => r.belge_id ? `<a href="#/belge/${r.belge_id}">${esc(r.islem)}</a>` : esc(r.islem) }, { l: "Belge No", k: "belge_no" }, { l: "Açıklama", k: "aciklama" },
  { l: "Borç", r: 1, f: r => r.borc ? money(r.borc) : "" }, { l: "Alacak", r: 1, f: r => r.alacak ? money(r.alacak) : "" }, { l: "Bakiye", r: 1, f: r => money(r.bakiye) }], d.hareketler);
});

// ---------------------------------------------------------------- Belgeler (Fatura / İrsaliye)
route(/^\/belgeler\/(FATURA|IRSALIYE)$/, async tur => {
  const ad = tur === "FATURA" ? "Faturalar" : "İrsaliyeler";
  app().innerHTML = `<h1>${ad}<span class="sp"></span><button onclick="location.hash='#/belge-yeni/${tur}/SATIS'">+ Satış ${tur === "FATURA" ? "Faturası" : "İrsaliyesi"}</button><button class="s" onclick="location.hash='#/belge-yeni/${tur}/ALIS'">+ Alış ${tur === "FATURA" ? "Faturası" : "İrsaliyesi"} Gir</button></h1>
  <div class="tabs" id="tabs"><button data-y="" class="on">Tümü</button><button data-y="SATIS">Satış (Giden)</button><button data-y="ALIS">Alış (Gelen)</button></div>
  <div class="filters"><div><label>Durum</label><select id="fdurum">${opts(Object.entries(DURUM_TR), "", "Tümü")}</select></div><div><label>Başlangıç</label><input type="date" id="fbas"></div><div><label>Bitiş</label><input type="date" id="fbit"></div><div><label>Ara</label><input id="fq" placeholder="Belge no / cari"></div><div><button class="s" id="csv">Excel'e Aktar</button></div></div><div id="lst"></div>`;
  let yon = "", data = [];
  const cols = [{ l: "Tarih", f: r => trDate(r.tarih), csv: r => r.tarih }, { l: "Belge No", f: r => esc(r.belge_no || "—"), csv: r => r.belge_no }, { l: "Yön", f: r => r.yon === "SATIS" ? "Satış" : "Alış", csv: r => r.yon },
  { l: "Cari", k: "cari_unvan" }, ...(tur === "FATURA" ? [{ l: "Senaryo", f: r => (SENARYO_TR[r.senaryo] || r.senaryo) + (r.tip === "IADE" ? " / İade" : ""), csv: r => r.senaryo }, { l: "KDV", r: 1, f: r => money(r.kdv_toplam), csv: r => r.kdv_toplam }, { l: "Toplam", r: 1, f: r => money(r.genel_toplam), csv: r => r.genel_toplam }, { l: "Ödenen", r: 1, f: r => money(r.odenen), csv: r => r.odenen }]
    : [{ l: "Faturalandı", f: r => r.fatura_sayisi ? "✓" : "", csv: r => r.fatura_sayisi ? "Evet" : "" }]),
  { l: "Durum", f: r => badge(r.durum, DURUM_TR[r.durum]), csv: r => r.durum }];
  const load = async () => {
    data = await GET("belgeler?" + qs({ tur, yon, durum: $("#fdurum").value, bas: $("#fbas").value, bit: $("#fbit").value, q: $("#fq").value }));
    const ok = data.filter(r => r.durum !== "IPTAL");
    $("#lst").innerHTML = table(cols, data, { click: r => `location.hash='#/belge/${r.id}'`, foot: tur === "FATURA" ? { cari_unvan: data.length + " belge", genel_toplam: money(ok.reduce((a, r) => a + r.genel_toplam, 0)), kdv_toplam: money(ok.reduce((a, r) => a + r.kdv_toplam, 0)) } : null });
  };
  $("#tabs").onclick = e => { if (e.target.dataset.y === undefined) return; yon = e.target.dataset.y; $("#tabs").querySelectorAll("button").forEach(b => b.classList.toggle("on", b === e.target)); load(); };
  ["#fdurum", "#fbas", "#fbit"].forEach(s => $(s).onchange = load); $("#fq").oninput = load;
  $("#csv").onclick = () => csvExport(tur.toLowerCase(), cols, data);
  await load();
});

route(/^\/belge-yeni\/(FATURA|IRSALIYE)\/(SATIS|ALIS)$/, (tur, yon) => belgeEditor({ tur, yon, tarih: today(), saat: new Date().toTimeString().slice(0, 8), senaryo: tur === "FATURA" ? "TEMELFATURA" : "TEMELIRSALIYE", tip: tur === "FATURA" ? "SATIS" : "SEVK", kalemler: [] }));
route(/^\/belge-duzenle\/(\d+)$/, async id => belgeEditor(await GET("belgeler/" + id)));

async function belgeEditor(b) {
  const [urunler, depolar] = await Promise.all([list("urunler", true), list("depolar")]);
  const cariler = await GET("cariler?aktif=1");
  const fat = b.tur === "FATURA";
  const baslik = (b.id ? "Düzenle: " : "Yeni ") + (b.yon === "SATIS" ? "Satış " : "Alış ") + (fat ? "Faturası" : "İrsaliyesi");
  const uo = urunler.map(u => [u.id, `${u.kod} - ${u.ad}`]);
  const line = (k = {}) => `<tr>
    <td><select name="urun_id">${opts(uo, k.urun_id, "— Hizmet / serbest —")}</select></td>
    <td><input name="aciklama" value="${esc(k.aciklama || "")}"></td>
    <td><input name="miktar" type="number" step="any" value="${k.miktar ?? 1}"></td>
    <td><select name="birim">${opts(META.birimler, k.birim || "ADET")}</select></td>
    ${fat || true ? `<td><input name="birim_fiyat" type="number" step="any" value="${k.birim_fiyat ?? ""}"></td>` : ""}
    ${fat ? `<td><input name="iskonto_orani" type="number" step="any" value="${k.iskonto_orani ?? 0}"></td><td><select name="kdv_orani">${opts(["20", "10", "1", "0"], String(k.kdv_orani ?? 20))}</select></td>` : ""}
    <td class="r" data-t>0,00</td><td><button class="sm s" onclick="this.closest('tr').remove();belgeTopla()">×</button></td></tr>`;
  app().innerHTML = `<h1>${baslik}</h1>
  ${b.yon === "ALIS" ? `<div class="note">Tedarikçiden gelen ${fat ? "faturayı" : "irsaliyeyi"} buraya işleyin. Onayladığınızda stoğa giriş yapılır${fat ? " ve tedarikçiye borç yazılır" : ""}.</div>` : ""}
  <div class="card"><div class="form" id="bf">
    ${field({ k: "cari_id", l: b.yon === "SATIS" ? "Müşteri" : "Tedarikçi", t: "select", o: cariler.map(c => [c.id, c.unvan + (c.vkn_tckn ? " (" + c.vkn_tckn + ")" : "")]), empty: "Seçiniz", req: 1 }, b.cari_id)}
    ${field({ k: "tarih", l: "Tarih", t: "date", req: 1 }, b.tarih)}
    ${field({ k: "saat", l: "Saat", ph: "12:00:00" }, b.saat)}
    ${field({ k: "depo_id", l: "Depo", t: "select", o: depolar.map(d => [d.id, d.ad]) }, b.depo_id)}
    ${b.yon === "ALIS" ? field({ k: "belge_no", l: "Tedarikçi Belge No", req: 1 }, b.belge_no) : ""}
    ${fat ? field({ k: "senaryo", l: "Senaryo", t: "select", o: [["TEMELFATURA", "e-Fatura (Temel)"], ["TICARIFATURA", "e-Fatura (Ticari)"], ["EARSIVFATURA", "e-Arşiv Fatura"]] }, b.senaryo) : ""}
    ${fat ? field({ k: "tip", l: "Fatura Tipi", t: "select", o: [["SATIS", "Satış"], ["IADE", "İade"]] }, b.tip) : ""}
    ${fat ? field({ k: "vade_tarihi", l: "Vade Tarihi", t: "date" }, b.vade_tarihi) : ""}
    ${!fat ? field({ k: "sevk_tarihi", l: "Sevk Tarihi", t: "date" }, b.sevk_tarihi || b.tarih) : ""}
    ${!fat ? field({ k: "plaka", l: "Araç Plakası" }, b.plaka) + field({ k: "dorse_plaka", l: "Dorse Plakası" }, b.dorse_plaka) + field({ k: "sofor_ad", l: "Şoför Adı" }, b.sofor_ad) + field({ k: "sofor_soyad", l: "Şoför Soyadı" }, b.sofor_soyad) + field({ k: "sofor_tckn", l: "Şoför TCKN" }, b.sofor_tckn) + field({ k: "teslim_adresi", l: "Teslim Adresi (boşsa cari adresi)", wide: 1 }, b.teslim_adresi) : ""}
    ${field({ k: "aciklama", l: "Açıklama / Not", t: "textarea", wide: 1 }, b.aciklama)}
  </div></div>
  <div class="tw"><table class="t lines"><thead><tr><th style="width:24%">Ürün</th><th>Açıklama</th><th style="width:90px">Miktar</th><th style="width:90px">Birim</th><th style="width:110px">Birim Fiyat</th>${fat ? '<th style="width:70px">İsk.%</th><th style="width:70px">KDV%</th>' : ""}<th class="r" style="width:110px">Tutar</th><th></th></tr></thead>
  <tbody id="bl">${(b.kalemler.length ? b.kalemler : [{}, {}]).map(line).join("")}</tbody></table></div>
  <button class="sm s" id="addl" style="margin-top:6px">+ Satır Ekle</button>
  <div class="card" style="width:320px;margin:12px 0 0 auto" id="tops"></div>
  <div class="actions"><button class="s" onclick="history.back()">Vazgeç</button><button id="save">Taslak Kaydet</button><button class="g" id="saveOk">Kaydet ve Onayla</button></div>`;
  window._lineTpl = line; window._fat = fat;
  $("#addl").onclick = () => { $("#bl").insertAdjacentHTML("beforeend", line()); };
  $("#bl").addEventListener("input", belgeTopla);
  $("#bl").addEventListener("change", e => {
    if (e.target.name === "urun_id") {
      const u = urunler.find(x => x.id == e.target.value), tr = e.target.closest("tr");
      if (u) { tr.querySelector("[name=aciklama]").value = u.ad; tr.querySelector("[name=birim]").value = u.birim; tr.querySelector("[name=birim_fiyat]").value = b.yon === "SATIS" ? u.satis_fiyat : u.alis_fiyat; const kd = tr.querySelector("[name=kdv_orani]"); if (kd) kd.value = String(u.kdv_orani); }
    }
    belgeTopla();
  });
  belgeTopla();
  const save = async onay => {
    const d = Object.assign({}, { tur: b.tur, yon: b.yon, kaynak_irsaliye_id: b.kaynak_irsaliye_id }, readForm($("#bf")));
    d.kalemler = [...$("#bl").querySelectorAll("tr")].map(tr => readForm(tr)).filter(k => k.urun_id || k.aciklama);
    const r = b.id ? await PUT("belgeler/" + b.id, d) : await POST("belgeler", d);
    if (onay) { await POST(`belgeler/${r.id}/onayla`); toast("Belge onaylandı"); } else toast("Taslak kaydedildi");
    location.hash = "#/belge/" + r.id;
  };
  $("#save").onclick = () => save(false); $("#saveOk").onclick = () => save(true);
}
function belgeTopla() {
  let ara = 0, isk = 0, kdv = 0; const fat = window._fat;
  $("#bl").querySelectorAll("tr").forEach(tr => {
    const m = n(tr.querySelector("[name=miktar]").value), f = n(tr.querySelector("[name=birim_fiyat]")?.value);
    const io = fat ? n(tr.querySelector("[name=iskonto_orani]").value) : 0, ko = fat ? n(tr.querySelector("[name=kdv_orani]").value) : 0;
    const brut = m * f, it = brut * io / 100, t = brut - it; ara += brut; isk += it; kdv += t * ko / 100;
    tr.querySelector("[data-t]").textContent = money(t);
  });
  $("#tops").innerHTML = `<table style="width:100%"><tr><td>Ara Toplam</td><td class="r">${money(ara)}</td></tr>${fat ? `<tr><td>İskonto</td><td class="r">${money(isk)}</td></tr><tr><td>KDV</td><td class="r">${money(kdv)}</td></tr>` : ""}<tr><td><b>Genel Toplam</b></td><td class="r"><b>${money(ara - isk + kdv)} ₺</b></td></tr></table>`;
}

route(/^\/belge\/(\d+)$/, async id => {
  const b = await GET("belgeler/" + id);
  const fat = b.tur === "FATURA";
  const ad = (b.yon === "SATIS" ? "Satış " : "Alış ") + (fat ? (b.tip === "IADE" ? "İade Faturası" : "Faturası") : "İrsaliyesi");
  const kalan = b.genel_toplam - b.odenen;
  const btn = [];
  if (b.durum === "TASLAK") btn.push(`<button class="s" onclick="location.hash='#/belge-duzenle/${id}'">Düzenle</button>`, `<button class="g" onclick="belgeIslem(${id},'onayla')">Onayla</button>`);
  if (b.yon === "SATIS" && ["ONAYLI", "HATA"].includes(b.durum)) btn.push(`<button class="o" onclick="belgeIslem(${id},'gonder')">GİB'e Gönder (${esc(META.entegratorler[META.entegrator] || "")})</button>`);
  if (b.belge_no && b.durum !== "TASLAK") btn.push(`<a class="btn s" href="/api/belgeler/${id}/xml">XML İndir</a>`);
  if (b.yon === "SATIS" && ["ONAYLI", "HATA"].includes(b.durum)) btn.push(`<button class="s" onclick="belgeIslem(${id},'gonderildi')">Elle Yüklendi Olarak İşaretle</button>`);
  btn.push(`<a class="btn s" target="_blank" href="/yazdir/belge/${id}">Yazdır</a>`);
  if (!fat && ["ONAYLI", "GONDERILDI"].includes(b.durum) && !b.faturalar.some(f => f.durum !== "IPTAL")) btn.push(`<button onclick="faturala(${id})">Faturaya Dönüştür</button>`);
  if (fat && ["ONAYLI", "GONDERILDI"].includes(b.durum) && kalan > 0.009) btn.push(b.yon === "SATIS" ? `<button class="g" onclick="kasaForm('GIRIS',{belge_id:${id},cari_id:${b.cari_id},tutar:${kalan.toFixed(2)},kategori:'Satış Tahsilatı',belge_no:'${esc(b.belge_no)}'})">Tahsilat Ekle</button>` : `<button class="d" onclick="kasaForm('CIKIS',{belge_id:${id},cari_id:${b.cari_id},tutar:${kalan.toFixed(2)},kategori:'Tedarikçi Ödemesi',belge_no:'${esc(b.belge_no)}'})">Ödeme Ekle</button>`);
  if (b.durum !== "IPTAL") btn.push(`<button class="d" onclick="belgeIslem(${id},'iptal')">${b.durum === "TASLAK" ? "Sil" : "İptal Et"}</button>`);
  app().innerHTML = `<h1>${ad} ${esc(b.belge_no || "(numara onayda verilir)")} ${badge(b.durum, DURUM_TR[b.durum])}</h1>
  <div class="actions" style="justify-content:flex-start;margin:0 0 14px">${btn.join("")}</div>
  ${b.gonderim_mesaji ? `<div class="note">${esc(b.gonderim_mesaji)}</div>` : ""}
  <div class="grid">
    <div class="card"><div class="muted">${b.yon === "SATIS" ? "Müşteri" : "Tedarikçi"}</div><a href="#/cari/${b.cari_id}"><b>${esc(b.cari_unvan)}</b></a></div>
    <div class="card"><div class="muted">Tarih / Depo</div>${trDate(b.tarih)} ${esc(b.saat)} · ${esc(b.depo_ad || "")}</div>
    <div class="card"><div class="muted">Senaryo / ETTN</div>${esc(SENARYO_TR[b.senaryo] || b.senaryo)}<br><span class="muted">${esc(b.uuid)}</span></div>
    ${fat ? `<div class="card"><div class="muted">Toplam / Kalan</div><b>${money(b.genel_toplam)} ₺</b> · Kalan: <b class="${kalan > 0.009 ? "neg" : "pos"}">${money(kalan)}</b>${b.vade_tarihi ? "<br>Vade: " + trDate(b.vade_tarihi) : ""}</div>` : `<div class="card"><div class="muted">Sevk</div>${esc(b.plaka)} ${esc(b.sofor_ad)} ${esc(b.sofor_soyad)}</div>`}
  </div>
  ${b.kaynak_irsaliye ? `<p>İrsaliye: <a href="#/belge/${b.kaynak_irsaliye.id}">${esc(b.kaynak_irsaliye.belge_no)}</a></p>` : ""}
  ${b.faturalar.length ? `<p>Faturası: ${b.faturalar.map(f => `<a href="#/belge/${f.id}">${esc(f.belge_no || "Taslak")}</a> (${DURUM_TR[f.durum]})`).join(", ")}</p>` : ""}
  ${table([{ l: "#", f: (r, i) => i + 1 }, { l: "Kod", k: "urun_kod" }, { l: "Açıklama", k: "aciklama" }, { l: "Miktar", r: 1, f: r => qty(r.miktar) + " " + r.birim }, { l: "Birim Fiyat", r: 1, f: r => money(r.birim_fiyat, 4) },
    ...(fat ? [{ l: "İsk.", r: 1, f: r => r.iskonto_orani ? "%" + r.iskonto_orani : "" }, { l: "KDV", r: 1, f: r => "%" + r.kdv_orani }] : []), { l: "Tutar", r: 1, f: r => money(r.tutar) }], b.kalemler)}
  ${fat ? `<div class="card" style="width:320px;margin:12px 0 0 auto"><table style="width:100%"><tr><td>Ara Toplam</td><td class="r">${money(b.ara_toplam)}</td></tr><tr><td>İskonto</td><td class="r">${money(b.iskonto_toplam)}</td></tr><tr><td>KDV</td><td class="r">${money(b.kdv_toplam)}</td></tr><tr><td><b>Genel Toplam</b></td><td class="r"><b>${money(b.genel_toplam)} ₺</b></td></tr></table></div>` : ""}
  ${b.aciklama ? `<div class="card">${esc(b.aciklama)}</div>` : ""}
  ${b.tahsilatlar.length ? "<h2>Tahsilat / Ödemeler</h2>" + table([{ l: "Tarih", f: r => trDate(r.tarih) }, { l: "Hesap", k: "hesap_ad" }, { l: "Tutar", r: 1, f: r => money(r.tutar) }, { l: "Açıklama", k: "aciklama" }, { l: "", f: r => `<button class="sm d" onclick="kasaSil(${r.id})">Sil</button>` }], b.tahsilatlar) : ""}`;
});
async function belgeIslem(id, act) {
  const msg = { onayla: "Belge onaylansın mı? Stok hareketi oluşacak ve belge no verilecek.", iptal: "Belge iptal edilsin / silinsin mi? Stok hareketleri geri alınacak.", gonder: "Belge entegratöre gönderilsin mi?", gonderildi: "Bu belgeyi portala/entegratöre elle yüklediniz mi? Gönderildi olarak işaretlenecek." }[act];
  if (!confirm(msg)) return;
  const r = await POST(`belgeler/${id}/${act}`);
  toast(r.mesaj || "İşlem tamam", r.basarili === false);
  if (r.silindi) { history.back(); return; }
  render();
}
async function faturala(id) { const r = await POST(`belgeler/${id}/faturala`, {}); toast("Fatura taslağı oluşturuldu. Fiyatları kontrol edip onaylayın."); location.hash = "#/belge-duzenle/" + r.id; }

// ---------------------------------------------------------------- Kasa / Banka
route(/^\/kasa$/, async () => {
  const hes = await GET("kasa/bakiyeler");
  app().innerHTML = `<h1>Kasa / Banka<span class="sp"></span><button class="g" onclick="kasaForm('GIRIS')">+ Para Girişi (Gelir)</button><button class="d" onclick="kasaForm('CIKIS')">− Para Çıkışı (Gider)</button><button class="s" onclick="virmanForm()">Virman</button><button class="s" onclick="hesapForm()">+ Hesap</button></h1>
  <div class="grid">${hes.map(h => `<div class="stat" style="cursor:pointer" onclick="hesapForm(${h.id})"><div class="l">${esc(h.ad)} · ${esc(h.tur)}</div><div class="v ${h.bakiye < 0 ? "neg" : ""}">${money(h.bakiye)} ₺</div></div>`).join("")}</div>
  <div class="filters"><div><label>Hesap</label><select id="fh">${opts(hes.map(h => [h.id, h.ad]), "", "Tümü")}</select></div><div><label>Yön</label><select id="fy">${opts([["GIRIS", "Giriş"], ["CIKIS", "Çıkış"]], "", "Tümü")}</select></div>
  <div><label>Kategori</label><select id="fk">${opts([...META.gelir_kategorileri, ...META.gider_kategorileri, "Maaş", "Virman"].filter((v, i, a) => a.indexOf(v) === i), "", "Tümü")}</select></div>
  <div><label>Başlangıç</label><input type="date" id="fbas"></div><div><label>Bitiş</label><input type="date" id="fbit"></div><div><label>Ara</label><input id="fq"></div><div><button class="s" id="csv">Excel'e Aktar</button></div></div><div id="lst"></div>`;
  let data = [];
  const cols = [{ l: "Tarih", f: r => trDate(r.tarih), csv: r => r.tarih }, { l: "Hesap", k: "hesap_ad" }, { l: "Kategori", k: "kategori" }, { l: "Cari / Personel", f: r => esc(r.cari_unvan || r.personel_ad || ""), csv: r => r.cari_unvan || r.personel_ad },
  { l: "Açıklama", f: r => esc(r.aciklama) + (r.belge_id ? ` <a href="#/belge/${r.belge_id}">${esc(r.fatura_no)}</a>` : ""), csv: r => r.aciklama }, { l: "Giriş", r: 1, f: r => r.yon === "GIRIS" ? `<span class="pos">${money(r.tutar)}</span>` : "", csv: r => r.yon === "GIRIS" ? r.tutar : "" },
  { l: "Çıkış", r: 1, f: r => r.yon === "CIKIS" ? `<span class="neg">${money(r.tutar)}</span>` : "", csv: r => r.yon === "CIKIS" ? r.tutar : "" }, { l: "", f: r => `<button class="sm d" onclick="kasaSil(${r.id})">Sil</button>`, csv: () => "" }];
  const load = async () => {
    data = await GET("kasa/hareketler?" + qs({ hesap_id: $("#fh").value, yon: $("#fy").value, kategori: $("#fk").value, bas: $("#fbas").value, bit: $("#fbit").value, q: $("#fq").value }));
    const g = data.filter(r => r.yon === "GIRIS").reduce((a, r) => a + r.tutar, 0), c = data.filter(r => r.yon === "CIKIS").reduce((a, r) => a + r.tutar, 0);
    $("#lst").innerHTML = table(cols, data, { foot: { aciklama: "Net: " + money(g - c), GIRIS: "" }, }).replace("<tfoot><tr>", "<tfoot><tr>") ;
    if (data.length) $("#lst").querySelector("tfoot tr").children[5].textContent = money(g), $("#lst").querySelector("tfoot tr").children[6].textContent = money(c);
  };
  ["#fh", "#fy", "#fk", "#fbas", "#fbit"].forEach(s => $(s).onchange = load); $("#fq").oninput = load;
  $("#csv").onclick = () => csvExport("kasa_hareketleri", cols, data);
  await load();
});
async function kasaForm(yon, pre = {}) {
  const [hes, cariler, personel] = await Promise.all([GET("kasa/bakiyeler"), list("cariler"), BEN.rol === "YONETICI" ? list("personel") : []]);
  const kats = yon === "GIRIS" ? META.gelir_kategorileri : META.gider_kategorileri;
  formModal(yon === "GIRIS" ? "Para Girişi / Tahsilat" : "Para Çıkışı / Ödeme / Gider", [
    { k: "tarih", l: "Tarih", t: "date", def: today() }, { k: "hesap_id", l: "Kasa / Banka", t: "select", o: hes.map(h => [h.id, `${h.ad} (${money(h.bakiye)})`]) },
    { k: "tutar", l: "Tutar (₺)", t: "number", req: 1 }, { k: "kategori", l: "Kategori", t: "select", o: kats },
    { k: "cari_id", l: "Cari", t: "select", o: cariler.map(c => [c.id, c.unvan]), empty: "-" },
    { k: "personel_id", l: "Personel (avans vb.)", t: "select", o: personel.map(p => [p.id, p.ad + " " + p.soyad]), empty: "-" },
    { k: "belge_no", l: "Belge / Dekont No" }, { k: "aciklama", l: "Açıklama", wide: 1 }], pre,
    async f => { if (pre.belge_id) f.belge_id = pre.belge_id; f.yon = yon; await POST("kasa/hareketler", f); toast("Kaydedildi"); render(); });
}
async function kasaSil(id) { if (!confirm("Kayıt silinsin mi?")) return; await DEL("kasa/hareketler/" + id); toast("Silindi"); render(); }
async function virmanForm() {
  const hes = await GET("kasa/bakiyeler"); const o = hes.map(h => [h.id, h.ad]);
  formModal("Hesaplar Arası Virman", [{ k: "tarih", l: "Tarih", t: "date", def: today() }, { k: "kaynak_hesap_id", l: "Çıkan Hesap", t: "select", o }, { k: "hedef_hesap_id", l: "Giren Hesap", t: "select", o }, { k: "tutar", l: "Tutar", t: "number" }, { k: "aciklama", l: "Açıklama" }], {},
    async f => { await POST("kasa/transfer", f); toast("Virman yapıldı"); render(); });
}
async function hesapForm(id) {
  const d = id ? await GET("hesaplar/" + id) : {};
  formModal("Kasa / Banka Hesabı", [{ k: "ad", l: "Hesap Adı", req: 1 }, { k: "tur", l: "Tür", t: "select", o: [["KASA", "Nakit Kasa"], ["BANKA", "Banka"], ["POS", "POS"], ["KREDI_KARTI", "Kredi Kartı"]] }, { k: "iban", l: "IBAN" }, { k: "acilis_bakiye", l: "Açılış Bakiyesi", t: "number" }, { k: "aktif", l: "Aktif", t: "check", def: 1 }], d,
    async f => { id ? await PUT("hesaplar/" + id, f) : await POST("hesaplar", f); render(); });
}

// ---------------------------------------------------------------- Rapor
route(/^\/rapor$/, async () => {
  const y = today().slice(0, 4);
  app().innerHTML = `<h1>Gelir - Gider Raporu</h1><div class="filters"><div><label>Başlangıç</label><input type="date" id="fbas" value="${y}-01-01"></div><div><label>Bitiş</label><input type="date" id="fbit" value="${today()}"></div><div><button onclick="print()" class="s">Yazdır</button></div></div><div id="rp"></div>`;
  const load = async () => {
    const r = await GET("rapor/gelir-gider?" + qs({ bas: $("#fbas").value, bit: $("#fbit").value }));
    const g = r.kategoriler.filter(k => k.yon === "GIRIS"), c = r.kategoriler.filter(k => k.yon === "CIKIS");
    const kc = [{ l: "Kategori", k: "kategori" }, { l: "Adet", r: 1, k: "adet" }, { l: "Tutar", r: 1, f: x => money(x.tutar) }];
    $("#rp").innerHTML = `<div class="grid">
      <div class="stat"><div class="l">Nakit Giriş</div><div class="v pos">${money(r.nakit_giris)}</div></div>
      <div class="stat"><div class="l">Nakit Çıkış</div><div class="v neg">${money(r.nakit_cikis)}</div></div>
      <div class="stat"><div class="l">Net Nakit Akışı</div><div class="v ${r.nakit_net < 0 ? "neg" : "pos"}">${money(r.nakit_net)}</div></div>
      <div class="stat"><div class="l">Fatura: Satış − Alış (KDV hariç)</div><div class="v">${money(r.satis_matrah - r.alis_matrah)}</div></div>
      <div class="stat"><div class="l">KDV: Hesaplanan − İndirilecek</div><div class="v">${money(r.odenecek_kdv)}</div><div class="muted">${money(r.hesaplanan_kdv)} − ${money(r.indirilecek_kdv)}</div></div>
      <div class="stat"><div class="l">Personel Maliyeti (bordro)</div><div class="v">${money(r.bordro?.maliyet)}</div><div class="muted">Net: ${money(r.bordro?.net)} · SGK: ${money(r.bordro?.sgk)} · Vergi: ${money(r.bordro?.vergi)}</div></div></div>
      <div class="grid" style="grid-template-columns:1fr 1fr"><div><h2>Gelirler (Kasa Girişleri)</h2>${table(kc, g)}</div><div><h2>Giderler (Kasa Çıkışları)</h2>${table(kc, c)}</div></div>
      <h2>Aylık Nakit Akışı</h2>${table([{ l: "Ay", k: "ay" }, { l: "Giriş", r: 1, f: x => money(x.giris) }, { l: "Çıkış", r: 1, f: x => money(x.cikis) }, { l: "Net", r: 1, f: x => `<span class="${x.giris - x.cikis < 0 ? "neg" : "pos"}">${money(x.giris - x.cikis)}</span>` }], r.aylik)}
      <h2>Faturalar</h2>${table([{ l: "Yön", f: x => x.yon === "SATIS" ? "Satış" : "Alış" }, { l: "Tip", k: "tip" }, { l: "Adet", r: 1, k: "adet" }, { l: "Matrah", r: 1, f: x => money(x.matrah) }, { l: "KDV", r: 1, f: x => money(x.kdv) }, { l: "Toplam", r: 1, f: x => money(x.toplam) }], r.faturalar)}`;
  };
  $("#fbas").onchange = load; $("#fbit").onchange = load; await load();
});

// ---------------------------------------------------------------- Personel
const PERSONEL_FIELDS = [{ k: "ad", l: "Ad", req: 1 }, { k: "soyad", l: "Soyad", req: 1 }, { k: "tckn", l: "TC Kimlik No" }, { k: "sgk_no", l: "SGK Sicil No" },
{ k: "gorev", l: "Görev", ph: "Usta, Operatör, Şoför..." }, { k: "departman", l: "Bölüm" }, { k: "ise_giris", l: "İşe Giriş Tarihi", t: "date", req: 1 }, { k: "isten_cikis", l: "İşten Çıkış Tarihi", t: "date" },
{ k: "ucret", l: "Aylık Ücret", t: "number", req: 1 }, { k: "ucret_tipi", l: "Ücret Tipi", t: "select", o: [["BRUT", "Brüt"], ["NET", "Net (eline geçen)"]] },
{ k: "iban", l: "IBAN" }, { k: "telefon", l: "Telefon" }, { k: "adres", l: "Adres", wide: 1 },
{ k: "devir_yili", l: "Programa Geçiş Yılı", t: "number", help: "Yıl ortasında programa geçildiyse" }, { k: "devir_kum_matrah", l: "O Yıl Önceki Kümülatif GV Matrahı", t: "number", help: "Eski bordrodaki kümülatif matrah (vergi dilimi için)" },
{ k: "aktif", l: "Aktif", t: "check", def: 1 }, { k: "aciklama", l: "Not", t: "textarea", wide: 1 }];
route(/^\/personel$/, async () => {
  const data = await GET("personel");
  app().innerHTML = `<h1>Personel Kartları<span class="sp"></span><button class="s" onclick="bordroSimule()">Maaş Hesaplayıcı</button><button onclick="personelForm()">+ Yeni Personel</button></h1>` +
    table([{ l: "Ad Soyad", f: r => esc(r.ad + " " + r.soyad) }, { l: "TCKN", k: "tckn" }, { l: "Görev", k: "gorev" }, { l: "İşe Giriş", f: r => trDate(r.ise_giris) }, { l: "Çıkış", f: r => trDate(r.isten_cikis) },
    { l: "Ücret", r: 1, f: r => money(r.ucret) + " " + (r.ucret_tipi === "NET" ? "Net" : "Brüt") }, { l: "Telefon", k: "telefon" }, { l: "", f: r => r.aktif && !r.isten_cikis ? "" : badge("IPTAL", "Ayrıldı/Pasif") },
    { l: "", f: r => `<button class="sm s" onclick="personelForm(${r.id})">Düzenle</button>` }], data);
});
async function personelForm(id) {
  const d = id ? await GET("personel/" + id) : { ise_giris: today() };
  formModal(id ? "Personel Düzenle" : "Yeni Personel", PERSONEL_FIELDS, d, async f => { id ? await PUT("personel/" + id, f) : await POST("personel", f); invalidate("personel"); toast("Kaydedildi"); render(); });
}
async function bordroSimule() {
  openModal("Maaş Hesaplayıcı (brüt ↔ net)", `<div class="form"><div><label>Tutar</label><input id="st" type="number" value="${META.asgari || 33030}"></div><div><label>Tutar Tipi</label><select id="stip"><option value="brut">Brüt</option><option value="net">Net</option></select></div><div><label>Ay</label><select id="say">${opts(AYLAR.map((a, i) => [i + 1, a]), new Date().getMonth() + 1)}</select></div><div><label>Önceki aylar kümülatif GV matrahı</label><input id="skum" type="number" value="0"></div></div><div id="sr" style="margin-top:12px"></div>`);
  const calc = async () => { const t = $("#st").value; const r = await GET("bordro/simule?" + qs({ [$("#stip").value]: t, ay: $("#say").value, kum: $("#skum").value })); $("#sr").innerHTML = bordroDetay(r); };
  ["#st", "#stip", "#say", "#skum"].forEach(s => $(s).onchange = calc); await calc();
}
function bordroDetay(r) {
  const s = [["Brüt Ücret", r.toplam_brut], ["SGK İşçi Payı (%14)", -r.sgk_isci], ["İşsizlik İşçi (%1)", -r.issizlik_isci], ["Gelir Vergisi Matrahı", r.gv_matrah], ["Hesaplanan Gelir Vergisi", r.hesaplanan_gv], ["Asgari Ücret GV İstisnası", -r.gv_istisna], ["Gelir Vergisi", -r.gelir_vergisi], ["Damga Vergisi (istisna sonrası)", -r.damga_vergisi], ["NET ÜCRET", r.net_ucret], ["SGK İşveren Payı", r.sgk_isveren], ["İşsizlik İşveren", r.issizlik_isveren], ["İŞVEREN TOPLAM MALİYETİ", r.isveren_maliyet]];
  return `<table class="t">${s.map(([l, v]) => `<tr><td>${l}</td><td class="r">${/NET|MALİYET/.test(l) ? "<b>" + money(v) + "</b>" : money(v)}</td></tr>`).join("")}</table>`;
}

// ---------------------------------------------------------------- Giriş / Çıkış
route(/^\/giris-cikis$/, async () => {
  const d = await GET("giris-cikis");
  const kart = p => `<div class="card"><b>${esc(p.ad)} ${esc(p.soyad)}</b> <span class="muted">${esc(p.gorev)}</span><br>
    <span class="muted">Giriş:</span> ${esc(p.giris_saati || "—")} · <span class="muted">Çıkış:</span> ${esc(p.cikis_saati || "—")}${p.fazla_mesai_saat ? ` · FM: ${p.fazla_mesai_saat} saat` : ""}
    ${p.durum && p.durum !== "CALISTI" ? "<br>" + badge("TASLAK", p.durum) : ""}
    <div class="actions" style="justify-content:flex-start;margin-top:8px">${!p.giris_saati ? `<button class="g" onclick="gc(${p.id},'GIRIS')">Giriş Yap</button>` : !p.cikis_saati ? `<button class="d" onclick="gc(${p.id},'CIKIS')">Çıkış Yap</button>` : "<span class='pos'>Günü tamamladı ✓</span>"}</div></div>`;
  app().innerHTML = `<h1>Personel Giriş / Çıkış · ${trDate(d.tarih)}<span class="sp"></span><a class="btn s" href="#/puantaj">Aylık Puantaj</a></h1>
  <p class="muted">Düğmeye basıldığında o anki saat kaydedilir. Çıkışta, ${"günlük çalışma süresini"} aşan süre fazla mesai olarak hesaplanır (Ayarlar'dan değiştirilebilir). Geçmiş günleri Puantaj ekranından düzeltebilirsiniz.</p>
  <div class="gc">${d.personel.map(kart).join("") || '<div class="card muted">Aktif personel yok.</div>'}</div>`;
});
async function gc(id, islem) { await POST("giris-cikis", { personel_id: id, islem }); toast(islem === "GIRIS" ? "Giriş kaydedildi" : "Çıkış kaydedildi"); render(); }

// ---------------------------------------------------------------- Puantaj
const PZ = { CALISTI: ["Ç", "Çalıştı"], IZINLI: ["İ", "Yıllık izin"], RAPORLU: ["R", "Raporlu"], UCRETSIZ_IZIN: ["Ü", "Ücretsiz izin"], DEVAMSIZ: ["D", "Devamsız"], HAFTA_TATILI: ["H", "Hafta tatili"], RESMI_TATIL: ["T", "Resmi tatil"] };
let pzState = { yil: new Date().getFullYear(), ay: new Date().getMonth() + 1 };
route(/^\/puantaj$/, async () => {
  const d = await GET("puantaj?" + qs(pzState));
  const gunler = Array.from({ length: d.gun_sayisi }, (_, i) => i + 1);
  const ds = g => `${d.yil}-${String(d.ay).padStart(2, "0")}-${String(g).padStart(2, "0")}`;
  const we = g => [0, 6].includes(new Date(d.yil, d.ay - 1, g).getDay());
  app().innerHTML = `<h1>Puantaj<span class="sp"></span><select id="pay" style="width:120px">${opts(AYLAR.map((a, i) => [i + 1, a]), d.ay)}</select><input id="pyil" type="number" value="${d.yil}" style="width:90px"><button onclick="pzKaydet()">Kaydet</button></h1>
  <p class="muted">${Object.values(PZ).map(([k, l]) => `<b>${k}</b>=${l}`).join(" · ")}. Raporlu, ücretsiz izin ve devamsız günler maaştan düşülür. Hücreye çift tıklayarak giriş/çıkış saati ve fazla mesai girebilirsiniz.</p>
  <div class="tw"><table class="t pz"><thead><tr><th>Personel</th>${gunler.map(g => `<th class="${we(g) ? "we" : ""}" style="text-align:center">${g}</th>`).join("")}<th>FM</th><th>Eksik</th></tr></thead><tbody>
  ${d.personel.map(p => `<tr data-p="${p.id}"><td class="n">${esc(p.ad)} ${esc(p.soyad)}</td>${gunler.map(g => { const k = p.gunler[ds(g)]; const dur = k?.durum || ""; return `<td class="${dur ? "d-" + dur : we(g) ? "we" : ""}" data-t="${ds(g)}" title="${k ? esc((k.giris_saati || "") + "-" + (k.cikis_saati || "") + (k.fazla_mesai_saat ? " FM:" + k.fazla_mesai_saat : "")) : ""}"><select>${opts(Object.entries(PZ).map(([v, [s]]) => [v, s]), dur, "")}</select></td>`; }).join("")}<td class="r">${p.fazla_mesai || ""}</td><td class="r">${p.eksik_gun || ""}</td></tr>`).join("")}
  </tbody></table></div><div class="actions"><button class="s" onclick="pzTumuCalisti()">Boş hafta içi günleri "Çalıştı" yap</button><button onclick="pzKaydet()">Kaydet</button></div>`;
  window._pzOrig = d;
  $("#pay").onchange = () => { pzState.ay = +$("#pay").value; render(); }; $("#pyil").onchange = () => { pzState.yil = +$("#pyil").value; render(); };
  app().querySelectorAll(".pz select").forEach(s => s.onchange = () => { s.parentElement.className = s.value ? "d-" + s.value : ""; s.dataset.dirty = 1; });
  app().querySelectorAll(".pz td[data-t]").forEach(td => td.ondblclick = () => pzDetay(td.closest("tr").dataset.p, td.dataset.t));
});
function pzTumuCalisti() { app().querySelectorAll(".pz td[data-t]").forEach(td => { const s = td.querySelector("select"); const dt = new Date(td.dataset.t); if (!s.value && ![0, 6].includes(dt.getDay()) && td.dataset.t <= today()) { s.value = "CALISTI"; s.dataset.dirty = 1; td.className = "d-CALISTI"; } }); }
async function pzKaydet() {
  const kayitlar = [];
  app().querySelectorAll(".pz select[data-dirty]").forEach(s => { const td = s.parentElement, pid = td.closest("tr").dataset.p; const old = window._pzOrig.personel.find(p => p.id == pid).gunler[td.dataset.t] || {}; kayitlar.push({ personel_id: pid, tarih: td.dataset.t, durum: s.value || "SIL", giris_saati: old.giris_saati, cikis_saati: old.cikis_saati, fazla_mesai_saat: old.fazla_mesai_saat ?? "", aciklama: old.aciklama }); });
  if (!kayitlar.length) return toast("Değişiklik yok");
  await POST("puantaj", { kayitlar }); toast("Puantaj kaydedildi"); render();
}
function pzDetay(pid, tarih) {
  const p = window._pzOrig.personel.find(x => x.id == pid); const k = p.gunler[tarih] || {};
  formModal(`${p.ad} ${p.soyad} · ${trDate(tarih)}`, [{ k: "durum", l: "Durum", t: "select", o: Object.entries(PZ).map(([v, [, l]]) => [v, l]) }, { k: "giris_saati", l: "Giriş Saati", t: "time" }, { k: "cikis_saati", l: "Çıkış Saati", t: "time" }, { k: "fazla_mesai_saat", l: "Fazla Mesai (saat)", t: "number", help: "Boş bırakılırsa saatlerden otomatik hesaplanır" }, { k: "aciklama", l: "Açıklama", wide: 1 }],
    Object.assign({ durum: "CALISTI" }, k), async f => { f.personel_id = pid; f.tarih = tarih; await POST("puantaj", { kayitlar: [f] }); toast("Kaydedildi"); render(); });
}

// ---------------------------------------------------------------- Bordro
let bState = { yil: new Date().getFullYear(), ay: new Date().getMonth() + 1 };
route(/^\/bordro$/, async () => {
  const data = await GET("bordro?" + qs(bState));
  const cols = [{ l: "Personel", f: r => esc(r.ad + " " + r.soyad) }, { l: "Gün", r: 1, k: "gun" }, { l: "Brüt", r: 1, f: r => money(r.toplam_brut) }, { l: "F.Mesai", r: 1, f: r => r.fazla_mesai_tutar ? money(r.fazla_mesai_tutar) + `<br><span class="muted">${r.fazla_mesai_saat} saat</span>` : "" },
  { l: "SGK+İşsizlik", r: 1, f: r => money(r.sgk_isci + r.issizlik_isci) }, { l: "Gelir V.", r: 1, f: r => money(r.gelir_vergisi) }, { l: "Damga V.", r: 1, f: r => money(r.damga_vergisi) },
  { l: "Net", r: 1, f: r => money(r.net_ucret) }, { l: "Avans/Kesinti", r: 1, f: r => money(r.avans_kesinti + r.diger_kesinti) }, { l: "Ödenecek", r: 1, f: r => `<b>${money(r.odenecek_net)}</b>` },
  { l: "İşveren Maliyeti", r: 1, f: r => money(r.isveren_maliyet) }, { l: "", f: r => r.odendi ? badge("GONDERILDI", "Ödendi") : `<button class="sm g" onclick="bordroOde(${r.id})">Öde</button>` }, { l: "", f: r => `<button class="sm s" onclick='openModal("${esc(r.ad + " " + r.soyad)} - Bordro Detayı", bordroDetay(${JSON.stringify(r).replace(/'/g, "&#39;")}))'>Detay</button>` }];
  const S = k => money(data.reduce((a, r) => a + r[k], 0));
  app().innerHTML = `<h1>Maaş / Bordro<span class="sp"></span><select id="bay" style="width:120px">${opts(AYLAR.map((a, i) => [i + 1, a]), bState.ay)}</select><input id="byil" type="number" value="${bState.yil}" style="width:90px">
  <button onclick="bordroHesapla()">Bordroyu Hesapla</button><a class="btn s" target="_blank" href="/yazdir/bordro/${bState.yil}/${bState.ay}">Yazdır</a><button class="s" onclick="bordroSimule()">Maaş Hesaplayıcı</button></h1>
  <div class="note">Hesaplama; personel kartındaki ücret, puantajdaki eksik günler ve fazla mesai, o ay verilen "Personel Avansı" kasa çıkışları ve yılbaşından bu yana kümülatif vergi matrahı kullanılarak yapılır. Oranlar Ayarlar > Bordro bölümündedir (${META.bordro_yil || ""} parametreleri). Resmi beyan öncesi mali müşavirinizle kontrol ediniz.</div>
  <div id="ek"></div>
  ${table(cols, data, { empty: "Bu ay için bordro hesaplanmamış. 'Bordroyu Hesapla' düğmesine basın." })}
  ${data.length ? `<div class="grid" style="margin-top:14px"><div class="stat"><div class="l">Toplam Net Ödenecek</div><div class="v">${S("odenecek_net")}</div></div><div class="stat"><div class="l">SGK'ya Ödenecek (işçi+işveren)</div><div class="v">${money(data.reduce((a, r) => a + r.sgk_isci + r.issizlik_isci + r.sgk_isveren + r.issizlik_isveren, 0))}</div></div><div class="stat"><div class="l">Muhtasar (GV + DV)</div><div class="v">${money(data.reduce((a, r) => a + r.gelir_vergisi + r.damga_vergisi, 0))}</div></div><div class="stat"><div class="l">Toplam İşveren Maliyeti</div><div class="v">${S("isveren_maliyet")}</div></div></div>` : ""}`;
  $("#bay").onchange = () => { bState.ay = +$("#bay").value; render(); }; $("#byil").onchange = () => { bState.yil = +$("#byil").value; render(); };
});
async function bordroHesapla() {
  const pers = await GET("personel");
  const bas = `${bState.yil}-${String(bState.ay).padStart(2, "0")}-01`;
  const aktif = pers.filter(p => p.ise_giris <= bas.slice(0, 8) + "31" && (!p.isten_cikis || p.isten_cikis >= bas));
  openModal(`${AYLAR[bState.ay - 1]} ${bState.yil} Bordrosu`, `<p class="muted">Prim, ikramiye veya ek kesinti varsa girin. Fazla mesai boş bırakılırsa puantajdan alınır. Ödenmiş bordrolar yeniden hesaplanmaz.</p>
  <table class="t lines"><thead><tr><th>Personel</th><th>Prim / İkramiye (brüt)</th><th>Fazla Mesai (saat)</th><th>Diğer Kesinti (net)</th></tr></thead><tbody id="ekl">${aktif.map(p => `<tr data-id="${p.id}"><td>${esc(p.ad + " " + p.soyad)}</td><td><input name="ek_odeme" type="number" step="any"></td><td><input name="fazla_mesai_saat" type="number" step="any" placeholder="puantajdan"></td><td><input name="diger_kesinti" type="number" step="any"></td></tr>`).join("")}</tbody></table>
  <div class="actions"><button class="s" onclick="closeModal()">Vazgeç</button><button id="bh">Hesapla</button></div>`);
  $("#bh").onclick = async () => {
    const ekler = {}; $("#ekl").querySelectorAll("tr").forEach(tr => { ekler[tr.dataset.id] = readForm(tr); });
    const r = await POST("bordro/hesapla", { yil: bState.yil, ay: bState.ay, ekler }); closeModal(); toast("Bordro hesaplandı" + (r.uyari ? "\n" + r.uyari : "")); render();
  };
}
async function bordroOde(id) {
  const hes = await GET("kasa/bakiyeler");
  formModal("Maaş Ödemesi", [{ k: "tarih", l: "Ödeme Tarihi", t: "date", def: today() }, { k: "hesap_id", l: "Ödenen Hesap", t: "select", o: hes.map(h => [h.id, `${h.ad} (${money(h.bakiye)})`]) }], {},
    async f => { await POST(`bordro/${id}/ode`, f); toast("Ödeme kasaya işlendi"); render(); });
}

// ---------------------------------------------------------------- Ayarlar
route(/^\/ayarlar$/, async () => {
  const a = await GET("ayarlar");
  const sec = (t, fs) => `<div class="card"><h2 style="margin-top:0">${t}</h2><div class="form">${fs.map(f => field(f, a[f.k])).join("")}</div></div>`;
  app().innerHTML = `<h1>Ayarlar<span class="sp"></span><button id="ks">Kaydet</button></h1><div id="af">
  ${sec("Firma Bilgileri (faturada görünür)", [{ k: "firma_unvan", l: "Ünvan", wide: 1 }, { k: "firma_vkn", l: "VKN / TCKN" }, { k: "firma_vergi_dairesi", l: "Vergi Dairesi" }, { k: "firma_mersis", l: "MERSİS No" }, { k: "firma_ticaret_sicil", l: "Ticaret Sicil No" }, { k: "firma_adres", l: "Adres", wide: 1 }, { k: "firma_ilce", l: "İlçe" }, { k: "firma_il", l: "İl" }, { k: "firma_posta_kodu", l: "Posta Kodu" }, { k: "firma_telefon", l: "Telefon" }, { k: "firma_eposta", l: "E-posta" }, { k: "firma_web", l: "Web" }, { k: "firma_iban", l: "IBAN", wide: 1 }])}
  ${sec("e-Fatura / e-İrsaliye Entegratörü", [{ k: "entegrator", l: "Gönderim Yöntemi", t: "select", o: Object.entries(META.entegratorler) }, { k: "entegrator_test_modu", l: "Ortam", t: "select", o: [["1", "TEST"], ["0", "CANLI"]] }, { k: "entegrator_kullanici", l: "Kullanıcı Adı" }, { k: "entegrator_sifre", l: "Şifre", t: "password" }, { k: "entegrator_url", l: "Servis Adresi (boşsa varsayılan)", wide: 1 }, { k: "entegrator_gonderici_etiket", l: "Gönderici Posta Kutusu Etiketi" }, { k: "seri_efatura", l: "e-Fatura Seri (3 harf)" }, { k: "seri_earsiv", l: "e-Arşiv Seri (3 harf)" }, { k: "seri_eirsaliye", l: "e-İrsaliye Seri (3 harf)" }])}
  <div class="note">GİB kuralları gereği e-Fatura / e-İrsaliye yalnızca bir <b>özel entegratör</b> (API ile) veya <b>GİB portalı</b> üzerinden iletilebilir. "Dosyaya kaydet" seçeneğinde program imzasız UBL-TR XML'i <code>veri/giden_belgeler</code> klasörüne yazar; bu dosya entegratör paneline veya portala yüklenebilir. Canlıya geçmeden önce TEST ortamında deneyin.</div>
  ${sec("Bordro Parametreleri", [{ k: "bordro_yil", l: "Parametre Yılı" }, { k: "asgari_ucret_brut", l: "Brüt Asgari Ücret", t: "number" }, { k: "sgk_tavan_brut", l: "SGK Tavanı", t: "number" }, { k: "sgk_isci_orani", l: "SGK İşçi %", t: "number" }, { k: "issizlik_isci_orani", l: "İşsizlik İşçi %", t: "number" }, { k: "sgk_isveren_orani", l: "SGK İşveren %", t: "number", help: "Teşviksiz 21,75 · 5 puan teşvikli (imalat) 16,75 · 2 puan 19,75" }, { k: "issizlik_isveren_orani", l: "İşsizlik İşveren %", t: "number" }, { k: "damga_orani", l: "Damga Vergisi (binde)", t: "number" }, { k: "gv_dilimleri", l: "Gelir Vergisi Dilimleri", wide: 1, help: "Üst sınır:oran; son dilim 0:oran. Örn 190000:15;400000:20;1500000:27;5300000:35;0:40" }, { k: "fazla_mesai_carpani", l: "Fazla Mesai Çarpanı", t: "number" }, { k: "aylik_calisma_saati", l: "Aylık Çalışma Saati", t: "number" }, { k: "gunluk_calisma_saati", l: "Günlük Çalışma Saati", t: "number", def: 7.5 }, { k: "mola_saat", l: "Günlük Mola (saat)", t: "number", def: 1 }])}
  ${sec("Genel", [{ k: "eksi_stok_izin", l: "Eksi stoğa izin ver", t: "select", o: [["0", "Hayır (önerilen)"], ["1", "Evet"]] }, { k: "dinleme_adresi", l: "Ağ Erişimi", t: "select", o: [["127.0.0.1", "Sadece bu bilgisayar"], ["0.0.0.0", "Ofis ağındaki diğer bilgisayarlar da bağlanabilsin"]], help: "Değişiklik program yeniden başlatılınca geçerli olur" }, { k: "port", l: "Port" }, { k: "gelir_kategorileri", l: "Gelir Kategorileri (; ile ayırın)", wide: 1 }, { k: "gider_kategorileri", l: "Gider Kategorileri (; ile ayırın)", wide: 1 }])}
  </div><div class="card"><h2 style="margin-top:0">Kullanıcılar<span style="float:right"><button class="sm" onclick="kullaniciForm()">+ Yeni Kullanıcı</button></span></h2><div id="kl"></div>
  <p class="muted">Yönetici: her şeye erişir. Kullanıcı: stok, fatura, irsaliye, cari, kasa ve personel giriş/çıkış ekranlarını kullanır; maaş, bordro, personel kartları ve ayarları göremez.</p></div>
  <div class="card"><h2 style="margin-top:0">Yedekleme</h2><p class="muted">Program her açılışta otomatik yedek alır (veri/yedekler klasörü, son 60 yedek). Düzenli olarak yedeği USB belleğe veya buluta kopyalayın.</p><button class="s" onclick="POST('yedek').then(r=>toast('Yedek alındı: '+r.dosya))">Şimdi Yedek Al</button> <a class="btn s" href="/api/yedek/indir">Yedeği İndir</a></div>`;
  $("#ks").onclick = async () => { const f = readForm($("#af")); await PUT("ayarlar", f); toast("Ayarlar kaydedildi"); await loadMeta(); };
  const ku = await GET("kullanicilar");
  $("#kl").innerHTML = table([{ l: "Kullanıcı Adı", k: "kullanici_adi" }, { l: "Ad", k: "ad" }, { l: "Rol", f: r => r.rol === "YONETICI" ? "Yönetici" : "Kullanıcı" }, { l: "Son Giriş", k: "son_giris" }, { l: "", f: r => r.aktif ? "" : badge("IPTAL", "Pasif") },
  { l: "", f: r => `<button class="sm s" onclick="kullaniciForm(${r.id})">Düzenle</button> <button class="sm d" onclick="kullaniciSil(${r.id})">Sil</button>` }], ku);
  window._ku = ku;
});
function kullaniciForm(id) {
  const k = id ? window._ku.find(x => x.id === id) : {};
  formModal(id ? "Kullanıcı Düzenle" : "Yeni Kullanıcı", [...(id ? [] : [{ k: "kullanici_adi", l: "Kullanıcı Adı", req: 1 }]), { k: "ad", l: "Ad Soyad" }, { k: "rol", l: "Rol", t: "select", o: [["KULLANICI", "Kullanıcı"], ["YONETICI", "Yönetici"]] },
  { k: "sifre", l: id ? "Yeni Şifre (değişmeyecekse boş)" : "Şifre", t: "password", req: !id, help: "En az 8 karakter, harf ve rakam" }, ...(id ? [{ k: "aktif", l: "Aktif", t: "check", def: 1 }] : [])], k,
    async f => { id ? await PUT("kullanicilar/" + id, f) : await POST("kullanicilar", f); toast("Kaydedildi"); render(); });
}
async function kullaniciSil(id) { if (!confirm("Kullanıcı silinsin mi?")) return; await DEL("kullanicilar/" + id); toast("Silindi"); render(); }
function sifreDegistir() {
  formModal("Şifremi Değiştir", [{ k: "eski", l: "Mevcut Şifre", t: "password" }, { k: "yeni", l: "Yeni Şifre", t: "password", help: "En az 8 karakter, harf ve rakam" }, { k: "yeni2", l: "Yeni Şifre (tekrar)", t: "password" }], {},
    async f => { if (f.yeni !== f.yeni2) { toast("Yeni şifreler aynı değil", true); throw new Error(); } await POST("kullanicilar/sifre", f); toast("Şifre değiştirildi"); });
}
async function cikisYap() { await POST("cikis"); location.hash = "#/"; location.reload(); }

// ---------------------------------------------------------------- Giriş ekranı
let BEN = null;
function girisEkrani() {
  document.body.classList.add("login");
  app().innerHTML = `<div class="loginbox"><div class="logo">Saklaz<b>Kobi</b></div><form id="gf" autocomplete="on">
    <label>Kullanıcı Adı</label><input name="kullanici_adi" autocomplete="username" autofocus>
    <label style="margin-top:10px">Şifre</label><input name="sifre" type="password" autocomplete="current-password">
    <button style="width:100%;margin-top:16px">Giriş Yap</button></form></div>`;
  $("#gf").onsubmit = async e => {
    e.preventDefault();
    try { await POST("giris", readForm($("#gf"))); } catch (_) { return; }
    document.body.classList.remove("login"); await baslat();
  };
}

// ---------------------------------------------------------------- başlat
async function loadMeta() {
  META = await GET("meta"); const a = await GET("ayarlar").catch(() => ({}));
  META.entegrator = a.entegrator; META.bordro_yil = a.bordro_yil; META.asgari = a.asgari_ucret_brut;
  $("#firmaAd").textContent = META.firma || ""; document.title = "SaklazKobi - " + (META.firma || "");
}
async function baslat() {
  BEN = await GET("ben");
  document.body.classList.remove("login");
  if (BEN.rol !== "YONETICI") document.querySelectorAll("[data-yonetici]").forEach(e => e.remove());
  $("#kullaniciAd").innerHTML = `${esc(BEN.ad || BEN.kullanici_adi)} · <a href="javascript:sifreDegistir()">Şifre</a> · <a href="javascript:cikisYap()">Çıkış</a>`;
  await loadMeta(); render();
}
baslat().catch(() => {});
