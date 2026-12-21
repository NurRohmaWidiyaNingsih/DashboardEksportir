from __future__ import annotations

from io import BytesIO

import pandas as pd
import streamlit as st

from charts import (
    PROVINCE_SHORT_LABELS,
    build_pareto_table,
    category_donut,
    cluster_revenue_donut,
    cluster_revenue_ranking,
    destination_revenue,
    exporter_type_by_province,
    province_city_cluster_map,
    province_sector_mix,
    pareto_chart,
    port_cluster_estimate_pie,
    port_location_split_bar,
    port_pareto_bar,
    port_yoy_comparison_bar,
    harbor_top_origin_provinces_pie,
    import_port_ranking_bar,
    import_port_yoy_bar,
    regional_cluster_map,
    top_districts,
)
from data_loader import (
    EXPORT_CLUSTERS,
    REGIONAL_PROVINCES,
    estimate_port_cluster_breakdown,
    find_domestic_workbook,
    find_export_files,
    find_import_port_workbook,
    find_port_workbook,
    find_province_svg_map,
    find_svg_map,
    find_workbook,
    load_city_svg_shapes,
    load_data,
    load_domestic_data,
    load_export_data,
    load_import_port_data,
    load_port_data,
    load_province_svg_shapes,
    summarize_domestic_city_clusters,
    summarize_domestic_province_clusters,
    summarize_dominant_clusters,
    summarize_export_city_clusters,
)


st.set_page_config(page_title="Dashboard Ekspor & Domestik", layout="wide")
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


def _cluster_counts(data: pd.DataFrame) -> tuple[tuple[str, str, int], ...]:
    counts = data.explode("category_list")
    counts = counts[counts["category_list"].isin(EXPORT_CLUSTERS)]
    grouped = counts.groupby(["province", "category_list"]).size()
    return tuple((province, cluster, int(count)) for (province, cluster), count in grouped.items())


def _usd(value: float) -> str:
    return f"USD {value:,.0f}"


def _pareto_callout(table: pd.DataFrame, group_col: str, item_label: str, total_label: str) -> str:
    if table.empty:
        return f"Belum ada data untuk analisis Pareto {item_label.lower()}."
    focus = table[table["in_pareto_80"]]
    names = ", ".join(focus[group_col].astype("string").fillna("Tidak diketahui").tolist()) or "tidak ada"
    covered_pct = float(focus["share_pct"].sum())
    return (
        f"{len(focus):,} dari {len(table):,} {item_label} ({names}) menyumbang "
        f"{covered_pct:.1f}% dari total {total_label}."
    )


def _pareto_display(
    table: pd.DataFrame,
    group_col: str,
    value_col: str,
    group_label: str,
    value_label: str,
    extra_labels: dict[str, str] | None = None,
) -> pd.DataFrame:
    extra_labels = extra_labels or {}
    columns = [group_col, value_col, "share_pct", "cum_pct", "pareto_status", *extra_labels]
    displayed = table[[column for column in columns if column in table.columns]].copy()
    return displayed.rename(
        columns={
            group_col: group_label,
            value_col: value_label,
            "share_pct": "Kontribusi (%)",
            "cum_pct": "% Kumulatif",
            "pareto_status": "Status Pareto",
            **extra_labels,
        }
    )


def _pareto_dataframe(frame: pd.DataFrame) -> None:
    st.dataframe(
        frame,
        width="stretch",
        hide_index=True,
        column_config={
            "Kontribusi (%)": st.column_config.ProgressColumn(
                "Kontribusi (%)", format="%.1f%%", min_value=0, max_value=100
            ),
            "% Kumulatif": st.column_config.ProgressColumn(
                "% Kumulatif", format="%.1f%%", min_value=0, max_value=100
            ),
        },
    )


def _pareto_methodology() -> None:
    with st.expander("Bagaimana membaca analisis Pareto 80/20?"):
        st.markdown(
            """
            Data dijumlahkan per kategori, lalu diurutkan dari nilai terbesar ke terkecil.
            Batang menunjukkan nilai kategori pada sumbu kiri; garis merah menunjukkan
            kontribusi kumulatif pada sumbu kanan. Garis vertikal putus-putus memisahkan
            kelompok fokus utama (hingga ambang 80%) di sisi kiri dari ekor 20% di sisi kanan.

            Kategori berwarna biru tua termasuk fokus utama selama kumulatif **sebelum**
            kategori tersebut masih di bawah 80%. Karena itu, kategori yang membuat
            garis melampaui 80% tetap dihitung sebagai bagian kelompok fokus. Kategori
            setelahnya berwarna abu-abu kebiruan dan membentuk ekor kontribusi.

            Aturan ini bukan berarti jumlah kategori harus tepat 20% atau bahwa kategori
            fokus menjadi penyebab nilai yang tinggi. Angka menunjukkan konsentrasi
            kontribusi pada data dan filter yang sedang dipilih; status aktual atau
            estimasi tetap mengikuti keterangan sumber data di dashboard.
            """
        )


def _export_xlsx(frame: pd.DataFrame, sheet_name: str = "Data Terfilter") -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name=sheet_name)
    return output.getvalue()


def _render_top_xlsx_download(slot, frame: pd.DataFrame, filename: str, sheet_name: str = "Data Terfilter") -> None:
    """Tampilkan tombol unduh Excel dataset aktif yang sedang terfilter di bagian atas."""
    if frame.empty:
        slot.button(
            "Unduh Excel (0 baris)",
            disabled=True,
            width="stretch",
            key=f"top_xlsx_empty_{filename}",
        )
        return
    xlsx_bytes = _export_xlsx(frame, sheet_name=sheet_name)
    slot.download_button(
        f"Unduh Excel ({len(frame):,} baris)",
        data=xlsx_bytes,
        file_name=filename,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
        key=f"top_xlsx_{filename}_{len(frame)}",
    )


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

st.title("Dashboard Ekspor & Domestik")
st.caption("Direktori BPS 2020 & Data Domestik · Jawa Timur · Bali · Nusa Tenggara Barat · Nusa Tenggara Timur")
banner_col, download_col = st.columns([3.2, 1], vertical_alignment="center")
with banner_col:
    if is_estimated:
        st.warning(f"Sumber nilai ekspor: {export_source}. Angka ini hanya untuk demonstrasi analitik, bukan statistik/revenue aktual. Tambahkan file transaksi lokal untuk menggantinya.")
    else:
        st.success(f"Sumber nilai ekspor: {export_source} · {country_data['destination'].nunique():,} negara tujuan")
top_download_slot = download_col.empty()

PAGES = [
    "Ekspor - View Provinsi",
    "Ekspor - View Negara",
    "Ekspor - Potensi Pelabuhan",
    "Impor - Potensi Pelabuhan",
    "Ekspor - Ringkasan Direktori",
    "Domestik - Data Domestik",
]
active_page = st.radio(
    "Halaman",
    PAGES,
    horizontal=True,
    label_visibility="collapsed",
    key="active_dashboard_page",
)
st.divider()

if active_page == "Ekspor - View Provinsi":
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
    _render_top_xlsx_download(
        top_download_slot,
        province_revenue,
        "ekspor_view_provinsi_terfilter.xlsx",
        sheet_name="Ekspor View Provinsi",
    )

    if province_shapes:
        map_header_col, map_level_col, map_toggle_col = st.columns([1.2, 0.9, 1.1])
        with map_header_col:
            st.subheader("Ekspor - Peta Dominasi Klaster Regional V")
        with map_level_col:
            map_level = st.radio(
                "Tingkat peta",
                ["Per Provinsi", "Per Kabupaten/Kota"],
                horizontal=True,
                key="province_map_level",
            )
        if map_level == "Per Provinsi":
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
        else:
            with map_toggle_col:
                selected_export_city_province = st.radio(
                    "Pilih Provinsi (Peta Kota)",
                    REGIONAL_PROVINCES,
                    format_func=lambda province: PROVINCE_SHORT_LABELS.get(province, province),
                    horizontal=True,
                    key="export_city_map_province",
                )
            st.info("Dominasi klaster per kabupaten/kota dihitung berdasarkan jumlah eksportir pada Direktori BPS 2020.")
            export_svg_path = find_province_svg_map(selected_export_city_province)
            if export_svg_path is not None:
                export_city_shapes = load_city_svg_shapes(
                    str(export_svg_path),
                    export_svg_path.stat().st_mtime,
                    selected_export_city_province,
                )
                export_city_summary = summarize_export_city_clusters(
                    directory_data,
                    selected_export_city_province,
                    list(export_city_shapes.keys()),
                )
                st.plotly_chart(
                    province_city_cluster_map(
                        export_city_summary,
                        export_city_shapes,
                        selected_export_city_province,
                        title_prefix="Ekspor",
                        unit_label="eksportir",
                    ),
                    width="stretch",
                )
            else:
                st.warning(f"File peta SVG untuk {PROVINCE_SHORT_LABELS.get(selected_export_city_province, selected_export_city_province)} tidak ditemukan.")

    if province_revenue.empty:
        st.warning("Tidak ada transaksi ekspor untuk kombinasi provinsi dan negara tujuan ini.")
    else:
        total_revenue = province_revenue["value_usd"].sum()
        st.metric("Ekspor - Total nilai ekspor pada pilihan", _usd(total_revenue), f"{province_revenue['destination'].nunique()} negara tujuan")
        _pareto_methodology()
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
            cluster_ranking = build_pareto_table(ranked_cluster_data, "cluster_name", "value_usd")
            heading = "Peringkat Klaster pada Rute Terpilih" if not route_scope.empty else "Peringkat Klaster pada Provinsi Terpilih"
            st.subheader(heading)
            st.info(_pareto_callout(cluster_ranking, "cluster_name", "klaster", "nilai ekspor pada pilihan ini"))
            st.plotly_chart(
                pareto_chart(
                    ranked_cluster_data,
                    "cluster_name",
                    "value_usd",
                    "Pareto Nilai Ekspor per Klaster",
                    value_label="Nilai ekspor",
                    value_prefix="USD ",
                ),
                width="stretch",
            )
            cluster_display = _pareto_display(
                cluster_ranking,
                "cluster_name",
                "value_usd",
                "Klaster Komoditas",
                "Nilai Ekspor (USD)",
            )
            _pareto_dataframe(cluster_display)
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

elif active_page == "Ekspor - View Negara":
    available_provinces = [
        province for province in REGIONAL_PROVINCES
        if province in set(country_data["province"])
    ]
    filter_province_col, filter_destination_col = st.columns([1, 1])
    with filter_province_col:
        chosen_provinces = st.multiselect(
            "Provinsi pengirim",
            available_provinces,
            default=available_provinces,
            key="country_view_provinces",
        )
    province_country_scope = country_data[country_data["province"].isin(chosen_provinces)]
    destination_options = sorted(province_country_scope["destination"].dropna().unique())
    all_destinations_label = "Semua negara tujuan"
    with filter_destination_col:
        chosen_destination = st.selectbox(
            "Negara tujuan (opsional)",
            [all_destinations_label, *destination_options],
            key=f"country_view_destination_{'_'.join(chosen_provinces) or 'none'}",
            help="Pilih satu negara untuk melihat rute spesifik, atau gunakan semua negara tujuan untuk agregat provinsi yang dipilih.",
        )

    country_scope = province_country_scope
    country_route_scope = route_data[route_data["province"].isin(chosen_provinces)]
    if chosen_destination != all_destinations_label:
        country_scope = country_scope[country_scope["destination"].eq(chosen_destination)]
        country_route_scope = country_route_scope[
            country_route_scope["destination"].eq(chosen_destination)
        ]
    _render_top_xlsx_download(
        top_download_slot,
        country_scope,
        "ekspor_view_negara_terfilter.xlsx",
        sheet_name="Ekspor View Negara",
    )

    if not destination_options:
        st.warning("Belum ada negara tujuan pada provinsi yang dipilih.")
    elif not chosen_provinces:
        st.warning("Pilih minimal satu provinsi pengirim untuk melihat data ekspor.")
    else:
        if country_scope.empty:
            st.warning("Tidak ada transaksi untuk kombinasi provinsi dan negara tujuan yang dipilih.")
        else:
            country_total = country_scope["value_usd"].sum()
            metric_col, total_col = st.columns(2)
            metric_col.metric("Ekspor - Provinsi pengirim", f"{country_scope['province'].nunique()}")
            total_col.metric("Ekspor - Nilai ekspor terpilih", _usd(country_total))
            if not country_route_scope.empty:
                _pareto_methodology()
                if country_route_scope["is_estimated"].any():
                    st.info("Estimasi segmen dihitung dari revenue aktual negara-provinsi × pangsa segmen provinsi. Nilai tiap segmen merupakan estimasi, bukan rincian transaksi aktual.")
                st.plotly_chart(cluster_revenue_ranking(country_route_scope), width="stretch")
                country_cluster_pareto = build_pareto_table(country_route_scope, "cluster_name", "value_usd")
                destination_scope_label = (
                    f"nilai ekspor ke {chosen_destination}"
                    if chosen_destination != all_destinations_label
                    else "nilai ekspor ke semua negara tujuan"
                )
                chart_destination_label = (
                    f"ke {chosen_destination}"
                    if chosen_destination != all_destinations_label
                    else "ke semua negara tujuan"
                )
                st.info(
                    _pareto_callout(
                        country_cluster_pareto,
                        "cluster_name",
                        "klaster",
                        destination_scope_label,
                    )
                )
                st.plotly_chart(
                    pareto_chart(
                        country_route_scope,
                        "cluster_name",
                        "value_usd",
                        f"Pareto Nilai Ekspor per Klaster {chart_destination_label}",
                        value_label="Nilai ekspor",
                        value_prefix="USD ",
                    ),
                    width="stretch",
                )
                _pareto_dataframe(
                    _pareto_display(
                        country_cluster_pareto,
                        "cluster_name",
                        "value_usd",
                        "Klaster Komoditas",
                        "Nilai Ekspor (USD)",
                    )
                )
            else:
                st.warning("Rincian revenue per segmen untuk provinsi dan tujuan yang dipilih tidak tersedia.")

elif active_page == "Ekspor - Ringkasan Direktori":
    _render_top_xlsx_download(
        top_download_slot,
        directory_data,
        "ekspor_ringkasan_direktori_bps.xlsx",
        sheet_name="Direktori BPS 2020",
    )
    metric_col, district_col, province_col = st.columns(3)
    metric_col.metric("Ekspor - Total Eksportir BPS", f"{len(directory_data):,}", f"{directory_data['kabupaten_kota'].nunique()} kabupaten/kota")
    district_col.metric("Ekspor - Provinsi tercakup", f"{directory_data['province'].nunique()}")
    province_col.metric("Ekspor - Klaster BPS utama", f"{len(EXPORT_CLUSTERS)}")
    left, right = st.columns([1.2, 1])
    with left:
        st.plotly_chart(top_districts(directory_data), width="stretch")
    with right:
        st.plotly_chart(category_donut(directory_data), width="stretch")
    st.plotly_chart(province_sector_mix(directory_data), width="stretch")
    st.plotly_chart(exporter_type_by_province(directory_data), width="stretch")

elif active_page == "Domestik - Data Domestik":
    domestic_path = find_domestic_workbook()
    if domestic_path is None:
        _render_top_xlsx_download(top_download_slot, pd.DataFrame(), "domestik_data_terfilter.xlsx")
        st.warning("File data domestik (`all_ekstrak_labeled_dedup.xlsx`) tidak ditemukan di folder `data/` atau folder utama proyek.")
    else:
        try:
            domestic_data = load_domestic_data(str(domestic_path), domestic_path.stat().st_mtime)
        except Exception as error:
            st.error(f"Data domestik gagal dimuat: {error}")
            domestic_data = pd.DataFrame()

        if domestic_data.empty:
            _render_top_xlsx_download(top_download_slot, pd.DataFrame(), "domestik_data_terfilter.xlsx")
        else:
            dom_header_col, dom_level_col, dom_prov_col = st.columns([1.2, 0.9, 1.1])
            with dom_header_col:
                st.subheader("Domestik - Peta Dominasi Klaster Regional V")
            with dom_level_col:
                domestic_map_level = st.radio(
                    "Tingkat peta",
                    ["Per Provinsi", "Per Kabupaten/Kota"],
                    horizontal=True,
                    key="domestic_map_level",
                )

            if domestic_map_level == "Per Provinsi":
                scoped_domestic = domestic_data[domestic_data["province"].isin(REGIONAL_PROVINCES)]
                scope_label = "Regional V"
            else:
                with dom_prov_col:
                    selected_domestic_province = st.radio(
                        "Pilih Provinsi",
                        REGIONAL_PROVINCES,
                        format_func=lambda province: PROVINCE_SHORT_LABELS.get(province, province),
                        horizontal=True,
                        key="domestic_province_selector",
                    )
                scoped_domestic = domestic_data[domestic_data["province"].eq(selected_domestic_province)]
                scope_label = PROVINCE_SHORT_LABELS.get(selected_domestic_province, selected_domestic_province)

            _render_top_xlsx_download(
                top_download_slot,
                scoped_domestic,
                "domestik_data_terfilter.xlsx",
                sheet_name="Data Domestik",
            )

            total_domestic = len(scoped_domestic)
            partnered_total = int(scoped_domestic["is_partnered"].sum())
            non_partnered_total = total_domestic - partnered_total
            partnered_share = (partnered_total / total_domestic) if total_domestic else 0.0
            non_partnered_share = (non_partnered_total / total_domestic) if total_domestic else 0.0

            partner_col, non_partner_col = st.columns(2)
            partner_col.metric(
                f"Domestik - Perusahaan Mitra ({scope_label})",
                f"{partnered_total:,}",
                f"{partnered_share:.1%} dari {total_domestic:,} perusahaan",
            )
            non_partner_col.metric(
                f"Domestik - Perusahaan Non-Mitra ({scope_label})",
                f"{non_partnered_total:,}",
                f"{non_partnered_share:.1%} dari {total_domestic:,} perusahaan",
            )
            _pareto_methodology()

            if domestic_map_level == "Per Provinsi":
                prov_summary = summarize_domestic_province_clusters(domestic_data)
                if province_shapes:
                    st.plotly_chart(
                        regional_cluster_map(
                            prov_summary,
                            province_shapes,
                            REGIONAL_PROVINCES,
                            basis="company_count",
                            title_prefix="Domestik",
                            unit_label="Perusahaan",
                        ),
                        width="stretch",
                    )
                if not prov_summary.empty:
                    st.subheader("Domestik - Ringkasan Klaster Dominan per Provinsi")
                    prov_table = prov_summary[
                        ["province", "dominant_cluster", "dominant_value", "total_value", "partnered_count", "non_partnered_count"]
                    ].copy()
                    prov_table["province"] = prov_table["province"].map(lambda p: PROVINCE_SHORT_LABELS.get(p, p))
                    prov_table["dominant_value"] = prov_table["dominant_value"].astype(int)
                    prov_table["total_value"] = prov_table["total_value"].astype(int)
                    prov_table = prov_table.rename(
                        columns={
                            "province": "Provinsi",
                            "dominant_cluster": "Klaster Dominan",
                            "dominant_value": "Jumlah Klaster Dominan",
                            "total_value": "Total Perusahaan",
                            "partnered_count": "Mitra",
                            "non_partnered_count": "Non-Mitra",
                        }
                    )
                    st.dataframe(prov_table, width="stretch", hide_index=True)

            else:
                city_summary = summarize_domestic_city_clusters(domestic_data, selected_domestic_province)
                province_svg_path = find_province_svg_map(selected_domestic_province)
                if province_svg_path is not None:
                    city_shapes = load_city_svg_shapes(
                        str(province_svg_path),
                        province_svg_path.stat().st_mtime,
                        selected_domestic_province,
                    )
                    st.plotly_chart(
                        province_city_cluster_map(city_summary, city_shapes, selected_domestic_province),
                        width="stretch",
                    )
                else:
                    st.warning(f"File peta SVG untuk {scope_label} tidak ditemukan.")

                if not city_summary.empty:
                    st.subheader(f"Domestik - Ringkasan Klaster Dominan per Kabupaten/Kota · {scope_label}")
                    city_table = city_summary[
                        ["kabupaten_kota", "dominant_cluster", "dominant_count", "total_companies", "partnered_count", "non_partnered_count"]
                    ].rename(
                        columns={
                            "kabupaten_kota": "Kabupaten/Kota",
                            "dominant_cluster": "Klaster Dominan",
                            "dominant_count": "Jumlah Klaster Dominan",
                            "total_companies": "Total Perusahaan",
                            "partnered_count": "Mitra",
                            "non_partnered_count": "Non-Mitra",
                        }
                    )
                    st.dataframe(city_table, width="stretch", hide_index=True)

            industry_segment_counts = (
                scoped_domestic.groupby("cluster_name", as_index=False, dropna=False)
                .agg(total_records=("company_name", "size"), partnered_count=("is_partnered", "sum"))
            )
            industry_segment_counts["non_partnered_count"] = (
                industry_segment_counts["total_records"] - industry_segment_counts["partnered_count"]
            )
            if not industry_segment_counts.empty:
                domestic_segment_pareto = build_pareto_table(
                    industry_segment_counts, "cluster_name", "total_records"
                ).merge(
                    industry_segment_counts[["cluster_name", "partnered_count", "non_partnered_count"]],
                    on="cluster_name",
                    how="left",
                )
                st.subheader(f"Pareto Sebaran Segmen Industri Domestik · {scope_label}")
                st.info(
                    _pareto_callout(
                        domestic_segment_pareto,
                        "cluster_name",
                        "segmen industri",
                        f"entri data domestik di {scope_label}",
                    )
                )
                st.caption("Kontribusi domestik dihitung dari jumlah entri berlabel pada tiap segmen, bukan dari nilai transaksi atau produksi.")
                st.plotly_chart(
                    pareto_chart(
                        industry_segment_counts,
                        "cluster_name",
                        "total_records",
                        f"Sebaran Segmen Industri Domestik · {scope_label}",
                        value_label="Jumlah entri",
                    ),
                    width="stretch",
                )
                _pareto_dataframe(
                    _pareto_display(
                        domestic_segment_pareto,
                        "cluster_name",
                        "total_records",
                        "Segmen Industri",
                        "Jumlah Entri",
                        {"partnered_count": "Mitra", "non_partnered_count": "Non-Mitra"},
                    )
                )

elif active_page == "Ekspor - Potensi Pelabuhan":
    port_wb_path = find_port_workbook()
    if port_wb_path is None:
        st.error("File data pelabuhan (`pelabuhan_export_2025.xlsx`) tidak ditemukan di `data/` atau folder utama proyek.")
    else:
        try:
            port_df, port_split_df, harbor_origins_df = load_port_data(str(port_wb_path), port_wb_path.stat().st_mtime)
        except Exception as error:
            st.error(f"Data pelabuhan gagal dimuat: {error}")
            port_df, port_split_df, harbor_origins_df = pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

        if not port_df.empty:
            f_col1, f_col2, f_col3, f_col4 = st.columns([1.3, 0.9, 0.9, 1.0])
            with f_col1:
                port_prov_sel = st.multiselect(
                    "Provinsi asal barang",
                    REGIONAL_PROVINCES,
                    default=REGIONAL_PROVINCES,
                    key="port_view_provinces",
                )
            with f_col2:
                scope_opts = ["Semua", "Dalam Provinsi", "Luar Provinsi"]
                port_scope_sel = st.selectbox("Lokasi pelabuhan muat", scope_opts, key="port_view_scope")
            with f_col3:
                type_opts = ["Semua"] + sorted(port_df["port_type"].dropna().unique().tolist())
                port_type_sel = st.selectbox("Jenis pelabuhan", type_opts, key="port_view_type")
            with f_col4:
                st.write("")
                show_export_cluster_est = st.checkbox(
                    "Estimasi klaster dominan",
                    value=False,
                    key="export_port_show_cluster",
                )

            filtered_ports = port_df[port_df["province"].isin(port_prov_sel)].copy()
            filtered_splits = port_split_df[port_split_df["province"].isin(port_prov_sel)].copy()
            if port_scope_sel != "Semua":
                filtered_ports = filtered_ports[filtered_ports["port_scope"] == port_scope_sel]
            if port_type_sel != "Semua":
                filtered_ports = filtered_ports[filtered_ports["port_type"] == port_type_sel]

            _render_top_xlsx_download(
                top_download_slot,
                filtered_ports,
                "ekspor_potensi_pelabuhan_2025.xlsx",
                sheet_name="Potensi Pelabuhan",
            )

            total_scope_usd = float(filtered_ports["value_usd_2025"].sum())
            dalam_usd = float(filtered_ports.loc[filtered_ports["port_scope"] == "Dalam Provinsi", "value_usd_2025"].sum())
            luar_usd = float(filtered_ports.loc[filtered_ports["port_scope"] == "Luar Provinsi", "value_usd_2025"].sum())
            dalam_pct = (dalam_usd / total_scope_usd * 100) if total_scope_usd else 0.0
            luar_pct = (luar_usd / total_scope_usd * 100) if total_scope_usd else 0.0

            top_port_row = filtered_ports.sort_values("value_usd_2025", ascending=False).head(1)
            top_port_name = str(top_port_row.iloc[0]["pelabuhan_muat"]) if not top_port_row.empty else "-"
            top_port_val = float(top_port_row.iloc[0]["value_usd_2025"]) if not top_port_row.empty else 0.0

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Nilai Ekspor Terfilter (2025)", _usd(total_scope_usd), f"{len(filtered_ports):,} entri pelabuhan")
            k2.metric("Muat Dalam Provinsi", _usd(dalam_usd), f"{dalam_pct:.1f}% dari total terfilter")
            k3.metric("Muat Luar Provinsi", _usd(luar_usd), f"{luar_pct:.1f}% melalui pelabuhan luar")
            k4.metric("Pelabuhan Muat Terbesar", top_port_name, _usd(top_port_val))

            st.info(
                "Sumber: Publikasi BPS *Ekspor Menurut Provinsi Asal Barang Tahun 2025* (Tabel 4.4). "
                "Catatan: Pada PDF BPS halaman 788–801 terdapat salah cetak header tahun ('2023/2024'); "
                "angka aktual pada tabel tersebut adalah data **2024 & 2025** sesuai header awal Tabel 4.4 (hal. 787)."
            )

            col_left, col_right = st.columns([1, 1.35])
            with col_left:
                st.plotly_chart(port_location_split_bar(filtered_ports), width="stretch")
            with col_right:
                st.plotly_chart(port_pareto_bar(filtered_ports), width="stretch")

            st.plotly_chart(port_yoy_comparison_bar(filtered_ports), width="stretch")

            export_harbor_clusters = pd.DataFrame()
            export_harbor_dom = pd.DataFrame()
            if show_export_cluster_est:
                export_harbor_clusters, export_harbor_dom = estimate_port_cluster_breakdown(
                    filtered_ports, cluster_data, port_col="pelabuhan_muat", prov_value_col="value_usd"
                )
                st.warning(
                    "Estimasi Klaster Dominan per Pelabuhan: BPS belum mempublikasikan rincian kode HS per pelabuhan muat, "
                    "sehingga nilai per klaster dihitung secara proporsional dari komposisi klaster ekspor masing-masing provinsi asal."
                )
                if not export_harbor_clusters.empty:
                    exp_harbor_order = (
                        export_harbor_clusters.groupby("pelabuhan_muat")["estimated_value_usd"]
                        .sum()
                        .sort_values(ascending=False)
                        .index.tolist()
                    )
                    ec_left, ec_right = st.columns([1.0, 1.5], vertical_alignment="top")
                    with ec_left:
                        sel_exp_cluster_harbor = st.selectbox(
                            "Pilih pelabuhan muat (estimasi klaster)",
                            exp_harbor_order,
                            key="export_cluster_harbor_select",
                        )
                        ec_sub = (
                            export_harbor_clusters[export_harbor_clusters["pelabuhan_muat"] == sel_exp_cluster_harbor]
                            .groupby("cluster_name", as_index=False)["estimated_value_usd"]
                            .sum()
                            .sort_values("estimated_value_usd", ascending=False)
                        )
                        ec_tot = float(ec_sub["estimated_value_usd"].sum())
                        ec_dom_name = str(ec_sub.iloc[0]["cluster_name"]) if not ec_sub.empty else "-"
                        ec_dom_share = (float(ec_sub.iloc[0]["estimated_value_usd"]) / ec_tot * 100) if ec_tot > 0 else 0.0
                        st.metric("Nilai Ekspor Pelabuhan", _usd(ec_tot))
                        st.metric("Klaster Dominan (Estimasi)", ec_dom_name, f"{ec_dom_share:.1f}% dari pelabuhan")
                        st.metric("Jumlah Klaster Aktif", f"{int((ec_sub['estimated_value_usd'] > 0).sum()):,} klaster")
                    with ec_right:
                        st.plotly_chart(
                            port_cluster_estimate_pie(
                                export_harbor_clusters,
                                port_col="pelabuhan_muat",
                                selected_harbor=sel_exp_cluster_harbor,
                                title=f"Estimasi Komposisi Klaster Ekspor · {sel_exp_cluster_harbor} (2025)",
                            ),
                            width="stretch",
                        )

            if not harbor_origins_df.empty:
                st.subheader("Detail Provinsi Pengirim per Pelabuhan Muat di Jawa Timur, Bali, NTB & NTT (2025)")
                active_origins = harbor_origins_df[harbor_origins_df["value_usd_2025"] > 0].copy()
                harbor_order = (
                    active_origins.groupby("pelabuhan_muat")["value_usd_2025"]
                    .sum()
                    .sort_values(ascending=False)
                    .index.tolist()
                )
                ho_left, ho_right = st.columns([1.0, 1.5], vertical_alignment="top")
                with ho_left:
                    selected_harbor = st.selectbox(
                        "Pilih pelabuhan muat",
                        harbor_order,
                        key="reg5_harbor_origin_select",
                    )
                    h_sub = active_origins[active_origins["pelabuhan_muat"] == selected_harbor].sort_values(
                        "value_usd_2025", ascending=False
                    )
                    h_total = float(h_sub["value_usd_2025"].sum())
                    h_top_prov = str(h_sub.iloc[0]["origin_province"]).title() if not h_sub.empty else "-"
                    h_top_share = float(h_sub.iloc[0]["share_of_harbor_pct_2025"]) if not h_sub.empty else 0.0
                    st.metric("Total Nilai Ekspor Pelabuhan", _usd(h_total))
                    st.metric("Provinsi Pengirim", f"{len(h_sub):,} provinsi")
                    st.metric("Provinsi Pengirim Terbesar", h_top_prov, f"{h_top_share:.1f}% dari total")
                with ho_right:
                    st.plotly_chart(
                        harbor_top_origin_provinces_pie(active_origins, selected_harbor),
                        width="stretch",
                    )

            st.subheader("Rincian Potensi & Nilai Ekspor per Pelabuhan Muat (2024–2025)")
            table_cols = [
                "province",
                "pelabuhan_muat",
                "lokasi_provinsi_pelabuhan",
                "port_scope",
                "port_type",
                "weight_kg_2024",
                "weight_kg_2025",
                "value_usd_2024",
                "value_usd_2025",
                "share_pct_2025",
                "yoy_pct",
            ]
            disp_src = filtered_ports.copy()
            if show_export_cluster_est and not export_harbor_dom.empty:
                disp_src = disp_src.merge(
                    export_harbor_dom[["province", "pelabuhan_muat", "dominant_cluster", "dominant_cluster_share_pct"]],
                    on=["province", "pelabuhan_muat"],
                    how="left",
                )
                table_cols.extend(["dominant_cluster", "dominant_cluster_share_pct"])
            disp_ports = disp_src[table_cols].sort_values(["province", "value_usd_2025"], ascending=[True, False]).copy()
            disp_ports["province"] = disp_ports["province"].map(lambda p: PROVINCE_SHORT_LABELS.get(p, p))
            disp_ports = disp_ports.rename(
                columns={
                    "province": "Provinsi Asal",
                    "pelabuhan_muat": "Pelabuhan Muat",
                    "lokasi_provinsi_pelabuhan": "Provinsi Lokasi Pelabuhan",
                    "port_scope": "Lokasi Muat",
                    "port_type": "Jenis Pelabuhan",
                    "weight_kg_2024": "Berat Bersih 2024 (kg)",
                    "weight_kg_2025": "Berat Bersih 2025 (kg)",
                    "value_usd_2024": "Nilai Ekspor 2024 (USD)",
                    "value_usd_2025": "Nilai Ekspor 2025 (USD)",
                    "share_pct_2025": "Porsi 2025 (%)",
                    "yoy_pct": "Pertumbuhan YoY (%)",
                    "dominant_cluster": "Klaster Dominan (Estimasi)",
                    "dominant_cluster_share_pct": "Porsi Klaster (%)",
                }
            )
            st.dataframe(
                disp_ports,
                width="stretch",
                hide_index=True,
                column_config={
                    "Berat Bersih 2024 (kg)": st.column_config.NumberColumn(format="%,.0f"),
                    "Berat Bersih 2025 (kg)": st.column_config.NumberColumn(format="%,.0f"),
                    "Nilai Ekspor 2024 (USD)": st.column_config.NumberColumn(format="USD %,.0f"),
                    "Nilai Ekspor 2025 (USD)": st.column_config.NumberColumn(format="USD %,.0f"),
                    "Porsi 2025 (%)": st.column_config.NumberColumn(format="%.2f%%"),
                    "Pertumbuhan YoY (%)": st.column_config.NumberColumn(format="%+.2f%%"),
                    "Porsi Klaster (%)": st.column_config.NumberColumn(format="%.1f%%"),
                },
            )

elif active_page == "Impor - Potensi Pelabuhan":
    imp_wb_path = find_import_port_workbook()
    if imp_wb_path is None:
        st.error("File data impor pelabuhan (`pelabuhan_import_2025.xlsx`) tidak ditemukan di `data/` atau folder utama proyek.")
    else:
        try:
            imp_ports, imp_summary, imp_clusters = load_import_port_data(str(imp_wb_path), imp_wb_path.stat().st_mtime)
        except Exception as error:
            st.error(f"Data impor pelabuhan gagal dimuat: {error}")
            imp_ports, imp_summary, imp_clusters = pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

        if not imp_ports.empty:
            ic1, ic2, ic3 = st.columns([1.5, 1.0, 1.0])
            with ic1:
                imp_prov_sel = st.multiselect(
                    "Provinsi pelabuhan bongkar",
                    REGIONAL_PROVINCES,
                    default=REGIONAL_PROVINCES,
                    key="import_port_provinces",
                )
            with ic2:
                imp_type_opts = ["Semua"] + sorted(imp_ports["port_type"].dropna().unique().tolist())
                imp_type_sel = st.selectbox("Jenis pelabuhan", imp_type_opts, key="import_port_type")
            with ic3:
                st.write("")
                show_imp_cluster_est = st.checkbox(
                    "Estimasi klaster dominan",
                    value=True,
                    key="import_port_show_cluster",
                )

            filt_imp = imp_ports[imp_ports["province"].isin(imp_prov_sel)].copy()
            if imp_type_sel != "Semua":
                filt_imp = filt_imp[filt_imp["port_type"] == imp_type_sel]

            _render_top_xlsx_download(
                top_download_slot,
                filt_imp,
                "impor_potensi_pelabuhan_2025.xlsx",
                sheet_name="Impor Pelabuhan",
            )

            tot_imp_25 = float(filt_imp["value_usd_2025"].sum())
            tot_imp_24 = float(filt_imp["value_usd_2024"].sum())
            tot_kg_25 = float(filt_imp["weight_kg_2025"].sum())
            yoy_imp = ((tot_imp_25 - tot_imp_24) / tot_imp_24 * 100) if tot_imp_24 > 0 else 0.0
            top_imp_row = filt_imp.sort_values("value_usd_2025", ascending=False).head(1)
            top_imp_name = str(top_imp_row.iloc[0]["pelabuhan_bongkar"]) if not top_imp_row.empty else "-"
            top_imp_val = float(top_imp_row.iloc[0]["value_usd_2025"]) if not top_imp_row.empty else 0.0

            ik1, ik2, ik3, ik4 = st.columns(4)
            ik1.metric("Total Nilai Impor CIF (2025)", _usd(tot_imp_25), f"{yoy_imp:+.2f}% YoY vs 2024")
            ik2.metric("Total Berat Bersih (2025)", f"{tot_kg_25:,.0f} kg", f"{int((filt_imp['value_usd_2025'] > 0).sum()):,} pelabuhan aktif")
            ik3.metric("Pelabuhan Bongkar Terbesar", top_imp_name, _usd(top_imp_val))
            ik4.metric("Cakupan Provinsi", f"{filt_imp['province'].nunique():,} provinsi", f"{len(filt_imp):,} entri pelabuhan")

            st.info(
                "Sumber: Publikasi BPS *Statistik Perdagangan Luar Negeri Impor 2025* — Lampiran 5 "
                "(*Impor Menurut Provinsi dan Pelabuhan Bongkar, 2024 dan 2025*) & Lampiran 6 (*HS 2 Digit per Provinsi*)."
            )

            col_l, col_r = st.columns([1.15, 1])
            with col_l:
                st.plotly_chart(import_port_ranking_bar(filt_imp), width="stretch")
            with col_r:
                st.plotly_chart(import_port_yoy_bar(filt_imp), width="stretch")

            imp_harbor_clusters = pd.DataFrame()
            imp_harbor_dom = pd.DataFrame()
            if show_imp_cluster_est and not imp_clusters.empty:
                imp_harbor_clusters, imp_harbor_dom = estimate_port_cluster_breakdown(
                    filt_imp, imp_clusters, port_col="pelabuhan_bongkar", prov_value_col="value_usd_2025"
                )
                st.warning(
                    "Estimasi Klaster Dominan per Pelabuhan: BPS tidak merinci HS 2-digit per pelabuhan bongkar, "
                    "sehingga komposisi klaster tiap pelabuhan diestimasi secara proporsional dari Lampiran 6 HS 2-Digit masing-masing provinsi."
                )
                if not imp_harbor_clusters.empty:
                    st.subheader("Estimasi Komposisi Klaster per Pelabuhan Bongkar (2025)")
                    imp_harbor_order = (
                        imp_harbor_clusters.groupby("pelabuhan_bongkar")["estimated_value_usd"]
                        .sum()
                        .sort_values(ascending=False)
                        .index.tolist()
                    )
                    ic_left, ic_right = st.columns([1.0, 1.5], vertical_alignment="top")
                    with ic_left:
                        sel_imp_cluster_harbor = st.selectbox(
                            "Pilih pelabuhan bongkar",
                            imp_harbor_order,
                            key="import_cluster_harbor_select",
                        )
                        ic_sub = (
                            imp_harbor_clusters[imp_harbor_clusters["pelabuhan_bongkar"] == sel_imp_cluster_harbor]
                            .groupby("cluster_name", as_index=False)["estimated_value_usd"]
                            .sum()
                            .sort_values("estimated_value_usd", ascending=False)
                        )
                        ic_tot = float(ic_sub["estimated_value_usd"].sum())
                        ic_dom_name = str(ic_sub.iloc[0]["cluster_name"]) if not ic_sub.empty else "-"
                        ic_dom_share = (float(ic_sub.iloc[0]["estimated_value_usd"]) / ic_tot * 100) if ic_tot > 0 else 0.0
                        st.metric("Total Impor Pelabuhan (CIF)", _usd(ic_tot))
                        st.metric("Klaster Dominan (Estimasi)", ic_dom_name, f"{ic_dom_share:.1f}% dari pelabuhan")
                        st.metric("Jumlah Klaster Aktif", f"{int((ic_sub['estimated_value_usd'] > 0).sum()):,} klaster")
                    with ic_right:
                        st.plotly_chart(
                            port_cluster_estimate_pie(
                                imp_harbor_clusters,
                                port_col="pelabuhan_bongkar",
                                selected_harbor=sel_imp_cluster_harbor,
                                title=f"Estimasi Komposisi Klaster Impor · {sel_imp_cluster_harbor} (2025)",
                            ),
                            width="stretch",
                        )

            st.subheader("Rincian Impor Inbound per Pelabuhan Bongkar Regional V (2024–2025)")
            imp_cols = [
                "province",
                "pelabuhan_bongkar",
                "port_type",
                "weight_kg_2024",
                "weight_kg_2025",
                "value_usd_2024",
                "value_usd_2025",
                "share_pct_2025",
                "yoy_pct",
            ]
            disp_imp_src = filt_imp.copy()
            if show_imp_cluster_est and not imp_harbor_dom.empty:
                disp_imp_src = disp_imp_src.merge(
                    imp_harbor_dom[["province", "pelabuhan_bongkar", "dominant_cluster", "dominant_cluster_share_pct"]],
                    on=["province", "pelabuhan_bongkar"],
                    how="left",
                )
                imp_cols.extend(["dominant_cluster", "dominant_cluster_share_pct"])
            disp_imp = disp_imp_src[imp_cols].sort_values(["province", "value_usd_2025"], ascending=[True, False]).copy()
            disp_imp["province"] = disp_imp["province"].map(lambda p: PROVINCE_SHORT_LABELS.get(p, p))
            disp_imp = disp_imp.rename(
                columns={
                    "province": "Provinsi",
                    "pelabuhan_bongkar": "Pelabuhan Bongkar",
                    "port_type": "Jenis Pelabuhan",
                    "weight_kg_2024": "Berat Bersih 2024 (kg)",
                    "weight_kg_2025": "Berat Bersih 2025 (kg)",
                    "value_usd_2024": "Nilai Impor CIF 2024 (USD)",
                    "value_usd_2025": "Nilai Impor CIF 2025 (USD)",
                    "share_pct_2025": "Porsi Provinsi 2025 (%)",
                    "yoy_pct": "Pertumbuhan YoY (%)",
                    "dominant_cluster": "Klaster Dominan (Estimasi)",
                    "dominant_cluster_share_pct": "Porsi Klaster (%)",
                }
            )
            st.dataframe(
                disp_imp,
                width="stretch",
                hide_index=True,
                column_config={
                    "Berat Bersih 2024 (kg)": st.column_config.NumberColumn(format="%,.0f"),
                    "Berat Bersih 2025 (kg)": st.column_config.NumberColumn(format="%,.0f"),
                    "Nilai Impor CIF 2024 (USD)": st.column_config.NumberColumn(format="USD %,.0f"),
                    "Nilai Impor CIF 2025 (USD)": st.column_config.NumberColumn(format="USD %,.0f"),
                    "Porsi Provinsi 2025 (%)": st.column_config.NumberColumn(format="%.2f%%"),
                    "Pertumbuhan YoY (%)": st.column_config.NumberColumn(format="%+.2f%%"),
                    "Porsi Klaster (%)": st.column_config.NumberColumn(format="%.1f%%"),
                },
            )

st.caption(f"Direktori: {workbook_path.name} · {len(directory_data):,} baris · Nilai ekspor: {export_source}")