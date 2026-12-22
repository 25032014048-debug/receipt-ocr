import base64
import hashlib
import os
from datetime import date

import pandas as pd
import requests
import streamlit as st


st.set_page_config(
    page_title="Catat Nota | Receipt OCR",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="expanded",
)


def get_backend_url():
    try:
        configured = st.secrets.get("BACKEND_API_URL", "")
    except Exception:
        configured = ""
    return (configured or os.getenv("BACKEND_API_URL", "")).strip().rstrip("/")


def get_backend_token():
    try:
        configured = st.secrets.get("BACKEND_API_TOKEN", "")
    except Exception:
        configured = ""
    return configured or os.getenv("BACKEND_API_TOKEN", "")


BACKEND_URL = get_backend_url()
BACKEND_TOKEN = get_backend_token()
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

asset_path = os.path.join(os.path.dirname(__file__), "assets", "UMKM.jpeg")
if os.path.exists(asset_path):
    with open(asset_path, "rb") as image_file:
        background_image = "data:image/jpeg;base64," + base64.b64encode(image_file.read()).decode("ascii")
else:
    background_image = ""

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=DM+Sans:wght@400;500;600;700&family=Playfair+Display:wght@600;700&display=swap');
    :root { --ink:#172a23; --leaf:#175b45; --lime:#d8f36a; --paper:#f6f5ee; --muted:#75817a; --line:#dce1d8; --coral:#df755e; }
    .stApp { background:linear-gradient(rgba(246,245,238,.82),rgba(246,245,238,.92)); color:var(--ink); font-family:'DM Sans',sans-serif; }
    [data-testid="stMainBlockContainer"] { background:rgba(255,255,252,.92); border-radius:8px; padding:24px 28px 32px; margin-top:8px; box-shadow:0 12px 40px rgba(23,42,35,.08); }
    [data-testid="stHeader"] { background:transparent; }
    [data-testid="stSidebar"] { background:#e9ede4; border-right:1px solid var(--line); }
    [data-testid="stSidebar"] > div { padding-top:1.6rem; }
    [data-testid="stSidebar"] [data-testid="stRadio"] label { color:var(--ink) !important; }
    [data-testid="stSidebar"] [data-testid="stRadio"] label p { color:var(--ink) !important; }
    .brand { display:flex; align-items:center; gap:11px; margin:0 0 2.4rem; }
    .brand-mark { width:42px; height:42px; display:grid; place-items:center; background:var(--leaf); color:var(--lime); font-size:22px; border-radius:12px 12px 12px 3px; }
    .brand-name { font-family:'Playfair Display',serif; font-size:20px; font-weight:700; line-height:1; color:var(--ink); }
    .brand-sub { margin-top:5px; font:10px 'DM Mono',monospace; text-transform:uppercase; letter-spacing:1px; color:var(--muted); }
    .hero { display:flex; justify-content:space-between; align-items:flex-end; gap:24px; min-height:220px; padding:24px 28px 24px; border:1px solid rgba(23,42,35,.18); border-radius:8px; margin:0 0 28px; background-image:linear-gradient(90deg, rgba(246,245,238,.98) 0%, rgba(246,245,238,.90) 48%, rgba(246,245,238,.20) 100%),url('__BACKGROUND_IMAGE__'); background-size:cover; background-position:center 58%; box-shadow:0 10px 30px rgba(23,42,35,.10); }
    .hero > div:first-child { flex:1; min-width:0; }
    .eyebrow { color:var(--leaf); font:11px 'DM Mono',monospace; letter-spacing:1.5px; text-transform:uppercase; margin-bottom:12px; }
    .hero h1 { font:600 40px/1.05 'Playfair Display',Georgia,serif; letter-spacing:0; color:var(--ink); margin:0; }
    .hero p { color:var(--muted); max-width:490px; margin:12px 0 0; font-size:15px; }
    .hero-stamp { min-width:118px; text-align:center; border:1px solid #bbc6b8; padding:14px 18px; transform:rotate(3deg); color:var(--leaf); font:11px/1.5 'DM Mono',monospace; text-transform:uppercase; }
    .section-label { color:var(--muted); font:11px 'DM Mono',monospace; text-transform:uppercase; letter-spacing:1.2px; margin:0 0 13px; }
    .upload-box { background:#fff; border:1px dashed #9ba99b; border-radius:4px; padding:20px; }
    [data-testid="stMetric"] { background:#fff; border:1px solid var(--line); padding:15px 17px; border-radius:3px; }
    [data-testid="stMetricLabel"] { color:var(--muted); font:11px 'DM Mono',monospace; text-transform:uppercase; }
    [data-testid="stMetricValue"] { color:var(--ink); font-family:'DM Mono',monospace; }
    .confidence-note { padding:11px 14px; background:#fff4d5; border-left:3px solid #d5a92c; color:#57461d; font-size:13px; margin:10px 0 18px; }
    .small-note { color:var(--muted); font-size:12px; }
    .stButton > button[kind="primary"] { background:var(--leaf); border:1px solid var(--leaf); color:#fff; border-radius:3px; font-weight:600; }
    .stButton > button[kind="primary"]:hover { background:#104632; border-color:#104632; }
    .stButton > button, .stDownloadButton > button { border-radius:3px; }
    div[data-testid="stTextInput"] input, div[data-testid="stNumberInput"] input { border-radius:3px; }
    [data-testid="stDataFrame"] { border:1px solid var(--line); }
    hr { border-color:var(--line); }
    footer { display:none; }
    @media (max-width:900px) { .hero-stamp { display:none; } }
    @media (max-width:700px) { .hero { align-items:flex-start; } .hero h1 { font-size:34px; } .hero-stamp { display:none; } }
    </style>
    """.replace("__BACKGROUND_IMAGE__", background_image),
    unsafe_allow_html=True,
)


def api_request(path, method="get", **kwargs):
    if not BACKEND_URL:
        raise RuntimeError("URL backend belum dikonfigurasi.")
    headers = kwargs.pop("headers", {})
    if BACKEND_TOKEN:
        headers["Authorization"] = f"Bearer {BACKEND_TOKEN}"
    response = requests.request(method, f"{BACKEND_URL}{path}", headers=headers, timeout=120, **kwargs)
    if not response.ok:
        try:
            message = response.json().get("detail", response.text)
        except ValueError:
            message = response.text
        raise RuntimeError(f"Backend mengembalikan HTTP {response.status_code}: {message}")
    return response


def rupiah(value):
    if value is None or value == "":
        return "-"
    return f"Rp {float(value):,.0f}".replace(",", ".")


def parse_amount(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    amount = "".join(char for char in str(value) if char.isdigit() or char in ".,")
    if not amount:
        return None
    if "." in amount and "," in amount:
        decimal = "." if amount.rfind(".") > amount.rfind(",") else ","
        grouping = "," if decimal == "." else "."
        amount = amount.replace(grouping, "").replace(decimal, ".")
    elif "." in amount or "," in amount:
        separator = "." if "." in amount else ","
        parts = amount.split(separator)
        if len(parts) > 2 or (len(parts[1]) == 3 and len(parts[0]) <= 3):
            amount = "".join(parts)
        else:
            amount = f"{parts[0]}.{parts[1]}"
    return float(amount)


def render_header(section):
    st.markdown(
        f"""
        <div class="hero">
          <div><div class="eyebrow">CATAT NOTA / {section}</div>
          <h1>Belanja tercatat.<br>Bisnis lebih terukur.</h1>
          <p>Ubah foto struk menjadi catatan transaksi yang rapi, siap diperiksa dan disimpan.</p></div>
          <div class="hero-stamp">BUKTI<br>TRANSAKSI<br>NO. 001</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


with st.sidebar:
    st.markdown(
        '<div class="brand"><div class="brand-mark">▤</div><div><div class="brand-name">Catat Nota</div><div class="brand-sub">Receipt ledger · ID</div></div></div>',
        unsafe_allow_html=True,
    )
    page = st.radio("MENU", ["Baca nota", "Riwayat transaksi"], label_visibility="visible")
    st.divider()
    if BACKEND_URL:
        try:
            api_request("/healthz")
            st.success("Backend tersambung")
        except requests.RequestException:
            st.error("Backend tidak merespons")
        except RuntimeError as error:
            st.error(str(error))
    else:
        st.warning("Atur BACKEND_API_URL untuk menghubungkan OCR.")
    st.markdown('<p class="small-note">Foto diproses oleh layanan OCR milik proyek ini.</p>', unsafe_allow_html=True)


if page == "Baca nota":
    render_header("INPUT")
    if not BACKEND_URL:
        st.info("Tambahkan `BACKEND_API_URL` di Streamlit Cloud → App settings → Secrets. Contoh: `BACKEND_API_URL = \"https://api-domain-anda\"`.")

    upload_col, preview_col = st.columns([0.85, 1.15], gap="large")
    with upload_col:
        st.markdown('<div class="section-label">01 / Unggah bukti belanja</div>', unsafe_allow_html=True)
        uploaded = st.file_uploader("Pilih foto nota", type=["jpg", "jpeg", "png"], label_visibility="collapsed")
        upload_signature = hashlib.sha256(uploaded.getvalue()).hexdigest() if uploaded else None
        if upload_signature != st.session_state.get("upload_signature"):
            st.session_state.pop("ocr_result", None)
            st.session_state.pop("upload_signature", None)
        st.markdown('<p class="small-note">JPG atau PNG · Maksimal 10 MB</p>', unsafe_allow_html=True)
        if uploaded and uploaded.size > MAX_UPLOAD_BYTES:
            st.error("Ukuran foto melebihi batas 10 MB.")
            uploaded = None
        if uploaded:
            if st.button("Baca dengan OCR", type="primary", use_container_width=True, disabled=not BACKEND_URL):
                try:
                    with st.spinner("Membaca tulisan pada nota..."):
                        result = api_request(
                            "/api/ocr",
                            method="post",
                            files={"file": (uploaded.name, uploaded.getvalue(), uploaded.type)},
                        ).json()
                    st.session_state["ocr_result"] = result
                    st.session_state["upload_signature"] = upload_signature
                    st.rerun()
                except (requests.RequestException, RuntimeError, ValueError) as error:
                    st.error(f"Gagal membaca nota: {error}")

    with preview_col:
        st.markdown('<div class="section-label">02 / Pratinjau foto</div>', unsafe_allow_html=True)
        if uploaded:
            st.image(uploaded, use_container_width=True)
        else:
            st.markdown('<div class="upload-box">Pilih foto nota untuk melihat pratinjau di sini.</div>', unsafe_allow_html=True)

    result = st.session_state.get("ocr_result")
    if result and st.session_state.get("upload_signature") == upload_signature:
        st.divider()
        render_header("PERIKSA")
        fields = result.get("fields", {})
        low_fields = result.get("low_confidence", [])
        if low_fields:
            st.markdown(
                '<div class="confidence-note">Ada bagian yang perlu diperiksa ulang. Cocokkan nilai dengan foto sebelum menyimpan.</div>',
                unsafe_allow_html=True,
            )

        store_col, date_col, total_col = st.columns([1.3, 1, 1])
        with store_col:
            store = st.text_input("Nama toko", value=fields.get("store", {}).get("value") or "")
        with date_col:
            receipt_date = st.text_input("Tanggal (YYYY-MM-DD)", value=fields.get("date", {}).get("value") or "")
        with total_col:
            initial_total = fields.get("total", {}).get("value")
            total_text = st.text_input("Total belanja", value="" if initial_total is None else str(initial_total))

        item_rows = fields.get("items", [])
        item_frame = pd.DataFrame(
            [{"Nama item": item.get("name", ""), "Jumlah": item.get("qty", 1), "Harga": item.get("price", 0)} for item in item_rows],
            columns=["Nama item", "Jumlah", "Harga"],
        )
        st.markdown('<div class="section-label">Rincian item</div>', unsafe_allow_html=True)
        edited_items = st.data_editor(
            item_frame,
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            column_config={
                "Nama item": st.column_config.TextColumn("Nama item", required=True),
                "Jumlah": st.column_config.NumberColumn("Jumlah", min_value=0.01, step=1),
                "Harga": st.column_config.NumberColumn("Harga (Rp)", min_value=0, step=500, format="%d"),
            },
            key=f"receipt_items_editor_{upload_signature}",
        )
        if edited_items.empty:
            item_sum = 0
        else:
            item_sum = pd.to_numeric(edited_items["Harga"], errors="coerce").fillna(0).sum()
        st.caption(f"Jumlah harga item: {rupiah(item_sum)}")

        save_col, clear_col = st.columns([1, 5])
        with save_col:
            if st.button("Simpan nota", type="primary", use_container_width=True):
                try:
                    parsed_date = date.fromisoformat(receipt_date).isoformat() if receipt_date else None
                    parsed_total = parse_amount(total_text)
                    items = []
                    for row in edited_items.to_dict("records"):
                        name = str(row.get("Nama item", "")).strip()
                        if name:
                            items.append({
                                "name": name,
                                "qty": parse_amount(row.get("Jumlah")) or 1,
                                "price": parse_amount(row.get("Harga")) or 0,
                            })
                    api_request(
                        "/api/receipts",
                        method="post",
                        json={"store": store.strip(), "date": parsed_date, "total": parsed_total, "items": items},
                    )
                    st.session_state.pop("ocr_result", None)
                    st.session_state.pop("upload_signature", None)
                    st.success("Nota berhasil disimpan.")
                    st.rerun()
                except ValueError:
                    st.error("Tanggal harus menggunakan format YYYY-MM-DD dan merupakan tanggal yang valid.")
                except (requests.RequestException, RuntimeError, TypeError) as error:
                    st.error(f"Nota belum tersimpan: {error}")

elif page == "Riwayat transaksi":
    render_header("ARSIP")
    if not BACKEND_URL:
        st.info("Konfigurasikan `BACKEND_API_URL` untuk melihat riwayat transaksi.")
    else:
        try:
            receipts = api_request("/api/receipts").json()
            today_total = sum(float(row.get("total") or 0) for row in receipts)
            metric_a, metric_b, metric_c = st.columns(3)
            metric_a.metric("Nota tersimpan", len(receipts))
            metric_b.metric("Akumulasi nilai", rupiah(today_total))
            metric_c.metric("Transaksi terbaru", receipts[0].get("date") or "-")
            st.markdown('<div class="section-label">Semua transaksi</div>', unsafe_allow_html=True)
            if receipts:
                history = pd.DataFrame([
                    {
                        "Tanggal": row.get("date") or "-",
                        "Toko": row.get("store") or "-",
                        "Item": len(row.get("items") or []),
                        "Total": rupiah(row.get("total")),
                    }
                    for row in receipts
                ])
                st.dataframe(history, use_container_width=True, hide_index=True)
                csv_response = api_request("/api/receipts/export.csv")
                st.download_button(
                    "Unduh rekap CSV",
                    data=csv_response.content,
                    file_name="rekap-nota.csv",
                    mime="text/csv",
                    type="primary",
                )
            else:
                st.info("Belum ada nota tersimpan. Mulai dengan membaca foto nota pertama.")
        except (requests.RequestException, RuntimeError, ValueError) as error:
            st.error(f"Riwayat belum dapat dimuat: {error}")