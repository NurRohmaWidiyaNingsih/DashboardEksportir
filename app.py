from __future__ import annotations

from io import BytesIO

import pandas as pd
import streamlit as st

from charts import (
    category_donut,
    cluster_revenue_donut,
    cluster_revenue_ranking,
    cooccurrence_heatmap,
    contact_completeness,
    destination_revenue,
    exporter_type_by_province,
    province_sector_mix,
    regional_cluster_map,
    top_districts,
)
from data_loader import (
    EXPORT_CLUSTERS,
    REGIONAL_PROVINCES,
    find_export_files,
    find_svg_map,
    find_workbook,
    load_data,
    load_export_data,
    load_province_svg_shapes,
    summarize_dominant_clusters,
)


st.set_page_config(page_title="Dashboard Eksportir & Nilai Ekspor Regional V", layout="wide")
st.markdown(
    """
    <style>
    :root {
        --ink:#142b45;
        --blue-950:#102a43;
        --blue-800:#174f82;
        --blue-700:#2167a5;
        --blue-500:#438fc5;
        --blue-300:#91c5e5;
        --blue-100:#eaf3fa;
        --line:#d7e3ed;
        --muted:#647b91;
    }
    .stApp { background:linear-gradient(145deg,#f4f8fc 0%,#edf4fa 48%,#f8fbfd 100%); color:var(--ink); }
    h1,h2,h3 { color:var(--blue-950); letter-spacing:0; }
    h1 { font-weight:750; }
    [data-testid="stMetric"] { background:rgba(255,255,255,.92); border:1px solid var(--line); border-top:3px solid var(--blue-700); padding:15px 17px; border-radius:6px; box-shadow:0 3px 12px rgba(20,59,94,.045); }
    [data-testid="stMetricLabel"] { color:var(--muted); font-size:.84rem; font-weight:600; }
    [data-testid="stMetricValue"] { color:var(--blue-950); font-size:1.55rem; font-weight:700; }
    [data-testid="stSidebar"] { background:#e9f1f8; border-right:1px solid var(--line); }
    [data-testid="stSidebar"] h2,[data-testid="stSidebar"] h3 { color:var(--blue-800); }
    div[data-testid="stTabs"] { border-bottom:1px solid var(--line); }
    div[data-testid="stTabs"] button { color:var(--muted); font-weight:600; }
    div[data-testid="stTabs"] button[aria-selected="true"] { color:var(--blue-800); }
    div[data-testid="stTabs"] button[aria-selected="true"] p { color:var(--blue-800); }
    div[data-testid="stTabs"] button[aria-selected="true"]::after { background:var(--blue-700); }
    .stButton > button, .stDownloadButton > button { border-color:var(--blue-700); color:var(--blue-800); border-radius:5px; font-weight:600; }
    .stButton > button:hover, .stDownloadButton > button:hover { border-color:var(--blue-950); color:var(--blue-950); background:var(--blue-100); }
    [data-baseweb="tag"] { background-color:var(--blue-700) !important; }
    [data-testid="stDataFrame"] { border:1px solid var(--line); border-radius:5px; }
    </style>
    """,
    unsafe_allow_html=True,
)


def _export_xlsx(frame: pd.DataFrame) -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name="Direktori Eksportir")
    return output.getvalue()


def _cluster_counts(data: pd.DataFrame) -> tuple[tuple[str, str, int], ...]:
    counts = data.explode("category_list")
    counts = counts[counts["category_list"].isin(EXPORT_CLUSTERS)]
    grouped = counts.groupby(["province", "category_list"]).size()
    return tuple((province, cluster, int(count)) for (province, cluster), count in grouped.items())


def _usd(value: float) -> str:
    return f"USD {value:,.0f}"


workbook_path = find_workbook()
if workbook_path is None:
    st.error("File direktori BPS tidak ditemukan. Letakkan di folder `data/` atau folder utama proyek.")
    st.stop()

try:
    directory_data = load_data(str(workbook_path), workbook_path.stat().st_mtime)
except Exception as error:
    st.error(f"Workbook direktori gagal dimuat: {error}")
    st.stop()

if directory_data.empty:
    st.warning("Workbook tidak memiliki baris eksportir pada sheet selain Ringkasan.")
    st.stop()

export_files = find_export_files()
file_signature = tuple((str(path), path.stat().st_mtime) for path in export_files)
try:
    country_data, cluster_data, route_data, export_source, is_estimated = load_export_data(
        file_signature,
        _cluster_counts(directory_data),
    )
except Exception as error:
    st.error(f"Data nilai ekspor gagal disiapkan: {error}")
    st.stop()

svg_map_path = find_svg_map()
province_shapes = (
    load_province_svg_shapes(str(svg_map_path), svg_map_path.stat().st_mtime)
    if svg_map_path is not None
    else {}
)

st.title("Dashboard Eksportir & Nilai Ekspor")
st.caption("Direktori BPS 2020 · Jawa Timur · Bali · Nusa Tenggara Barat · Nusa Tenggara Timur")
if is_estimated:
    st.warning(f"Sumber nilai ekspor: {export_source}. Angka ini hanya untuk demonstrasi analitik, bukan statistik/revenue aktual. Tambahkan file transaksi lokal untuk menggantinya.")
else:
    st.success(f"Sumber nilai ekspor: {export_source} · {country_data['destination'].nunique():,} negara tujuan")

tab_province, tab_country, tab_summary, tab_directory, tab_audit = st.tabs(
    ["View Provinsi", "View Negara", "Ringkasan Direktori", "Direktori & Prospek", "Audit Kualitas"]
)

with tab_province:
    province_filter_col, destination_filter_col = st.columns([1, 1])
    with province_filter_col:
        province_selection = st.multiselect(
            "Provinsi pengirim",
            REGIONAL_PROVINCES,
            default=REGIONAL_PROVINCES,
            key="province_view_provinces",
        )
    province_scope = country_data[country_data["province"].isin(province_selection)]
    route_destinations = sorted(province_scope["destination"].dropna().unique())
    with destination_filter_col:
        destination_selection = st.multiselect(
            "Negara tujuan (opsional)",
            route_destinations,
            key="province_view_destinations",
        )
    province_revenue = province_scope
    if destination_selection:
        province_revenue = province_revenue[province_revenue["destination"].isin(destination_selection)]
    cluster_scope = cluster_data[cluster_data["province"].isin(province_selection)]
    route_scope = route_data[route_data["province"].isin(province_selection)]
    if destination_selection and not route_scope.empty:
        route_scope = route_scope[route_scope["destination"].isin(destination_selection)]

    if province_shapes:
        map_header_col, map_toggle_col = st.columns([1.4, 1])
        with map_header_col:
            st.subheader("Peta Dominasi Klaster Regional V")
        with map_toggle_col:
            map_basis_label = st.radio(
                "Dasar dominasi klaster",
                ["Nilai Ekspor (USD)", "Jumlah Eksportir (BPS)"],
                horizontal=True,
                key="province_map_basis",
            )
        map_basis = "value_usd" if map_basis_label == "Nilai Ekspor (USD)" else "exporter_count"
        map_cluster_source = (
            route_data[route_data["destination"].isin(destination_selection)]
            if destination_selection and not route_data.empty
            else cluster_data
        )
        map_summary = summarize_dominant_clusters(map_cluster_source, directory_data, basis=map_basis)
        st.plotly_chart(
            regional_cluster_map(map_summary, province_shapes, province_selection, basis=map_basis),
            width="stretch",
        )
        card_cols = st.columns(len(REGIONAL_PROVINCES))
        for col, (_, row) in zip(card_cols, map_summary.iterrows()):
            value_label = _usd(row["dominant_value"]) if map_basis == "value_usd" else f"{int(row['dominant_value']):,} eksportir"
            col.metric(
                row["province"],
                row["dominant_cluster"],
                f"{value_label} ({row['share_pct']:.1%})",
            )

    if province_revenue.empty:
        st.warning("Tidak ada transaksi ekspor untuk kombinasi provinsi dan negara tujuan ini.")
    else:
        total_revenue = province_revenue["value_usd"].sum()
        st.metric("Total nilai ekspor pada pilihan", _usd(total_revenue), f"{province_revenue['destination'].nunique()} negara tujuan")
        chart_col, ranking_col = st.columns([1, 1.15])
        with chart_col:
            if not route_scope.empty:
                if route_scope["is_estimated"].any():
                    st.info("Estimasi per segmen = revenue negara-provinsi × pangsa segmen provinsi. Nilai per negara aktual; pembagian segmen diestimasi dan total segmen direkonsiliasi ke revenue rute.")
                st.plotly_chart(cluster_revenue_donut(route_scope), width="stretch")
            elif destination_selection:
                st.info("File sumber tidak memuat rincian revenue gabungan negara tujuan dan klaster. Komposisi klaster untuk rute ini tidak ditampilkan agar angka tidak terkesan aktual.")
            elif not cluster_scope.empty:
                st.plotly_chart(cluster_revenue_donut(cluster_scope), width="stretch")
        with ranking_col:
            st.plotly_chart(destination_revenue(province_revenue), width="stretch")
        ranked_cluster_data = route_scope if not route_scope.empty else cluster_scope if not destination_selection else pd.DataFrame()
        active_clusters = set(ranked_cluster_data["cluster_name"]) if not ranked_cluster_data.empty else set()
        if not ranked_cluster_data.empty:
            cluster_ranking = ranked_cluster_data.groupby("cluster_name", as_index=False)["value_usd"].sum().sort_values("value_usd", ascending=False)
            cluster_ranking["Kontribusi"] = cluster_ranking["value_usd"] / cluster_ranking["value_usd"].sum()
            cluster_ranking["Nilai Ekspor"] = cluster_ranking["value_usd"].map(_usd)
            heading = "Peringkat Klaster pada Rute Terpilih" if not route_scope.empty else "Peringkat Klaster pada Provinsi Terpilih"
            st.subheader(heading)
            st.dataframe(
                cluster_ranking[["cluster_name", "Nilai Ekspor", "Kontribusi"]].rename(columns={"cluster_name": "Klaster Komoditas"}),
                width="stretch",
                hide_index=True,
                column_config={"Kontribusi": st.column_config.ProgressColumn("Kontribusi", format="percent", min_value=0, max_value=1)},
            )
        active_exporters = directory_data[
            directory_data["province"].isin(province_selection)
            & directory_data["category_list"].map(lambda items: any(item in active_clusters for item in items))
        ]
        st.subheader("Koneksi dengan Direktori Eksportir BPS")
        st.metric("Eksportir pada provinsi dan klaster aktif", f"{len(active_exporters):,}")
        if not active_exporters.empty:
            by_cluster = active_exporters.explode("category_list")
            by_cluster = by_cluster[by_cluster["category_list"].isin(active_clusters)]
            by_cluster = by_cluster.groupby("category_list").size().sort_values(ascending=False)
            st.dataframe(by_cluster.rename_axis("Klaster Komoditas").reset_index(name="Jumlah eksportir"), width="stretch", hide_index=True)

with tab_country:
    destination_options = sorted(country_data["destination"].unique())
    if not destination_options:
        st.warning("Belum ada negara tujuan pada data nilai ekspor.")
    else:
        chosen_destination = st.selectbox("Negara tujuan", destination_options, key="country_view_destination")
        country_scope = country_data[country_data["destination"].eq(chosen_destination)]
        available_provinces = [province for province in REGIONAL_PROVINCES if province in set(country_scope["province"])]
        chosen_provinces = st.multiselect(
            "Provinsi pengirim",
            available_provinces,
            default=available_provinces,
            key=f"country_view_provinces_{chosen_destination}",
        )
        country_scope = country_scope[country_scope["province"].isin(chosen_provinces)]
        country_route_scope = route_data[
            route_data["destination"].eq(chosen_destination)
            & route_data["province"].isin(chosen_provinces)
        ]
        if country_scope.empty:
            st.warning("Tidak ada transaksi untuk negara dan provinsi yang dipilih.")
        else:
            country_total = country_scope["value_usd"].sum()
            metric_col, total_col = st.columns(2)
            metric_col.metric("Provinsi pengirim", f"{country_scope['province'].nunique()}")
            total_col.metric("Nilai ekspor terpilih", _usd(country_total))
            if not country_route_scope.empty:
                if country_route_scope["is_estimated"].any():
                    st.info("Estimasi segmen dihitung dari revenue aktual negara-provinsi × pangsa segmen pada provinsi tersebut. Nilai tiap segmen merupakan estimasi, bukan rincian transaksi aktual.")
                st.plotly_chart(cluster_revenue_ranking(country_route_scope), width="stretch")
            else:
                st.warning("Rincian revenue per segmen untuk rute ini tidak tersedia.")

with tab_summary:
    metric_col, district_col, province_col = st.columns(3)
    metric_col.metric("Total Eksportir BPS", f"{len(directory_data):,}", f"{directory_data['kabupaten_kota'].nunique()} kabupaten/kota")
    district_col.metric("Provinsi tercakup", f"{directory_data['province'].nunique()}")
    province_col.metric("Klaster BPS utama", f"{len(EXPORT_CLUSTERS)}")
    left, right = st.columns([1.2, 1])
    with left:
        st.plotly_chart(top_districts(directory_data), width="stretch")
    with right:
        st.plotly_chart(category_donut(directory_data), width="stretch")
    st.plotly_chart(province_sector_mix(directory_data), width="stretch")
    st.plotly_chart(exporter_type_by_province(directory_data), width="stretch")

with tab_directory:
    st.subheader("Pencarian Prospek B2B")
    filter_col, district_col, category_col, type_col = st.columns([1, 1, 1.2, 1.2])
    with filter_col:
        directory_provinces = st.multiselect("Provinsi", REGIONAL_PROVINCES, default=REGIONAL_PROVINCES, key="directory_provinces")
    district_options = sorted(directory_data.loc[directory_data["province"].isin(directory_provinces), "kabupaten_kota"].unique())
    with district_col:
        directory_districts = st.multiselect("Kabupaten/Kota", district_options, key="directory_districts")
    categories = sorted({category for items in directory_data["category_list"] for category in items})
    with category_col:
        directory_categories = st.multiselect("Kategori Komoditas", categories, key="directory_categories")
    exporter_types = ["Spesialis (1 Kategori)", "Multi-Sektor (2-3 Kategori)", "Generalis / Trading House (>3 Kategori)"]
    with type_col:
        directory_types = st.multiselect("Tipe Eksportir", exporter_types, default=exporter_types, key="directory_types")
    option_col, search_col = st.columns([1, 3])
    with option_col:
        hide_duplicates = st.toggle("Sembunyikan Indikasi Duplikat", value=True)
    with search_col:
        keyword = st.text_input("Cari nama, alamat, atau kategori", placeholder="Contoh: Kawasan Industri, Ngoro, Seafood")

    leads = directory_data[directory_data["province"].isin(directory_provinces)].copy()
    if directory_districts:
        leads = leads[leads["kabupaten_kota"].isin(directory_districts)]
    if directory_categories:
        leads = leads[leads["category_list"].map(lambda items: any(item in directory_categories for item in items))]
    leads = leads[leads["exporter_type"].isin(directory_types)] if directory_types else leads.iloc[0:0]
    if hide_duplicates:
        leads = leads[~leads["is_potential_duplicate"]]
    if keyword.strip():
        searchable = leads[["company_name", "address", "Kategori"]].fillna("").astype(str).agg(" ".join, axis=1)
        leads = leads[searchable.str.contains(keyword.strip(), case=False, regex=False)]

    lead_columns = ["company_name", "province", "kabupaten_kota", "Kategori", "telp", "email", "website", "address"]
    st.caption(f"{len(leads):,} prospek ditemukan")
    st.dataframe(
        leads[lead_columns],
        width="stretch",
        hide_index=True,
        column_config={
            "company_name": st.column_config.TextColumn("Perusahaan", width="medium"),
            "province": st.column_config.TextColumn("Provinsi", width="medium"),
            "kabupaten_kota": st.column_config.TextColumn("Kabupaten/Kota", width="medium"),
            "Kategori": st.column_config.TextColumn("Kategori", width="large"),
            "telp": st.column_config.TextColumn("Telepon"),
            "email": st.column_config.TextColumn("Email"),
            "website": st.column_config.LinkColumn("Website", display_text="Buka situs"),
            "address": st.column_config.TextColumn("Alamat", width="large"),
        },
    )
    csv_bytes = leads[lead_columns].to_csv(index=False).encode("utf-8-sig")
    csv_col, xlsx_col = st.columns(2)
    with csv_col:
        st.download_button("Unduh CSV", csv_bytes, "direktori_eksportir_regional_v.csv", "text/csv", width="stretch")
    with xlsx_col:
        st.download_button("Unduh Excel", _export_xlsx(leads[lead_columns]), "direktori_eksportir_regional_v.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")

with tab_audit:
    st.plotly_chart(contact_completeness(directory_data), width="stretch")
    changed_name = directory_data["raw_company_name"].ne(directory_data["company_name"])
    extracted_email = directory_data["raw_email"].eq("") & directory_data["email"].ne("")
    audit_mask = changed_name | extracted_email | directory_data["is_potential_duplicate"]
    audit = directory_data.loc[audit_mask, ["raw_company_name", "company_name", "raw_email", "email", "province", "kabupaten_kota", "is_potential_duplicate", "source_sheet"]].copy()
    audit = audit.rename(columns={
        "raw_company_name": "Nama Asli", "company_name": "Nama Dibersihkan", "raw_email": "Email Asli",
        "email": "Email Hasil Ekstraksi", "province": "Provinsi", "kabupaten_kota": "Kabupaten/Kota",
        "is_potential_duplicate": "Potensi Duplikat", "source_sheet": "Sheet Asal",
    })
    st.subheader("Inspektor Pembersihan dan Duplikat")
    st.caption(f"{len(audit):,} baris mengalami normalisasi atau perlu ditinjau")
    st.dataframe(audit, width="stretch", hide_index=True)

st.caption(f"Direktori: {workbook_path.name} · {len(directory_data):,} baris · Nilai ekspor: {export_source}")