import os
import time
from datetime import datetime
import google.generativeai as genai
import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

from utils import (
    add_support_ticket,
    format_kalan_sure,
    generate_teknofest_url,
    get_all_competition_names,
    get_competition_info,
    get_teknofest_logo,
    group_sss_by_category,
    load_sss,
    load_support_tickets,
    load_teknofest_data,
    resolve_support_ticket,
    safe_parse_tarih,
    search_sss,
    validate_with_gemini,
)

# SAYFA AYARLARI
st.set_page_config(page_title="TEKNOFEST ERAsist", page_icon="🚀", layout="wide")

# GEMINI API AYARLARI 
@st.cache_resource(show_spinner=False)
def get_gemini_model():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        try:
            api_key = st.secrets.get("GEMINI_API_KEY")
        except Exception:
            api_key = None
    if not api_key:
        return None
    genai.configure(api_key=api_key, transport="rest")
    return genai.GenerativeModel("gemini-3.8-flash")
model = get_gemini_model()

data = load_teknofest_data()
YARISMALAR_LISTESI = get_all_competition_names(data)
logo_url = get_teknofest_logo()

# CSS
st.markdown(
    """
    <style>
    html, body, [class*="css"] { font-size: 1.15rem; }
    .block-container { max-width: 900px; margin: 0 auto; padding-top: 2rem; }
    .teknofest-hero { background: linear-gradient(135deg, #E30613 0%, #0A192F 100%); padding: 44px 20px 34px 20px; border-radius: 20px; color: #FFFFFF; text-align: center; margin-bottom: 28px; border: 3px solid #FFD700; display: flex; flex-direction: column; align-items: center; }
    .teknofest-logo-img { max-height: 150px; width: auto; margin-bottom: 20px; border-radius: 14px; background-color: rgba(255, 255, 255, 0.95); padding: 10px 22px; display: inline-block; }
    .hero-title { font-size: 3.6rem !important; font-weight: 900 !important; color: #FFFFFF !important; margin: 8px 0 6px 0 !important; letter-spacing: 1px; text-align: center; }
    .hero-subtitle { font-size: 1.2rem !important; font-weight: 600 !important; color: #FFD700 !important; margin: 0 !important; text-align: center; }
    .centered-header { text-align: center; font-size: 2.2rem !important; font-weight: 800 !important; color: #E30613; margin-top: 15px; margin-bottom: 10px; }
    .quote-box { background-color: #EFF6FF; border-left: 6px solid #1D4ED8; padding: 20px; border-radius: 10px; margin-top: 15px; margin-bottom: 15px; color: #1E3A8A; font-size: 1.15rem; }
    .badge-link { background-color: #0284C7; color: white !important; padding: 12px 22px; border-radius: 12px; font-size: 1.05rem; font-weight: 700; display: inline-block; text-decoration: none; margin-top: 10px; }
    .badge-warn { background-color: #DC2626; color: white; padding: 12px 22px; border-radius: 12px; font-size: 1.05rem; font-weight: 700; display: block; text-align: center; margin-top: 15px; }
    .badge-info { background-color: #F59E0B; color: white; padding: 7px 16px; border-radius: 10px; font-size: 0.9rem; font-weight: 700; display: inline-block; margin-top: 8px; }
    .stats-row { display: flex; gap: 16px; margin: 20px 0 10px 0; flex-wrap: wrap; }
    .stat-card { flex: 1; min-width: 220px; background: #0F172A; border-radius: 14px; padding: 18px 20px; color: #FFFFFF; }
    .stat-label { font-size: 0.9rem; color: #94A3B8; font-weight: 600; margin-bottom: 6px; }
    .stat-value { font-size: 1.9rem; font-weight: 800; color: #FFFFFF; margin-bottom: 10px; }
    .stat-badge { display: inline-block; background: rgba(34, 197, 94, 0.15); color: #22C55E; font-size: 0.8rem; font-weight: 700; padding: 4px 10px; border-radius: 8px; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f"""
    <div class="teknofest-hero">
        <img src="{logo_url}" class="teknofest-logo-img" alt="TEKNOFEST Logo">
        <h1 class="hero-title">ERAsist - Bengisu Altun</h1>
        <p class="hero-subtitle">Yalnızca doğrulanmış yanıtlar.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

if model is None:
    st.error(
        "⚠️ GEMINI_API_KEY tanımlı değil. `.streamlit/secrets.toml` dosyasına "
        "`GEMINI_API_KEY = \"...\"` satırını eklemeden uygulama doğrulama yapamaz."
    )
    st.stop()

# HIZLI ROL SEÇİMİ VE ŞİFRE KONTROLÜ
st.sidebar.markdown("### ⚙️ Sistem Görünümü")
rol_secim = st.sidebar.radio(
    "Arayüzü Hangi Rolle Görüntülemek İstiyorsunuz?",
    ["🔴 Yarışmacı", "🛠️ Destek Ekibi"]
)

rol = "Yarışmacı" if "Yarışmacı" in rol_secim else "Destek Ekibi"

if "user_info" not in st.session_state:
    st.session_state.user_info = {
        "ad": "Ziyaretçi",
        "soyad": "Kullanıcı",
        "email": "ziyaretci@teknofest.org",
        "rol": rol
    }

if rol == "Destek Ekibi":
    gercek_sifre = os.environ.get("ADMIN_PASSWORD")
    if not gercek_sifre:
        try:
            gercek_sifre = st.secrets.get("ADMIN_PASSWORD")
        except Exception:
            gercek_sifre = None

    if not gercek_sifre:
        st.error("ADMIN_PASSWORD tanımlı değil.")
        st.stop()

    sifre = st.sidebar.text_input("🔑 Destek Ekibi Şifresi:", type="password", key="destek_sifre_input")

    if sifre != gercek_sifre:
        st.session_state.user_info = {
            "ad": "Ziyaretçi",
            "soyad": "Kullanıcı",
            "email": "ziyaretci@teknofest.org",
            "rol": rol
        }
        st.warning("Lütfen geçerli Destek Ekibi şifresini girin.")
        st.stop()

user_info = st.session_state.user_info

st.divider()

# TAB YAPISI
if rol == "Yarışmacı":
    tab_labels = ["💬 Yarışmacı Asistanı", "❓ Sıkça Sorulan Sorular", "📊 Sistem Veri Analizi"]
else:
    tab_labels = ["🛠️ Talep Paneli", "❓ Sıkça Sorulan Sorular", "📊 Sistem Veri Analizi"]

tabs = st.tabs(tab_labels)

# YARIŞMACI ASİSTANI SAYFASI
if rol == "Yarışmacı":
    with tabs[0]:
        st.markdown("<h2 class='centered-header'>💬 TEKNOFEST YARISMACI ASİSTANI</h2>", unsafe_allow_html=True)

        sss_sayisi = len(load_sss())
        dogrulanmis_sayisi = len(data.get("competitions", {}))
        toplam_yarisma = len(YARISMALAR_LISTESI)
        son_sure = st.session_state.get("son_yanit_suresi")
        sure_metni = f"{son_sure:.1f} Saniye" if son_sure else "— Henüz Ölçülmedi"

        st.markdown(
            f"""
            <div class="stats-row">
                <div class="stat-card">
                    <div class="stat-label">📋 Şartname Veritabanı</div>
                    <div class="stat-value">{toplam_yarisma} Yarışma</div>
                    <span class="stat-badge">↑ {dogrulanmis_sayisi} Doğrulanmış Kaynak</span>
                </div>
                <div class="stat-card">
                    <div class="stat-label">⚡ Son Yanıt Süresi</div>
                    <div class="stat-value">{sure_metni}</div>
                    <span class="stat-badge">↑ Bu Oturumda Ölçülen</span>
                </div>
                <div class="stat-card">
                    <div class="stat-label">❓ SSS Kapsamı</div>
                    <div class="stat-value">{sss_sayisi} Soru-Cevap</div>
                    <span class="stat-badge">↑ Resmi TEKNOFEST SSS'sinden</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.subheader("1️⃣ Yarışma ve Konu Başlığını Seçiniz")
        col_sel1, col_sel2 = st.columns(2)
        with col_sel1:
            kategori = st.selectbox("🎯 İlgili Yarışmayı Seçiniz:", YARISMALAR_LISTESI)
        with col_sel2:
            bilgi_turu_raw = st.selectbox(
                "📌 Bilgi Almak İstediğiniz Konu Başlığı:",
                [
                    "ℹ️ Yarışma Hakkında", "🏆 Derece Listesi", "📅 Yarışma Takvimi",
                    "🎁 Yarışma Ödülleri", "📜 Yarışma Şartnamesi", "📄 Rapor Şablonları",
                    "📁 Yarışma Dökümanları", "👥 Yarışma Grubu", "💰 Yarışma Destekleri",
                ],
            )
            bilgi_turu = bilgi_turu_raw.split(" ", 1)[1] if " " in bilgi_turu_raw else bilgi_turu_raw

        comp_data, is_verified = get_competition_info(data, kategori)
        current_info = comp_data.get(bilgi_turu, data.get("default_info", {}).get(bilgi_turu, "Bilgi bulunamadı."))
        teknofest_link = comp_data.get("url", generate_teknofest_url(kategori))

        if not is_verified:
            st.markdown(
                '<span class="badge-info">⚠️ Bu yarışma için henüz doğrulanmış detaylı veri girilmedi — '
                "aşağıdaki bilgiler genel şablon metnidir.</span>",
                unsafe_allow_html=True,
            )

        if bilgi_turu == "Yarışma Takvimi" and isinstance(current_info, list) and current_info:
            st.markdown("### 📅 RESMİ YARIŞMA TAKVİMİ VE CANLI DURUM")

            son_basvuru_dt = safe_parse_tarih(current_info[0]["tarih"])
            if son_basvuru_dt is None:
                st.warning("⚠️ Takvim verisi geçersiz formatta, lütfen Destek Ekibi ile iletişime geçin.")
                current_info_text = "Takvim verisi geçersiz."
            else:
                simdi = datetime.now()
                if simdi < son_basvuru_dt:
                    st.success(f"🟢 **BAŞVURULAR AÇIK** | Kalan Süre: **{format_kalan_sure(son_basvuru_dt)}**")
                else:
                    gecen = simdi - son_basvuru_dt
                    st.error(f"🔴 **BAŞVURU SÜRESİ DOLDU** | Son başvuru tarihinin üzerinden **{gecen.days} gün** geçti.")

                for item in current_info:
                    tarih_dt = safe_parse_tarih(item["tarih"])
                    if tarih_dt is None:
                        st.write(f"- **{item['asama']}**: *(tarih verisi geçersiz)*")
                        continue
                    durum = "✅ Tamamlandı" if simdi > tarih_dt else "⏳ Bekleniyor"
                    st.write(f"- **{item['asama']}**: {tarih_dt.strftime('%d.%m.%Y %H:%M')}  *({durum})*")

                current_info_text = f"Son başvuru tarihi: {current_info[0]['tarih']}"

            st.markdown(f'<a href="{teknofest_link}" target="_blank" class="badge-link">🔗 Resmi Yarışma Sayfasına Git</a>', unsafe_allow_html=True)

        elif bilgi_turu == "Rapor Şablonları":
            st.markdown("### 📄 RESMİ RAPOR ŞABLONLARI")
            st.markdown(
                f"""
                <div class="quote-box">
                    📌 <b>{kategori}</b> yarışmasına ait ön tasarım raporu, kritik tasarım raporu ve diğer
                    şablon dosyaları TEKNOFEST'in kendi sistemi üzerinden yayınlanır.
                </div>
                <a href="{teknofest_link}" target="_blank" class="badge-link">🔗 Resmi Yarışma Sayfasından İndir</a>
                &nbsp;
                <a href="https://t3kys.com/tr/" target="_blank" class="badge-link">🔗 T3 KYS'ye Git</a>
                """,
                unsafe_allow_html=True,
            )
            current_info_text = str(current_info)

        else:
            current_info_text = str(current_info)

        st.divider()

        st.subheader("2️⃣ Sorunuzu Yazınız")
        user_query = st.text_input(f"'{kategori}' yarışmasının '{bilgi_turu}' başlığı hakkındaki sorunuz:")

        if user_query:
            with st.spinner("Yanıtınız doğrulanıyor..."):
                _baslangic = time.perf_counter()
                result = validate_with_gemini(model, kategori, bilgi_turu, user_query, current_info_text)
                st.session_state["son_yanit_suresi"] = time.perf_counter() - _baslangic

            if result["error"]:
                st.warning("⚠️ Doğrulama servisine ulaşılamıyor. Sorunuzu Destek Ekibine iletebilirsiniz.")
                if st.button("📩 Soruyu Destek Ekibine İlet", key="ilet_hata"):
                    add_support_ticket(kategori, bilgi_turu, user_query, user_info)
                    st.success("Talebiniz iletilmiştir.")
            elif not result["is_relevant"] or not result["exact_sentence"]:
                st.markdown('<div class="badge-warn">⚠️ Konu başlığı ve sorunuz uyuşmamaktadır.</div>', unsafe_allow_html=True)
                if st.button("📩 Soruyu Destek Ekibine İlet", key="ilet_alakasiz"):
                    add_support_ticket(kategori, bilgi_turu, user_query, user_info)
                    st.success("Talebiniz iletilmiştir.")
            else:
                st.markdown(
                    f"""
                    <div class="quote-box">
                        <b>📌 Doğrulanmış Bilgi ({kategori} - {bilgi_turu}):</b><br><br>
                        <i>"{result['exact_sentence']}"</i>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        st.divider()

        st.subheader("3️⃣ Destek Ekibine Doğrudan Soru Sor")
        with st.form("destek_form", clear_on_submit=True):
            destek_sorusu = st.text_area("✏️ Sorunuzu buraya yazın:", height=100)
            if st.form_submit_button("📩 Gönder", use_container_width=True):
                if destek_sorusu.strip():
                    add_support_ticket(kategori, bilgi_turu, destek_sorusu.strip(), user_info)
                    st.success("✅ İletildi.")
                else:
                    st.warning("Bir soru yazın.")

# DESTEK EKİBİ PANELİ
else:
    with tabs[0]:
        st.markdown("<h2 class='centered-header'>🛠️ YÖNLENDİRİLEN SORULAR PANELİ</h2>", unsafe_allow_html=True)
        tickets = load_support_tickets()
        bekleyenler = [t for t in tickets if t["durum"] == "beklemede"]
        st.info(f"🔔 Cevap Bekleyen {len(bekleyenler)} Talep Mevcut")

        for t in reversed(tickets):
            with st.expander(f"📩 Talep #{t['id']} - {t['kategori']} ({t['durum']})", expanded=(t["durum"] == "beklemede")):
                st.write(f"**📌 Konu:** {t['bilgi_turu']}")
                st.write(f"**❓ Soru:** *{t['soru']}*")

                if t["durum"] == "beklemede":
                    cevap = st.text_area("✏️ Cevabınız:", key=f"cevap_{t['id']}")
                    if st.button("✅ Yanıtı Kaydet", key=f"gonder_{t['id']}"):
                        if cevap.strip():
                            resolve_support_ticket(t["id"], cevap.strip())
                            st.success("Yanıt kaydedildi.")
                            st.rerun()
                else:
                    st.write(f"**✅ Verilen Cevap:** {t['cevap']}")

# SSS SEKMESİ
with tabs[1]:
    st.markdown("<h2 class='centered-header'>❓ SIKÇA SORULAN SORULAR</h2>", unsafe_allow_html=True)
    sss_listesi = load_sss()
    arama = st.text_input("🔎 SSS içinde ara:")

    eslesenler = search_sss(sss_listesi, arama)
    if not eslesenler:
        st.info("Eşleşen soru bulunamadı.")
    else:
        for baslik, sorular in group_sss_by_category(eslesenler).items():
            st.subheader(baslik)
            for s in sorular:
                with st.expander(s["soru"]):
                    st.write(s["cevap"])

# D) SİSTEM VERİ ANALİZİ 
with tabs[2]:
    st.markdown("<h2 class='centered-header'>📊 SİSTEM VERİ ANALİZİ</h2>", unsafe_allow_html=True)
    
    try:
        df_tickets = pd.read_json("data/support_tickets.json")

        if not df_tickets.empty:
            
            # 1. GRAFİK: Soruların Geldiği Tarihler 
            st.subheader("📉 1. Günlere Göre Gelen Destek Talepleri")
            if 'olusturma_tarihi' in df_tickets.columns:
                df_tickets['Geliş Tarihi'] = pd.to_datetime(df_tickets['olusturma_tarihi']).dt.date
                
                gelis_sayilari = df_tickets['Geliş Tarihi'].value_counts().sort_index().reset_index()
                gelis_sayilari.columns = ['Tarih', 'Talep Sayısı']
                gelis_sayilari['Tarih'] = gelis_sayilari['Tarih'].astype(str) 
                
                fig1, ax1 = plt.subplots(figsize=(8, 4))
                sns.barplot(data=gelis_sayilari, x='Tarih', y='Talep Sayısı', palette='Blues_d', ax=ax1)
                ax1.set_title("Hangi Gün Kaç Soru Geldi?")
                plt.xticks(rotation=45)
                st.pyplot(fig1)
            else:
                st.warning("Veritabanında oluşturulma tarihi bulunamadı.")
                
            st.divider()

            # 2. GRAFİK: Cevapların Verildiği Tarihler
            st.subheader("📈 2. Günlere Göre Cevaplanan Destek Talepleri")
            if 'yanit_tarihi' in df_tickets.columns:
                df_yanitli = df_tickets.dropna(subset=['yanit_tarihi']).copy()
                
                if not df_yanitli.empty:
                    df_yanitli['Yanıtlanma Tarihi'] = pd.to_datetime(df_yanitli['yanit_tarihi']).dt.date
                    
                    yanit_sayilari = df_yanitli['Yanıtlanma Tarihi'].value_counts().sort_index().reset_index()
                    yanit_sayilari.columns = ['Tarih', 'Cevap Sayısı']
                    yanit_sayilari['Tarih'] = yanit_sayilari['Tarih'].astype(str)
                    
                    fig2, ax2 = plt.subplots(figsize=(8, 4))
                    sns.barplot(data=yanit_sayilari, x='Tarih', y='Cevap Sayısı', palette='Greens_d', ax=ax2)
                    ax2.set_title("Hangi Gün Kaç Soruya Cevap Verildi?")
                    plt.xticks(rotation=45)
                    st.pyplot(fig2)
                else:
                    st.info("Sistemde henüz cevaplanmış bir destek talebi bulunmuyor.")
            else:
                st.info("Henüz yanıt tarihi kaydedilmiş bir destek talebi bulunmuyor (Talepler bekliyor olabilir).")
                
            st.divider()

            st.subheader("📊 3. Taleplerin Genel Durum Dağılımı")
            fig3, ax3 = plt.subplots(figsize=(8, 4))
            sns.countplot(data=df_tickets, x='durum', palette='viridis', ax=ax3)
            ax3.set_title("Bekleyen vs Yanıtlanan Talepler")
            st.pyplot(fig3)
            
            st.divider()
            
            st.subheader("📋 Ham Veritabanı Görünümü (DataFrame)")
            st.dataframe(df_tickets, use_container_width=True)
            
        else:
            st.info("Sistemde henüz analiz edilecek destek talebi verisi bulunmuyor.")
            
    except Exception as e:
        st.error(f"Veri analizinde hata: {e}")
