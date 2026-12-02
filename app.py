"""
KeraMine Analysis Lab — Aplikasi Streamlit Interaktif (Fase 6.3, UI polish)
Multi-Level Association Rule Mining & Real-Time n8n/Supabase Monitor
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx
import networkx as nx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from i18n import inject_theme_css, t

st.set_page_config(
    page_title="KeraMine Analysis Lab",
    page_icon="K",
    layout="wide",
    initial_sidebar_state="expanded",
)

def find_root() -> Path:
    """Naik dari lokasi app.py sampai ketemu folder yang memuat data/clean."""
    here = Path(__file__).resolve().parent
    for p in [here, *here.parents, Path.cwd(), *Path.cwd().parents]:
        if (p / "data" / "clean").is_dir():
            return p
    return here.parent


ROOT_DIR = find_root()
CLEAN_DIR = ROOT_DIR / "data" / "clean"
ENV_PATH = ROOT_DIR / ".env"


# =============================================================================
# KONFIGURASI (urutan prioritas: env var -> .env -> st.secrets)
# Supaya aman dipakai lokal maupun saat deploy ke Streamlit Community Cloud.
# =============================================================================
def load_env_map() -> dict[str, str]:
    env: dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


ENV = load_env_map()


def cfg(key: str, default: str = "") -> str:
    if os.environ.get(key):
        return os.environ[key]
    if ENV.get(key):
        return ENV[key]
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return default


SUPABASE_REST = cfg("SUPABASE_REST_URL").rstrip("/")
SUPABASE_PUB_KEY = cfg("SUPABASE_PUBLISHABLE_KEY")
FASTAPI_BASE = cfg("FASTAPI_URL") or f"http://127.0.0.1:{cfg('FASTAPI_PORT', '8001')}"
N8N_WEBHOOK_URL = cfg("N8N_WEBHOOK_URL") or f"http://127.0.0.1:{cfg('N8N_PORT', '5678')}/webhook/keramine-ingest"


# =============================================================================
# LOADER DATA
# =============================================================================
def as_list(x: Any) -> list:
    """Normalisasi kolom antecedents/consequents (list, string JSON, atau string biasa)."""
    if isinstance(x, (list, tuple)):
        return list(x)
    if isinstance(x, str):
        try:
            v = json.loads(x)
            return v if isinstance(v, list) else [str(v)]
        except Exception:
            return [x]
    return []


@st.cache_data(show_spinner=False)
def load_local_transactions() -> pd.DataFrame:
    return pd.read_csv(CLEAN_DIR / "transactions_clean.csv")


@st.cache_data(show_spinner=False)
def load_local_returns() -> pd.DataFrame:
    return pd.read_csv(CLEAN_DIR / "returns_log.csv")


def _load_json(name: str) -> Any:
    return json.loads((CLEAN_DIR / name).read_text(encoding="utf-8"))


@st.cache_data(show_spinner=False)
def load_audit_summary() -> dict[str, Any]:
    return _load_json("cleaning_audit_summary.json")


@st.cache_data(show_spinner=False)
def load_bench_summary() -> dict[str, Any]:
    return _load_json("sota_benchmark_summary.json")


@st.cache_data(show_spinner=False)
def load_temporal_eval() -> dict[str, Any]:
    return _load_json("temporal_eval_report.json")


@st.cache_data(show_spinner=False)
def load_fixture() -> dict[str, Any]:
    return _load_json("arm_fixture.json")


@st.cache_data(show_spinner=False)
def load_store_profiles() -> list[dict[str, Any]]:
    return _load_json("store_profiles.json")


@st.cache_data(show_spinner=False)
def load_local_rules() -> pd.DataFrame:
    df_r = pd.read_csv(CLEAN_DIR / "mined_rules_catalog.csv")
    df_r["antecedents_list"] = df_r["antecedents"].apply(as_list)
    df_r["consequents_list"] = df_r["consequents"].apply(as_list)
    return df_r


def fetch_supabase_table(table: str, params: dict[str, str]) -> list[dict] | None:
    if not SUPABASE_REST or not SUPABASE_PUB_KEY:
        return None
    try:
        headers = {"apikey": SUPABASE_PUB_KEY, "Authorization": f"Bearer {SUPABASE_PUB_KEY}"}
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(f"{SUPABASE_REST}/{table}", params=params, headers=headers)
            resp.raise_for_status()
            return resp.json()
    except Exception:
        return None


def fetch_rules_live_or_local(use_live: bool) -> tuple[pd.DataFrame, str]:
    if use_live:
        rows = fetch_supabase_table(
            "keramine_rules",
            {"select": "*", "order": "is_significant.desc,utility_score.desc,lift.desc", "limit": "1000"},
        )
        if rows:
            df_r = pd.DataFrame(rows)
            df_r["antecedents_list"] = df_r["antecedents"].apply(as_list)
            df_r["consequents_list"] = df_r["consequents"].apply(as_list)
            return df_r, "Supabase Cloud (Live)"
    return load_local_rules(), "Artefak Lokal (data/clean)"


# =============================================================================
# TAMPILAN: CSS tambahan di atas tema dari i18n.py + helper komponen
# =============================================================================
def inject_polish_css(tk: dict[str, str]) -> None:
    css = """
<style>
.block-container { padding-top: 4.5rem !important; padding-bottom: 3rem; max-width: 1400px; }
footer { visibility: hidden; }

/* Hero */
.km-hero {
    background: linear-gradient(120deg, __PRIMARY__ 0%, __ACCENT__ 140%);
    border-radius: 18px; padding: 26px 30px; margin-bottom: 18px; color: #ffffff;
}
.km-hero h1 { color: #ffffff !important; font-size: 1.6rem !important; line-height: 1.3 !important; margin: 0 0 6px 0; padding: 0 !important; }
.km-hero p  { color: rgba(255,255,255,.88); margin: 0 0 14px 0; font-size: .95rem; }
.km-chip {
    display: inline-block; padding: 4px 12px; margin: 0 6px 4px 0; border-radius: 999px;
    background: rgba(255,255,255,.18); border: 1px solid rgba(255,255,255,.28);
    color: #ffffff; font-size: .78rem;
}

/* Kartu & KPI */
.km-card {
    background: __SURFACE__; border: 1px solid __BORDER__; border-radius: 14px;
    padding: 14px 16px; margin-bottom: 10px; color: __TEXT__;
    box-shadow: 0 1px 2px rgba(0,0,0,.04);
}
.km-kpi { border-left: 4px solid __PRIMARY__; min-height: 132px; }
.km-kpi-label { font-size: .8rem; color: __MUTED__; margin-bottom: 2px; text-transform: none !important; letter-spacing: 0 !important; }
.km-kpi-value { font-size: 1.3rem; font-weight: 700; color: __TEXT__; line-height: 1.25; }
.km-kpi-sub   { font-size: .74rem; color: __MUTED__; margin-top: 4px; }

/* Judul seksi */
.km-section { border-left: 4px solid __ACCENT__; padding-left: 10px; margin: 6px 0 10px 0;
    font-weight: 600; font-size: 1.02rem; color: __TEXT__; }

/* Badge */
.km-badge-sig, .km-badge-exp, .km-badge-pop {
    display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: .72rem; font-weight: 600;
}
.km-badge-sig { background: rgba(16,163,127,.15); color: #0b8f6c; }
.km-badge-exp { background: rgba(245,158,11,.16); color: #b26a00; }
.km-badge-pop { background: rgba(99,102,241,.15); color: #4f52c9; }

/* Tab */
.stTabs [data-baseweb="tab-list"] { gap: 4px; border-bottom: 1px solid __BORDER__; }
.stTabs [data-baseweb="tab"] { padding: 10px 14px; font-weight: 600; border-radius: 8px 8px 0 0; }
.stTabs [aria-selected="true"] { color: __PRIMARY__ !important; }
.stTabs [data-baseweb="tab-highlight"] { background-color: __PRIMARY__ !important; height: 3px; }

/* Tabel, sidebar, tombol */
[data-testid="stDataFrame"] { border: 1px solid __BORDER__; border-radius: 12px; overflow: hidden; }
[data-testid="stSidebar"] { border-right: 1px solid __BORDER__; }
.stButton > button, .stFormSubmitButton > button { border-radius: 10px; font-weight: 600; }
[data-testid="stMetric"] { background: __SURFACE__; border: 1px solid __BORDER__; border-radius: 12px; padding: 12px 14px; }
details { border-radius: 10px !important; }
</style>
"""
    repl = {
        "__PRIMARY__": tk["primary"],
        "__ACCENT__": tk["accent"],
        "__SURFACE__": tk["surface"],
        "__TEXT__": tk["text"],
        "__MUTED__": tk["text_muted"],
        "__BORDER__": tk.get("border", "rgba(120,120,120,.25)"),
    }
    for k, v in repl.items():
        css = css.replace(k, v)
    st.markdown(css, unsafe_allow_html=True)


def section(title: str) -> None:
    st.markdown(f'<div class="km-section">{title}</div>', unsafe_allow_html=True)


def style_fig(fig: go.Figure, tk: dict[str, str], height: int | None = None) -> go.Figure:
    fig.update_layout(
        template=tk["plotly_template"],
        paper_bgcolor=tk["surface"],
        plot_bgcolor=tk["surface"],
        font=dict(color=tk["text"], size=12),
        title=dict(font=dict(size=15), x=0.01, xanchor="left"),
        margin=dict(l=16, r=16, t=90, b=16),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, title_text=""),
        hoverlabel=dict(font_size=12),
    )
    if height:
        fig.update_layout(height=height)
    return fig


def build_plotly_network(df_rules: pd.DataFrame, tk: dict[str, str], max_edges: int = 25) -> go.Figure:
    sub = df_rules.sort_values(by=["utility_score", "lift"], ascending=False).head(max_edges)
    G = nx.DiGraph()
    for _, r in sub.iterrows():
        G.add_edge(
            r["antecedents_str"],
            r["consequents_str"],
            lift=float(r["lift"]),
            conf=float(r["confidence"]),
            zhang=float(r["zhang_metric"]),
            dus=float(r["avg_qty_dus"]),
            sig=bool(r["is_significant"]),
        )

    pos = nx.spring_layout(G, seed=42, k=1.35)
    fig = go.Figure()

    # Garis berarah (panah) + titik hover di tengah tiap edge
    mid_x, mid_y, mid_txt = [], [], []
    for u, v, d in G.edges(data=True):
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        color = tk["accent"] if d["sig"] else tk["text_muted"]
        fig.add_annotation(
            x=x1, y=y1, ax=x0, ay=y0, xref="x", yref="y", axref="x", ayref="y",
            showarrow=True, arrowhead=3, arrowsize=1.1,
            arrowwidth=max(1.2, min(4.5, d["lift"] * 0.7)), arrowcolor=color,
            standoff=12, opacity=0.7,
        )
        mid_x.append((x0 + x1) / 2)
        mid_y.append((y0 + y1) / 2)
        mid_txt.append(
            f"<b>{u} → {v}</b><br>Confidence: {d['conf']*100:.1f}% | Lift: {d['lift']:.2f}x<br>"
            f"Zhang: {d['zhang']:+.3f} | Avg Volume: {d['dus']:.1f} DUS"
        )
    fig.add_trace(
        go.Scatter(x=mid_x, y=mid_y, mode="markers", marker=dict(size=14, opacity=0),
                   hovertext=mid_txt, hoverinfo="text", showlegend=False)
    )

    nodes = list(G.nodes())
    fig.add_trace(
        go.Scatter(
            x=[pos[n][0] for n in nodes],
            y=[pos[n][1] for n in nodes],
            mode="markers+text",
            text=nodes,
            textposition="top center",
            textfont=dict(size=11),
            hovertext=[f"<b>{n}</b><br>Koneksi aturan: {G.degree(n)}" for n in nodes],
            hoverinfo="text",
            marker=dict(size=[16 + G.degree(n) * 4 for n in nodes], color=tk["primary"],
                        line=dict(width=1.5, color=tk["surface"])),
            showlegend=False,
        )
    )
    style_fig(fig, tk, height=500)
    fig.update_layout(
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        title="Jaringan asosiasi (panah warna aksen = lolos uji Fisher p < 0,05)",
    )
    return fig


def kpi_card(label: str, value: str, sub: str) -> str:
    return (
        f'<div class="km-card km-kpi"><div class="km-kpi-label">{label}</div>'
        f'<div class="km-kpi-value">{value}</div><div class="km-kpi-sub">{sub}</div></div>'
    )


# =============================================================================
# MAIN
# =============================================================================
def main() -> None:
    with st.sidebar:
        st.markdown("### KeraMine Analysis Lab")
        c1, c2 = st.columns(2)
        with c1:
            lang = st.selectbox("Bahasa", ["id", "en"], format_func=lambda x: "ID" if x == "id" else "EN")
        with c2:
            theme = st.selectbox(
                "Tema", ["light", "dark"],
                format_func=lambda x: "Terang" if x == "light" else "Gelap",
            )
        tokens = inject_theme_css(theme)
        inject_polish_css(tokens)

        st.markdown("---")
        st.markdown("**Sumber data**")
        use_live_sb = st.toggle("Baca rules live dari Supabase", value=True)

        st.markdown("**Filter rules**")
        basket_filter = st.selectbox(
            "Unit keranjang (basket)", ["store_month", "store_week"],
            format_func=lambda x: "Toko + Bulan (utama)" if x == "store_month" else "Toko + Minggu (taktis)",
        )
        level_filter = st.selectbox(
            "Level hierarki item", ["SERI", "MERK_UKURAN", "MERK", "UKURAN", "NAMABARA"], index=0
        )
        only_sig = st.checkbox("Hanya lolos Fisher (p < 0,05)", value=False)
        only_fdr = st.checkbox("Hanya lolos FDR-BH (q < 0,10)", value=False)
        min_lift = st.slider("Minimum Lift", 0.5, 6.0, 1.0, 0.1)
        min_zhang = st.slider("Minimum Zhang's Metric", -0.5, 0.9, 0.0, 0.05)

        st.markdown("---")
        with st.expander("Tautan ekosistem"):
            st.markdown("- Laravel Portal B2B: `http://127.0.0.1:8000`")
            st.markdown("- n8n Editor: `http://localhost:5678`")

    # ---------- Muat data ----------
    required_files = [
        "transactions_clean.csv", "returns_log.csv", "mined_rules_catalog.csv",
        "cleaning_audit_summary.json", "sota_benchmark_summary.json",
        "temporal_eval_report.json", "arm_fixture.json", "store_profiles.json",
    ]
    missing = [f for f in required_files if not (CLEAN_DIR / f).exists()]
    if missing:
        st.error(
            f"{len(missing)} file belum ada di `{CLEAN_DIR}`:\n\n" + "\n".join(f"- `{f}`" for f in missing)
            + "\n\nUpload file tersebut ke folder `data/clean/` di GitHub, lalu reboot app."
        )
        st.stop()

    try:
        df_tx = load_local_transactions()
        df_ret = load_local_returns()
        audit = load_audit_summary()
        bench = load_bench_summary()
        temporal = load_temporal_eval()
        fixture = load_fixture()
        profiles = load_store_profiles()
    except FileNotFoundError as exc:
        st.error(f"File data tidak ditemukan: `{exc.filename}`. Pastikan folder `data/clean/` ada di repo.")
        st.stop()

    df_rules_all, rules_source = fetch_rules_live_or_local(use_live_sb)

    # ---------- Hero ----------
    st.markdown(
        f'<div class="km-hero"><h1>{t("title", lang)}</h1><p>{t("subtitle", lang)}</p>'
        f'<span class="km-chip">Sumber: {rules_source}</span>'
        f'<span class="km-chip">Basket: {basket_filter}</span>'
        f'<span class="km-chip">Level: {level_filter}</span></div>',
        unsafe_allow_html=True,
    )

    # ---------- Filter rules ----------
    mask = (
        (df_rules_all["basket_type"] == basket_filter)
        & (df_rules_all["item_level"] == level_filter)
        & (df_rules_all["lift"] >= min_lift)
        & (df_rules_all["zhang_metric"] >= min_zhang)
    )
    if only_sig:
        mask &= df_rules_all["is_significant"].astype(bool)
    if only_fdr and "q_value_bh" in df_rules_all.columns:
        mask &= df_rules_all["q_value_bh"] < 0.10
    df_filtered = df_rules_all.loc[mask].copy()

    # ---------- KPI ----------
    has_rules = not df_filtered.empty
    kpis = [
        ("Transaksi positif", f"{len(df_tx):,}", f"+{len(df_ret)} baris QTY=0 dipisah"),
        ("Total volume kardus", f"{int(df_tx['qty'].sum()):,} DUS", f"Rata-rata {audit['avg_qty_dus_per_line']} DUS/baris"),
        ("Keranjang utama", "3,949 Toko-Bulan", "92,53% multi-item (vs NOTA 0,01%)"),
        ("Rules terfilter", f"{len(df_filtered)}", f"Dari {len(df_rules_all)} total"),
        (
            "Zhang maksimum",
            f"{df_filtered['zhang_metric'].max():+.3f}" if has_rules else "—",
            f"Lift maksimum {df_filtered['lift'].max():.2f}x" if has_rules else "Longgarkan filter di sidebar",
        ),
    ]
    for col, (lbl, val, sub) in zip(st.columns(5), kpis):
        col.markdown(kpi_card(lbl, val, sub), unsafe_allow_html=True)

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [t("tab_eda", lang), t("tab_explorer", lang), t("tab_rec", lang), t("tab_sota", lang), t("tab_live", lang)]
    )

    # =========================================================================
    # TAB 1: EDA & AUDIT FORENSIK
    # =========================================================================
    with tab1:
        section("Audit granularitas keranjang & distribusi B2B keramik")
        df_gran = pd.DataFrame(audit["basket_granularity_comparison"])
        c_left, c_right = st.columns(2)
        with c_left:
            fig_gran = px.bar(
                df_gran, x="definisi_keranjang", y="rasio_multi_item_pct", text="rasio_multi_item_pct",
                color="rasio_multi_item_pct", color_continuous_scale="Viridis",
                title="Rasio multi-item (≥ 2 produk) per definisi keranjang",
            )
            fig_gran.update_traces(texttemplate="%{text:.2f}%", textposition="outside")
            fig_gran.update_layout(yaxis_range=[0, 115], coloraxis_showscale=False)
            st.plotly_chart(style_fig(fig_gran, tokens), width="stretch")
        with c_right:
            size_df = df_tx.groupby("ukuran", as_index=False)["qty"].sum().sort_values("qty", ascending=True)
            fig_size = px.bar(
                size_df, x="qty", y="ukuran", orientation="h", text="qty",
                title="Volume distribusi kardus (DUS) per ukuran",
                color_discrete_sequence=[tokens["primary"]],
            )
            fig_size.update_traces(texttemplate="%{text:,}", textposition="outside")
            st.plotly_chart(style_fig(fig_size, tokens), width="stretch")

        c_pof, c_ret = st.columns(2)
        with c_pof:
            section("Ringkasan kinerja 4 tenaga penjual (POF)")
            st.dataframe(pd.DataFrame(audit["pof_summary"]), width="stretch", hide_index=True)
        with c_ret:
            section(f"Log retur / nol (QTY = 0): {len(df_ret)} baris")
            st.dataframe(
                df_ret[["tgl", "nota", "nama_toko", "namabara", "merk_clean", "pof"]].head(10),
                width="stretch", hide_index=True,
            )

    # =========================================================================
    # TAB 2: RULE EXPLORER & NETWORK
    # =========================================================================
    with tab2:
        section(f"Eksplorasi rules: {basket_filter} | level {level_filter}")
        if df_filtered.empty:
            st.warning("Tidak ada aturan yang memenuhi filter. Turunkan Minimum Lift atau matikan filter ketat di sidebar.")
        else:
            n_rules = len(df_filtered)
            if n_rules > 5:
                max_edges = st.slider(
                    "Jumlah edge maksimum di network graph", 5, min(60, n_rules), min(25, n_rules)
                )
            else:
                max_edges = n_rules

            c_g1, c_g2 = st.columns([1.15, 1])
            with c_g1:
                st.plotly_chart(build_plotly_network(df_filtered, tokens, max_edges=max_edges), width="stretch")
            with c_g2:
                df_sc = df_filtered.assign(
                    support_pct=df_filtered["support"] * 100,
                    confidence_pct=df_filtered["confidence"] * 100,
                    avg_qty_dus=df_filtered["avg_qty_dus"].fillna(0).clip(lower=0),
                )
                fig_sc = px.scatter(
                    df_sc, x="support_pct", y="confidence_pct", color="zhang_metric", size="avg_qty_dus",
                    hover_name="antecedents_str",
                    hover_data={"consequents_str": True, "lift": ":.2f", "p_value_fisher": ":.4g",
                                "support_pct": False, "confidence_pct": False},
                    color_continuous_scale="Tealgrn",
                    labels={"support_pct": "Support (%)", "confidence_pct": "Confidence (%)", "zhang_metric": "Zhang"},
                    title="Support vs Confidence (warna = Zhang, ukuran = rata-rata DUS)",
                )
                st.plotly_chart(style_fig(fig_sc, tokens, height=500), width="stretch")

            cols_disp = [
                "antecedents_str", "consequents_str", "n_ab", "support", "confidence", "lift",
                "zhang_metric", "kulczynski", "avg_qty_dus", "utility_score",
                "p_value_fisher", "q_value_bh", "is_significant",
            ]
            df_show = df_filtered[cols_disp].sort_values(
                by=["is_significant", "utility_score", "lift"], ascending=[False, False, False]
            )
            st.dataframe(
                df_show, width="stretch", hide_index=True,
                column_config={
                    "support": st.column_config.NumberColumn(format="%.4f"),
                    "confidence": st.column_config.NumberColumn(format="%.3f"),
                    "lift": st.column_config.NumberColumn(format="%.2f"),
                    "zhang_metric": st.column_config.NumberColumn("zhang", format="%.3f"),
                    "kulczynski": st.column_config.NumberColumn(format="%.3f"),
                    "avg_qty_dus": st.column_config.NumberColumn(format="%.1f"),
                    "utility_score": st.column_config.NumberColumn(format="%.3f"),
                    "p_value_fisher": st.column_config.NumberColumn(format="%.4g"),
                    "q_value_bh": st.column_config.NumberColumn(format="%.4g"),
                    "is_significant": st.column_config.CheckboxColumn("signifikan"),
                },
            )
            st.download_button(
                "Unduh rules terfilter (CSV)",
                df_show.to_csv(index=False).encode("utf-8"),
                file_name=f"keramine_rules_{basket_filter}_{level_filter}.csv",
                mime="text/csv",
            )

    # =========================================================================
    # TAB 3: REKOMENDASI & KONTINGENSI 2x2
    # =========================================================================
    with tab3:
        section("Rekomendasi bundling B2B & tabel kontingensi 2×2")
        prof_map = {p["nama_toko"]: p for p in profiles}
        col_s1, col_s2 = st.columns(2)

        item_col_map = {
            "MERK": "merk_clean", "UKURAN": "ukuran", "MERK_UKURAN": "merk_ukuran",
            "SERI": "seri", "NAMABARA": "namabara",
        }
        icol = item_col_map[level_filter]

        with col_s1:
            sel_store = st.selectbox(f"Pilih toko pelanggan B2B ({len(prof_map)} toko)", sorted(prof_map.keys()))
            st_prof = prof_map[sel_store]
            st.info(
                f"**{sel_store}** | Sales dominan (POF): **{st_prof['dominant_pof']}** | "
                f"Keranjang bulanan: **{st_prof['total_baskets_month']}** | "
                f"Total order: **{int(st_prof['total_qty_dus']):,} DUS**"
            )

        if icol not in df_tx.columns:
            st.warning(f"Kolom `{icol}` tidak ada di data transaksi, rekomendasi level {level_filter} tidak tersedia.")
        else:
            with col_s2:
                all_items_lv = sorted(df_tx[icol].astype(str).unique().tolist())
                default_item = "DIEGO" if "DIEGO" in all_items_lv else all_items_lv[0]
                sel_item = st.selectbox(
                    f"Pilih item pemicu ({level_filter})", all_items_lv, index=all_items_lv.index(default_item)
                )

            sub_lv = df_rules_all[
                (df_rules_all["basket_type"] == basket_filter) & (df_rules_all["item_level"] == level_filter)
            ].copy()
            matched = sub_lv[sub_lv["antecedents_list"].apply(lambda a: sel_item in a)].sort_values(
                by=["is_significant", "utility_score", "lift"], ascending=[False, False, False]
            )

            section(f"Paket pasangan untuk {sel_item}")
            shown = {sel_item}
            rec_count = 0
            for _, r in matched.head(5).iterrows():
                for cons in r["consequents_list"]:
                    if cons in shown:
                        continue
                    shown.add(cons)
                    rec_count += 1
                    badge = (
                        '<span class="km-badge-sig">Significant rule (Fisher p &lt; 0,05)</span>'
                        if r["is_significant"]
                        else '<span class="km-badge-exp">Exploratory rule</span>'
                    )
                    st.markdown(
                        f'<div class="km-card"><b>#{rec_count} &nbsp;Tawarkan: {cons}</b> &nbsp; {badge}<br>'
                        f'<small>Confidence <b>{r["confidence"]*100:.1f}%</b> &bull; Lift <b>{r["lift"]:.2f}x</b> &bull; '
                        f'Zhang <b>{r["zhang_metric"]:+.3f}</b> &bull; Rata-rata <b>{r["avg_qty_dus"]:.1f} DUS</b> &bull; '
                        f'Fisher p <b>{r["p_value_fisher"]:.4g}</b></small></div>',
                        unsafe_allow_html=True,
                    )
                    with st.expander(f"Lihat kontingensi 2×2: {sel_item} → {cons}"):
                        N_b, n_a, n_b, n_ab = int(r["total_baskets"]), int(r["n_a"]), int(r["n_b"]), int(r["n_ab"])
                        c_tab = pd.DataFrame(
                            {
                                f"Memuat {cons}": [n_ab, n_b - n_ab, n_b],
                                f"Tidak memuat {cons}": [n_a - n_ab, N_b - n_a - n_b + n_ab, N_b - n_b],
                                "Total": [n_a, N_b - n_a, N_b],
                            },
                            index=[f"Memuat {sel_item}", f"Tidak memuat {sel_item}", "Total keranjang"],
                        )
                        st.dataframe(c_tab, width="stretch")

            if rec_count < 5:
                pop_series = df_tx.groupby(icol)["qty"].sum().sort_values(ascending=False)
                for name, qty_sum in pop_series.items():
                    if name not in shown:
                        shown.add(name)
                        rec_count += 1
                        st.markdown(
                            f'<div class="km-card"><b>#{rec_count} &nbsp;Tawarkan: {name}</b> &nbsp; '
                            f'<span class="km-badge-pop">Fallback popularitas volume</span><br>'
                            f'<small>Total distribusi historis <b>{int(qty_sum):,} DUS</b> '
                            f'(ditampilkan karena aturan spesifik kurang dari 5)</small></div>',
                            unsafe_allow_html=True,
                        )
                    if rec_count >= 5:
                        break

    # =========================================================================
    # TAB 4: BENCHMARK & EVALUASI TEMPORAL
    # =========================================================================
    with tab4:
        section("Benchmark Apriori vs FP-Growth vs FP-Max & validasi kontrak")
        df_b = pd.DataFrame(bench["algorithm_benchmark_store_month"])
        c_b1, c_b2 = st.columns(2)
        with c_b1:
            fig_bm = px.bar(
                df_b.melt(id_vars="item_level", value_vars=["apriori_ms", "fpgrowth_ms", "fpmax_ms"],
                          var_name="Algoritma", value_name="Milidetik"),
                x="item_level", y="Milidetik", color="Algoritma", barmode="group",
                title="Waktu eksekusi (ms): Apriori vektorisasi vs FP-Tree",
            )
            st.plotly_chart(style_fig(fig_bm, tokens), width="stretch")
        with c_b2:
            fig_pr = px.bar(
                df_b, x="item_level", y="fpmax_pruning_pct", text="fpmax_pruning_pct",
                color_discrete_sequence=[tokens["accent"]],
                title="Pemangkasan itemset redundan oleh FP-Max (%)",
            )
            fig_pr.update_traces(texttemplate="%{text:.2f}%", textposition="outside")
            fig_pr.update_layout(yaxis_range=[0, 95])
            st.plotly_chart(style_fig(fig_pr, tokens), width="stretch")

        section("Evaluasi prediktif out-of-time (train Agu 2022 – Sep 2023, test Okt – Des 2023)")
        st.dataframe(pd.DataFrame(temporal["evaluations"]), width="stretch", hide_index=True)

        section("Kontrak paritas numerik (arm_fixture.json, top-10 acuan SERI)")
        st.dataframe(
            pd.DataFrame(fixture["top_10_reference_rules"])[
                ["antecedents_str", "consequents_str", "support", "confidence", "lift",
                 "zhang_metric", "utility_score", "p_value_fisher", "q_value_bh"]
            ],
            width="stretch", hide_index=True,
        )

    # =========================================================================
    # TAB 5: PIPELINE LIVE
    # =========================================================================
    with tab5:
        section("Monitor pipeline real-time (n8n + Supabase)")
        api_health = None
        try:
            with httpx.Client(timeout=3.0) as client:
                api_health = client.get(f"{FASTAPI_BASE}/api/health").json()
        except Exception:
            api_health = None

        runs_live = fetch_supabase_table(
            "keramine_mining_runs", {"select": "*", "order": "created_at.desc", "limit": "15"}
        )
        api_online = bool(api_health and api_health.get("status") == "ok")

        c_st1, c_st2, c_st3 = st.columns(3)
        c_st1.metric("Supabase Cloud", "Online" if runs_live is not None else "Fallback lokal")
        c_st2.metric("Mesin mining", "Aktif" if api_online else "Mode demo lokal")
        c_st3.metric("Riwayat mining run", len(runs_live) if runs_live else len(bench["mining_runs_summary"]))

        if api_online:
            # ---------- Mode lokal: form simulasi aktif ----------
            section("Simulasi transaksi masuk real-time (demo UAS)")
            col_sim1, col_sim2 = st.columns([2, 1])
            with col_sim1:
                with st.form("sim_form"):
                    sim_toko = st.text_input("Nama toko B2B", value="KUNCI SUKSES, TOKO")
                    sim_pof = st.selectbox("Sales (POF)", ["DIAN", "ROBBY", "JONI", "BARI"])
                    sim_bundle = st.text_input("Paket seri dibeli bersamaan (pisahkan koma)", value="DIEGO, GRANIT")
                    sim_qty = st.number_input("Kuantitas per item (DUS)", min_value=5, max_value=500, value=75)
                    sim_target = st.radio(
                        "Jalur eksekusi pipeline",
                        ["Lewat n8n (webhook) -> mining -> Supabase", "Langsung ke mesin mining"],
                        horizontal=True,
                    )
                    submitted = st.form_submit_button("Kirim transaksi simulasi & mining ulang")

                if submitted:
                    seris = [s.strip().upper() for s in sim_bundle.split(",") if s.strip()]
                    payload = {
                        "target_toko": sim_toko,
                        "target_pof": sim_pof,
                        "bundle_seris": seris,
                        "qty_per_item": int(sim_qty),
                        "repeat_baskets": 1,
                        "auto_remine": True,
                    }
                    via_n8n = sim_target.startswith("Lewat n8n")
                    target_url = N8N_WEBHOOK_URL if via_n8n else f"{FASTAPI_BASE}/api/simulate-transactions"
                    try:
                        with httpx.Client(timeout=20.0) as client:
                            r = client.post(target_url, json=payload)
                            r.raise_for_status()
                        st.success("Pipeline berhasil dijalankan. Rules terbaru sudah tersimpan di Supabase.")
                        st.json(r.json())
                        st.cache_data.clear()
                    except Exception as exc:
                        st.error(f"Pipeline gagal dijalankan: {exc}. Pastikan n8n dan mesin mining sudah berjalan.")

            with col_sim2:
                st.markdown("**Reset data demo**")
                st.caption("Menghapus hanya baris simulasi (`source_batch != historical_xlsx`) dan mengembalikan rules acuan asli.")
                if st.button("Reset demo data (1 klik)", width="stretch"):
                    try:
                        with httpx.Client(timeout=30.0) as client:
                            res = client.post(f"{FASTAPI_BASE}/api/reset-demo")
                            res.raise_for_status()
                        st.success("Data demo berhasil di-reset ke transaksi asli.")
                        st.json(res.json())
                        st.cache_data.clear()
                    except Exception as exc:
                        st.error(f"Reset gagal: {exc}")
        else:
            # ---------- Mode online: tampilkan alur pipeline, bukan form yang nonaktif ----------
            section("Alur pipeline otomatis")
            steps = [
                ("1. Transaksi masuk", "Data transaksi baru dikirim lewat webhook."),
                ("2. Orkestrasi n8n", "n8n menerima data dan meneruskannya ke mesin mining."),
                ("3. Mining ulang", "Rules asosiasi dihitung ulang secara otomatis."),
                ("4. Simpan ke Supabase", "Rules terbaru tersimpan dan langsung tampil di dashboard."),
            ]
            for col, (ttl, desc) in zip(st.columns(4), steps):
                col.markdown(
                    f'<div class="km-card"><b>{ttl}</b><br><small>{desc}</small></div>',
                    unsafe_allow_html=True,
                )
            st.info(
                "Simulasi transaksi dijalankan dari mesin lokal saat demo. "
                "Pada versi online ini, dashboard membaca hasil mining langsung dari Supabase."
            )

        if runs_live:
            section("Log eksekusi live dari Supabase (keramine_mining_runs)")
            st.dataframe(pd.DataFrame(runs_live), width="stretch", hide_index=True)


if __name__ == "__main__":
    main()