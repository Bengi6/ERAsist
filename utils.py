"""
ERAsist yardımcı fonksiyonları.
Veri yükleme, URL üretimi, Gemini doğrulama ve tarih işlemleri burada toplanır
ki app.py sadece arayüz akışına odaklansın.
"""
import base64
import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path

import streamlit as st

logger = logging.getLogger("erasist")
logging.basicConfig(level=logging.INFO)

BASE_DIR = Path(__file__).parent
DATA_PATH = BASE_DIR / "data" / "teknofest_data.json"
SSS_PATH = BASE_DIR / "data" / "sss_data.json"
UPLOADS_DIR = BASE_DIR / "uploads"
TICKETS_PATH = BASE_DIR / "data" / "support_tickets.json"

TURKISH_CHAR_MAP = {
    "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g",
    "ı": "i", "I": "i", "İ": "i",
    "ö": "o", "Ö": "o", "ş": "s", "Ş": "s",
    "ü": "u", "Ü": "u", "&": "ve", "'": "",
}


# ---------------------------------------------------------
# LOGO
# ---------------------------------------------------------
@st.cache_data(show_spinner=False)
def get_teknofest_logo() -> str:
    """Yerel logo varsa base64 olarak, yoksa uzak URL olarak döner. Sonuç cache'lenir."""
    local_logo_path = BASE_DIR / "teknofest_logo.png"
    if local_logo_path.exists():
        encoded_string = base64.b64encode(local_logo_path.read_bytes()).decode()
        return f"data:image/png;base64,{encoded_string}"
    return "https://logowik.com/content/uploads/images/teknofest1831.jpg"


# ---------------------------------------------------------
# URL ÜRETİMİ
# ---------------------------------------------------------
def generate_teknofest_url(yarisma_adi: str) -> str:
    """Yarışma adından teknofest.org slug'ı türetir (veri tabanında url yoksa fallback)."""
    slug_source = yarisma_adi
    for search, replace in TURKISH_CHAR_MAP.items():
        slug_source = slug_source.replace(search, replace)

    slug = slug_source.lower()
    slug = re.sub(r"[^a-z0-9\s-]", "", slug)
    slug = re.sub(r"\s+", "-", slug).strip("-")
    return f"https://teknofest.org/tr/yarismalar/{slug}/"


# ---------------------------------------------------------
# VERİ YÜKLEME (artık kod içine gömülü değil, JSON'dan)
# ---------------------------------------------------------
@st.cache_data(show_spinner=False)
def load_teknofest_data() -> dict:
    """Yarışma veritabanını JSON dosyasından okur.

    Böylece yeni yarışma eklemek/güncellemek için kod değiştirmek gerekmez;
    sadece data/teknofest_data.json güncellenir (ileride bir admin panelinden
    de yazılabilir).
    """
    if not DATA_PATH.exists():
        logger.error("Veri dosyası bulunamadı: %s", DATA_PATH)
        return {"default_info": {}, "competitions": {}, "unverified_competitions": []}

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_competition_info(data: dict, kategori: str) -> tuple[dict, bool]:
    """Seçilen yarışmanın verisini döner. İkinci değer: veri doğrulanmış mı (gerçek kayıt mı)."""
    competitions = data.get("competitions", {})
    if kategori in competitions:
        return competitions[kategori], True
    return data.get("default_info", {}), False


def get_all_competition_names(data: dict) -> list[str]:
    return list(data.get("competitions", {}).keys()) + data.get("unverified_competitions", [])


# ---------------------------------------------------------
# SIKÇA SORULAN SORULAR
# (TEKNOFEST resmi "Yarışmalar" SSS içeriğinden derlenip kendi cümlelerimizle
#  özetlenmiştir: Başvuru Süreci, Takım Yapısı, Değerlendirme, Danışmanlık,
#  Destekler, Rapor Teslim Süreci)
# ---------------------------------------------------------
@st.cache_data(show_spinner=False)
def load_sss() -> list[dict]:
    """SSS verisini düz liste olarak döner: [{kategori, soru, cevap}, ...]."""
    if not SSS_PATH.exists():
        logger.error("SSS veri dosyası bulunamadı: %s", SSS_PATH)
        return []
    with open(SSS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def group_sss_by_category(sss_list: list[dict]) -> dict:
    """SSS listesini {kategori: [{soru, cevap}, ...]} biçiminde gruplar."""
    gruplanmis: dict = {}
    for item in sss_list:
        gruplanmis.setdefault(item["kategori"], []).append(item)
    return gruplanmis


def search_sss(sss_list: list[dict], query: str) -> list[dict]:
    """Soru veya cevap metninde basit anahtar kelime araması yapar."""
    query = query.strip().lower()
    if not query:
        return sss_list
    return [
        item for item in sss_list
        if query in item["soru"].lower() or query in item["cevap"].lower()
    ]


# ---------------------------------------------------------
# TARİH İŞLEMLERİ (artık hata fırlatmıyor, güvenli)
# ---------------------------------------------------------
def safe_parse_tarih(tarih_str: str) -> datetime | None:
    try:
        return datetime.strptime(tarih_str, "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        logger.warning("Geçersiz tarih formatı: %r", tarih_str)
        return None


def format_kalan_sure(hedef_dt: datetime) -> str:
    kalan = hedef_dt - datetime.now()
    gun = kalan.days
    saat = kalan.seconds // 3600
    dakika = (kalan.seconds // 60) % 60
    return f"{gun} Gün, {saat} Saat, {dakika} Dakika"


# ---------------------------------------------------------
# GEMINI DOĞRULAMA
# ---------------------------------------------------------
def validate_with_gemini(model, kategori: str, bilgi_turu: str, user_query: str, current_info_text: str) -> dict:
    """Gemini'ye sorguyu gönderir ve sonucu ayrıştırır.

    Önemli: eski versiyonda hata durumunda sessizce "is_relevant=True" dönülüyordu,
    bu da API çağrısı başarısız olduğunda kullanıcıya yanlışlıkla "doğrulanmış" bilgi
    gösterilmesine yol açıyordu. Artık hata açıkça işaretleniyor (error=True) ve
    arayüz buna göre kullanıcıyı bilgilendiriyor.
    """
    prompt = f"""
    Sen TEKNOFEST doğrulama asistanısın.

    Seçilen Yarışma: {kategori}
    Seçilen Konu Başlığı: {bilgi_turu}
    Kullanıcının Sorusu: {user_query}
    Veritabanı Bilgisi: {current_info_text}

    GÖREV:
    1. Kullanıcının sorusuna verilen bilgi metni içerisinden net yanıt ver.
    2. Soru seçilen konuyla alakasızsa 'is_relevant' değerini false yap.

    JSON Yanıt Ver:
    {{
        "is_relevant": true/false,
        "exact_sentence": "Net yanıt"
    }}
    """
    try:
        response = model.generate_content(
            prompt,
            generation_config={"response_mime_type": "application/json"},
        )
        res_json = json.loads(response.text)
        return {
            "error": False,
            "is_relevant": res_json.get("is_relevant", False),
            "exact_sentence": res_json.get("exact_sentence", ""),
        }
    except Exception as exc:  # noqa: BLE001 - kullanıcıya göstermeden önce logluyoruz
        logger.exception("Gemini doğrulama hatası: %s", exc)
        return {"error": True, "is_relevant": False, "exact_sentence": ""}


# ---------------------------------------------------------
# DOSYA YÜKLEME (artık gerçekten kaydediliyor)
# ---------------------------------------------------------
def save_uploaded_document(uploaded_file, kategori: str, yukleyen: str) -> Path:
    UPLOADS_DIR.mkdir(exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_kategori = re.sub(r"[^a-zA-Z0-9]+", "_", kategori)[:40]
    dest_path = UPLOADS_DIR / f"{timestamp}_{safe_kategori}_{uploaded_file.name}"
    with open(dest_path, "wb") as f:
        f.write(uploaded_file.getbuffer())

    _append_upload_log(dest_path.name, kategori, yukleyen)
    return dest_path


def _append_upload_log(filename: str, kategori: str, yukleyen: str) -> None:
    log_path = UPLOADS_DIR / "upload_log.json"
    entries = []
    if log_path.exists():
        try:
            entries = json.loads(log_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            entries = []
    entries.append({
        "dosya": filename,
        "kategori": kategori,
        "yukleyen": yukleyen,
        "tarih": datetime.now().isoformat(timespec="seconds"),
    })
    log_path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------
# DESTEK TALEPLERİ (artık gerçekten kalıcı, hardcoded değil)
# ---------------------------------------------------------
def load_support_tickets() -> list[dict]:
    if not TICKETS_PATH.exists():
        return []
    try:
        return json.loads(TICKETS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        logger.warning("support_tickets.json bozuk, boş liste ile devam ediliyor.")
        return []


def save_support_tickets(tickets: list[dict]) -> None:
    TICKETS_PATH.parent.mkdir(exist_ok=True)
    TICKETS_PATH.write_text(json.dumps(tickets, ensure_ascii=False, indent=2), encoding="utf-8")


def add_support_ticket(kategori: str, bilgi_turu: str, soru: str, kullanici: dict) -> None:
    tickets = load_support_tickets()
    tickets.append({
        "id": (tickets[-1]["id"] + 1) if tickets else 1,
        "kategori": kategori,
        "bilgi_turu": bilgi_turu,
        "soru": soru,
        "yarismaci": f"{kullanici.get('ad', '')} {kullanici.get('soyad', '')}".strip(),
        "email": kullanici.get("email", ""),
        "durum": "beklemede",
        "cevap": None,
        "olusturma_tarihi": datetime.now().isoformat(timespec="seconds"),
    })
    save_support_tickets(tickets)


def resolve_support_ticket(ticket_id: int, cevap: str) -> None:
    tickets = load_support_tickets()
    for t in tickets:
        if t["id"] == ticket_id:
            t["cevap"] = cevap
            t["durum"] = "yanitlandi"
            t["yanit_tarihi"] = datetime.now().isoformat(timespec="seconds")
    save_support_tickets(tickets)
