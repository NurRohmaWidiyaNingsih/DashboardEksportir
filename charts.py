from __future__ import annotations

from itertools import combinations
from textwrap import wrap

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


COLORS = {
    "navy": "#153B5C",
    "deep": "#1B5685",
    "blue": "#2878B8",
    "azure": "#4296D0",
    "sky": "#69B2E2",
    "ice": "#9CCDEA",
    "pale": "#D5EAF7",
    "ink": "#142B45",
    "muted": "#647B91",
}
BLUE_SEQUENCE = [
    COLORS["navy"], COLORS["deep"], COLORS["blue"], COLORS["azure"],
    COLORS["sky"], COLORS["ice"], "#5C79A6", "#779BC0", "#A4B8D0", "#C2D3E2",
]
PROVINCE_COLORS = {
    "JAWA TIMUR": "#153B5C",
    "BALI": "#2878B8",
    "NUSA TENGGARA BARAT": "#4296D0",
    "NUSA TENGGARA TIMUR": "#78B8E1",
}
EXPORTER_COLORS = {
    "Spesialis (1 Kategori)": "#1B5685",
    "Multi-Sektor (2-3 Kategori)": "#4296D0",
    "Generalis / Trading House (>3 Kategori)": "#91C5E5",
}
CLUSTER_COLORS = {
    "Pertanian & Perkebunan": "#2E8B57",
    "Peternakan & Perikanan": "#1F78B4",
    "Makanan, Minuman & Tembakau Olahan": "#D97706",
    "Kayu, Kertas & Furnitur": "#8B5CF6",
    "Tekstil, Garmen, Kulit & Alas Kaki": "#E11D48",
    "Kimia, Farmasi, Plastik & Karet": "#0D9488",
    "Logam, Perhiasan, Keramik & Kaca": "#153B5C",
    "Mesin, Elektronik, Kendaraan & Instrumen": "#2563EB",
    "Mineral & Energi": "#64748B",
    "Lain-lain & Tidak Terklasifikasi": "#7C93A8",
    "Tidak Terklasifikasi": "#94A3B8",
}
PROVINCE_SHORT_LABELS = {
    "JAWA TIMUR": "Jawa Timur",
    "BALI": "Bali",
    "NUSA TENGGARA BARAT": "NTB",
    "NUSA TENGGARA TIMUR": "NTT",
}


def _style(fig: go.Figure, height: int = 410) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=12, r=16, t=48, b=16),
        font=dict(family="Aptos, Segoe UI, sans-serif", color=COLORS["ink"], size=12),
        title_font=dict(size=16, color=COLORS["ink"]),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend_title_text="",
    )
    fig.update_xaxes(showgrid=True, gridcolor="#E4ECF3", zeroline=False)
    fig.update_yaxes(showgrid=False, zeroline=False)
    return fig


def build_pareto_table(df: pd.DataFrame, group_col: str, value_col: str) -> pd.DataFrame:
    """Bentuk tabel kontribusi dan kumulatif Pareto untuk kolom kategori dan nilai."""
    columns = [group_col, value_col, "share_pct", "cum_pct", "in_pareto_80", "pareto_status"]
    if df.empty or group_col not in df.columns or value_col not in df.columns:
        return pd.DataFrame(columns=columns)

    grouped = (
        df.groupby(group_col, as_index=False, dropna=False)[value_col]
        .sum()
        .sort_values(value_col, ascending=False)
        .reset_index(drop=True)
    )
    total = grouped[value_col].sum()
    if total == 0:
        grouped["share_pct"] = 0.0
    else:
        grouped["share_pct"] = grouped[value_col] / total * 100
    grouped["cum_pct"] = grouped["share_pct"].cumsum()
    grouped["in_pareto_80"] = grouped["cum_pct"].shift(1, fill_value=0) < 80.0
    grouped["pareto_status"] = grouped["in_pareto_80"].map(
        {True: "Masuk 80% (Fokus Utama)", False: "Ekor 20%"}
    )
    return grouped[columns]


def pareto_chart(
    df: pd.DataFrame,
    group_col: str,
    value_col: str,
    title: str,
    value_label: str = "Nilai",
    value_prefix: str = "",
    unit_suffix: str = "",
) -> go.Figure:
    """Tampilkan batang kontribusi dan garis persentase kumulatif Pareto."""
    table = build_pareto_table(df, group_col, value_col)
    focus_color = "#174f82"
    tail_color = "#9fb3c8"
    bar_colors = [focus_color if included else tail_color for included in table["in_pareto_80"]]
    values = table[value_col].tolist()
    categories = table[group_col].astype("string").fillna("Tidak diketahui").tolist()
    hover_values = [
        [f"{value_prefix}{value:,.0f}{unit_suffix}", share]
        for value, share in zip(values, table["share_pct"], strict=False)
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=categories,
            y=values,
            marker_color=bar_colors,
            customdata=hover_values,
            name=value_label,
            hovertemplate=(
                f"{group_col}: %{{x}}<br>{value_label}: %{{customdata[0]}}"
                "<br>Kontribusi: %{customdata[1]:.1f}%<extra></extra>"
            ),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=categories,
            y=table["cum_pct"].tolist(),
            mode="lines+markers",
            yaxis="y2",
            line=dict(color="#d9534f", width=2.5),
            marker=dict(color="#d9534f", size=7),
            customdata=table["share_pct"].tolist(),
            name="% Kumulatif",
            hovertemplate=(
                f"{group_col}: %{{x}}<br>Kontribusi: %{{customdata:.1f}}%"
                "<br>Kumulatif: %{y:.1f}%<extra></extra>"
            ),
        )
    )
    included_positions = [idx for idx, included in enumerate(table["in_pareto_80"]) if included]
    if included_positions and len(included_positions) < len(table):
        split_x = included_positions[-1] + 0.5
        fig.add_shape(
            type="line",
            x0=split_x,
            x1=split_x,
            y0=0,
            y1=1,
            xref="x",
            yref="paper",
            line=dict(color="#d9534f", width=2, dash="dash"),
        )
        fig.add_annotation(
            x=split_x,
            y=1.02,
            xref="x",
            yref="paper",
            text="Batas 80%",
            showarrow=False,
            xanchor="center",
            yanchor="bottom",
            font=dict(size=11, color="#d9534f"),
        )
    fig.update_layout(
        title=dict(text=title, x=0.01, xanchor="left", y=1, yanchor="top"),
        xaxis_title={
            "cluster_name": "Segmen industri",
            "destination": "Negara tujuan",
            "kabupaten_kota": "Kabupaten/Kota",
            "province": "Provinsi",
        }.get(group_col, group_col.replace("_", " ").title()),
        yaxis_title=value_label,
        yaxis=dict(tickprefix=value_prefix, ticksuffix=unit_suffix),
        yaxis2=dict(title="% Kumulatif", overlaying="y", side="right", range=[0, 105], ticksuffix="%"),
        bargap=0.25,
        legend=dict(orientation="h", x=0, xanchor="left", y=-0.62, yanchor="top"),
    )
    wrapped_categories = [
        "<br>".join(wrap(category, width=19, break_long_words=False, break_on_hyphens=False))
        for category in categories
    ]
    fig.update_xaxes(
        tickmode="array",
        tickvals=categories,
        ticktext=wrapped_categories,
        tickangle=-25,
        tickfont=dict(size=10),
        automargin=True,
    )
    fig = _style(fig, max(600, min(900, 40 * len(table) + 320)))
    fig.update_layout(margin=dict(l=64, r=72, t=96, b=250))
    return fig


def category_donut(frame: pd.DataFrame) -> go.Figure:
    counts = frame.explode("category_list")["category_list"].value_counts().rename_axis("Kategori").reset_index(name="Jumlah eksportir")
    fig = px.pie(counts, names="Kategori", values="Jumlah eksportir", hole=0.58, color_discrete_sequence=BLUE_SEQUENCE)
    fig.update_traces(hovertemplate="%{label}<br>Eksportir terkait: %{value}<br>Proporsi: %{percent}<extra></extra>", textposition="inside", texttemplate="%{percent}", insidetextfont=dict(color="white", size=15))
    fig.update_layout(title="Komposisi Komoditas", legend=dict(orientation="h", y=-0.15))
    return _style(fig, 560)


def top_districts(frame: pd.DataFrame) -> go.Figure:
    counts = frame.groupby(["kabupaten_kota", "province"], as_index=False).size().rename(columns={"size": "Jumlah eksportir"})
    counts = counts.nlargest(15, "Jumlah eksportir").sort_values("Jumlah eksportir")
    fig = px.bar(counts, x="Jumlah eksportir", y="kabupaten_kota", color="province", orientation="h", color_discrete_map=PROVINCE_COLORS, hover_data={"province": True, "Jumlah eksportir": True})
    fig.update_layout(title="15 Kabupaten/Kota dengan Eksportir Terbanyak", yaxis_title="Kabupaten/Kota", xaxis_title="Jumlah eksportir", legend_title="Provinsi")
    fig.update_traces(hovertemplate="%{y}<br>Provinsi: %{fullData.name}<br>Eksportir: %{x}<extra></extra>", texttemplate="%{x:,.0f}", textposition="outside", cliponaxis=False)
    return _style(fig, 500)


def province_sector_mix(frame: pd.DataFrame) -> go.Figure:
    exploded = frame[["province", "category_list"]].explode("category_list")
    counts = exploded.groupby(["province", "category_list"], as_index=False).size().rename(columns={"size": "Jumlah"})
    fig = px.bar(counts, x="province", y="Jumlah", color="category_list", barmode="stack", color_discrete_sequence=BLUE_SEQUENCE)
    fig.update_layout(title="Komposisi Sektor per Provinsi (100%)", barnorm="percent", xaxis_title="Provinsi", yaxis_title="Persentase", yaxis_ticksuffix="%", legend_title="Kategori", legend=dict(orientation="h", y=-0.35))
    fig.update_traces(hovertemplate="Provinsi: %{x}<br>Kategori: %{fullData.name}<br>Proporsi: %{y:.1f}%<extra></extra>", texttemplate="%{y:.0f}%", textposition="inside", insidetextfont=dict(color="white", size=10))
    return _style(fig, 510)


def cooccurrence_heatmap(frame: pd.DataFrame) -> go.Figure:
    categories = sorted({category for items in frame["category_list"] for category in items})
    matrix = pd.DataFrame(0, index=categories, columns=categories, dtype=int)
    for items in frame["category_list"]:
        unique_items = sorted(set(items))
        for left, right in combinations(unique_items, 2):
            matrix.loc[left, right] += 1
            matrix.loc[right, left] += 1
        for category in unique_items:
            matrix.loc[category, category] += 1
    fig = go.Figure(go.Heatmap(z=matrix.values, x=matrix.columns, y=matrix.index, text=matrix.values, texttemplate="%{text}", textfont=dict(size=10, color=COLORS["ink"]), colorscale=[[0, "#F2F6FA"], [0.35, COLORS["sky"]], [1, COLORS["navy"]]], hovertemplate="Kategori 1: %{y}<br>Kategori 2: %{x}<br>Jumlah perusahaan bersama: %{z}<extra></extra>", colorbar=dict(title="Jumlah")))
    fig.update_layout(title="Ko-okurensi Kategori Komoditas", xaxis_title="Kategori", yaxis_title="Kategori", xaxis_tickangle=-35, height=max(470, min(740, 34 * len(categories) + 180)))
    return _style(fig, fig.layout.height)


def exporter_type_by_province(frame: pd.DataFrame) -> go.Figure:
    counts = frame.groupby(["province", "exporter_type"], as_index=False, observed=False).size().rename(columns={"size": "Jumlah eksportir"})
    fig = px.bar(counts, x="province", y="Jumlah eksportir", color="exporter_type", barmode="group", color_discrete_map=EXPORTER_COLORS, category_orders={"exporter_type": list(EXPORTER_COLORS)})
    fig.update_layout(title="Spesialis dan Generalis per Provinsi", xaxis_title="Provinsi", yaxis_title="Jumlah eksportir", legend_title="Tipe eksportir", legend=dict(orientation="h", y=-0.25))
    fig.update_traces(hovertemplate="Provinsi: %{x}<br>Tipe: %{fullData.name}<br>Eksportir: %{y}<extra></extra>", texttemplate="%{y:,.0f}", textposition="outside", cliponaxis=False)
    return _style(fig, 470)


def contact_completeness(frame: pd.DataFrame) -> go.Figure:
    fields = {"telp": "Telepon", "fax": "Fax", "email": "Email", "website": "Website", "Verifikasi": "Verifikasi"}
    rows = []
    for province, group in frame.groupby("province"):
        for column, label in fields.items():
            present = group[column].astype("string").fillna("").str.strip().ne("").sum()
            rows.append({"Provinsi": province, "Kolom": label, "Kelengkapan": 100 * present / len(group) if len(group) else 0})
    completeness = pd.DataFrame(rows)
    fig = px.bar(completeness, x="Provinsi", y="Kelengkapan", color="Kolom", barmode="group", color_discrete_sequence=BLUE_SEQUENCE)
    fig.update_layout(title="Kelengkapan Data Kontak per Provinsi", xaxis_title="Provinsi", yaxis_title="Baris terisi", yaxis_ticksuffix="%", legend_title="Kolom", legend=dict(orientation="h", y=-0.25))
    fig.update_traces(hovertemplate="Provinsi: %{x}<br>Kolom: %{fullData.name}<br>Kelengkapan: %{y:.1f}%<extra></extra>", texttemplate="%{y:.0f}%", textposition="outside", cliponaxis=False)
    return _style(fig, 470)


def cluster_revenue_donut(frame: pd.DataFrame) -> go.Figure:
    revenue = frame.groupby("cluster_name", as_index=False)["value_usd"].sum().sort_values("value_usd", ascending=False)
    fig = px.pie(revenue, names="cluster_name", values="value_usd", hole=0.56, color_discrete_sequence=BLUE_SEQUENCE)
    fig.update_traces(hovertemplate="Klaster: %{label}<br>Revenue: USD %{value:,.0f}<br>Kontribusi: %{percent}<extra></extra>", textposition="inside", texttemplate="%{percent}", insidetextfont=dict(color="white", size=15))
    fig.update_layout(title="Kontribusi Revenue per Klaster", legend=dict(orientation="h", y=-0.2))
    return _style(fig, 560)


def destination_revenue(frame: pd.DataFrame) -> go.Figure:
    revenue = frame.groupby("destination", as_index=False)["value_usd"].sum().sort_values("value_usd", ascending=True)
    if len(revenue) > 20:
        revenue = revenue.nlargest(20, "value_usd").sort_values("value_usd", ascending=True)
    fig = px.bar(revenue, x="value_usd", y="destination", orientation="h", color="value_usd", color_continuous_scale=["#D5EAF7", COLORS["blue"], COLORS["navy"]])
    title = "20 Negara Tujuan dengan Revenue Terbesar" if len(frame["destination"].unique()) > 20 else "Peringkat Negara Tujuan"
    fig.update_layout(title=title, xaxis_title="Nilai ekspor (USD)", yaxis_title="Negara tujuan", coloraxis_showscale=False, xaxis_tickprefix="USD ", xaxis_tickformat="~s")
    fig.update_traces(hovertemplate="Negara: %{y}<br>Revenue: USD %{x:,.0f}<extra></extra>", texttemplate="USD %{x:,.0f}", textposition="outside", cliponaxis=False)
    return _style(fig, max(400, min(620, 34 * len(revenue) + 110)))


def cluster_revenue_ranking(frame: pd.DataFrame) -> go.Figure:
    revenue = frame.groupby("cluster_name", as_index=False)["value_usd"].sum().sort_values("value_usd", ascending=True)
    fig = px.bar(revenue, x="value_usd", y="cluster_name", orientation="h", color="value_usd", color_continuous_scale=["#D5EAF7", COLORS["blue"], COLORS["navy"]])
    destinations = frame["destination"].dropna().unique() if "destination" in frame.columns else []
    is_estimated = frame["is_estimated"].any() if "is_estimated" in frame.columns else False
    prefix = "Estimasi Revenue" if is_estimated else "Revenue"
    title = f"{prefix} per Segmen ke {destinations[0]}" if len(destinations) == 1 else f"{prefix} per Segmen Industri"
    fig.update_layout(title=title, xaxis_title="Revenue ekspor (USD)", yaxis_title="Segmen industri", coloraxis_showscale=False, xaxis_tickprefix="USD ", xaxis_tickformat="~s")
    fig.update_traces(hovertemplate="Klaster: %{y}<br>Revenue: USD %{x:,.0f}<extra></extra>", texttemplate="USD %{x:,.0f}", textposition="outside", cliponaxis=False)
    return _style(fig, max(410, min(650, 38 * len(revenue) + 130)))


def province_revenue_contribution(frame: pd.DataFrame) -> go.Figure:
    revenue = frame.groupby("province", as_index=False)["value_usd"].sum().sort_values("value_usd", ascending=False)
    fig = px.bar(revenue, x="province", y="value_usd", color="province", color_discrete_map=PROVINCE_COLORS)
    destinations = frame["destination"].dropna().unique() if "destination" in frame.columns else []
    title = f"Revenue per Provinsi ke {destinations[0]}" if len(destinations) == 1 else "Kontribusi Revenue per Provinsi"
    fig.update_layout(title=title, xaxis_title="Provinsi pengirim", yaxis_title="Nilai ekspor (USD)", showlegend=False, yaxis_tickprefix="USD ", yaxis_tickformat="~s")
    fig.update_traces(hovertemplate="Provinsi: %{x}<br>Revenue: USD %{y:,.0f}<extra></extra>", texttemplate="USD %{y:,.0f}", textposition="outside", cliponaxis=False)
    return _style(fig, 430)


def regional_cluster_map(
    summary: pd.DataFrame,
    province_shapes: dict[str, dict[str, object]],
    selected_provinces: list[str],
    basis: str = "value_usd",
    title_prefix: str = "Ekspor",
    unit_label: str = "Eksportir",
) -> go.Figure:
    """Peta Regional V bergaya Power BI yang mewarnai provinsi sesuai klaster paling dominan."""
    fig = go.Figure()
    all_bounds = [data["bounds"] for data in province_shapes.values()]
    min_x = min(b[0] for b in all_bounds)
    max_x = max(b[1] for b in all_bounds)
    min_y = min(b[2] for b in all_bounds)
    max_y = max(b[3] for b in all_bounds)
    pad_x = (max_x - min_x) * 0.015
    pad_y = (max_y - min_y) * 0.05

    summary_by_prov = summary.set_index("province").to_dict("index")
    selected_set = set(selected_provinces)
    legend_clusters: list[str] = []

    for province, shape_data in province_shapes.items():
        info = summary_by_prov.get(province, {})
        cluster = str(info.get("dominant_cluster", "Tidak tersedia"))
        is_active = province in selected_set
        fill_color = CLUSTER_COLORS.get(cluster, "#4296D0") if is_active else "#DCE6F0"
        if is_active and cluster not in legend_clusters:
            legend_clusters.append(cluster)

        fig.add_shape(
            type="path",
            path=str(shape_data["path"]),
            fillcolor=fill_color,
            opacity=0.92 if is_active else 0.45,
            line=dict(color="#FFFFFF", width=1.6),
            layer="below",
        )

    for cluster in legend_clusters:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker=dict(size=12, color=CLUSTER_COLORS.get(cluster, "#4296D0"), symbol="square"),
                name=cluster,
                showlegend=True,
                hoverinfo="skip",
            )
        )

    xs, ys, labels, hovers, marker_colors = [], [], [], [], []
    for province, shape_data in province_shapes.items():
        cx, cy = shape_data["centroid"]
        info = summary_by_prov.get(province, {})
        cluster = str(info.get("dominant_cluster", "Tidak tersedia"))
        val = float(info.get("dominant_value", 0.0))
        share = float(info.get("share_pct", 0.0))
        top_3 = str(info.get("top_3_summary", "-"))
        is_active = province in selected_set

        metric_line = f"Nilai Ekspor: USD {val:,.0f}" if basis == "value_usd" else f"Jumlah {unit_label}: {val:,.0f}"
        status_note = "" if is_active else "<br><i>(Tidak dipilih pada filter)</i>"
        hover_text = (
            f"<b>{province}</b>{status_note}<br>"
            f"Klaster Dominan: <b>{cluster}</b><br>"
            f"{metric_line} ({share:.1%})<br><br>"
            f"<b>Top 3 Klaster:</b><br>{top_3}"
        )
        xs.append(cx)
        ys.append(cy)
        labels.append(PROVINCE_SHORT_LABELS.get(province, province))
        hovers.append(hover_text)
        marker_colors.append("#102A43" if is_active else "#94A3B8")

    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="markers",
            marker=dict(size=9, color=marker_colors, line=dict(color="#FFFFFF", width=1.8)),
            hovertext=hovers,
            hoverinfo="text",
            showlegend=False,
        )
    )

    for x_pos, y_pos, label in zip(xs, ys, labels):
        fig.add_annotation(
            x=x_pos,
            y=y_pos,
            text=f"<b>{label}</b>",
            showarrow=False,
            yshift=16,
            font=dict(size=12, color=COLORS["ink"], family="Aptos, Segoe UI, sans-serif"),
            bgcolor="rgba(255, 255, 255, 0.88)",
            bordercolor="#D7E3ED",
            borderwidth=1,
            borderpad=3,
        )

    title_suffix = "Nilai Ekspor (USD)" if basis == "value_usd" else f"Jumlah {unit_label}"
    fig.update_layout(
        title=f"{title_prefix} - Peta Dominasi Klaster per Provinsi · {title_suffix}",
        height=520,
        margin=dict(l=0, r=0, t=44, b=12),
        font=dict(family="Aptos, Segoe UI, sans-serif", color=COLORS["ink"], size=12),
        title_font=dict(size=16, color=COLORS["ink"]),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(234, 243, 250, 0.35)",
        legend=dict(
            orientation="v",
            yanchor="middle",
            y=0.5,
            xanchor="left",
            x=1.01,
            title_text="Klaster Dominan",
            font=dict(size=11),
        ),
        xaxis=dict(range=[min_x - pad_x, max_x + pad_x], constrain="domain", visible=False, showgrid=False, zeroline=False),
        yaxis=dict(
            range=[max_y + pad_y, min_y - pad_y],
            scaleanchor="x",
            scaleratio=1,
            constrain="domain",
            visible=False,
            showgrid=False,
            zeroline=False,
        ),
    )
    return fig


def port_location_split_bar(port_df: pd.DataFrame) -> go.Figure:
    """Grafik batang bertumpuk komposisi ekspor Dalam Provinsi vs Luar Provinsi dari data pelabuhan terfilter."""
    fig = go.Figure()
    if port_df.empty:
        fig.update_layout(title="Komposisi Pelabuhan Muat: Dalam vs Luar Provinsi (2025)")
        return _style(fig, 380)

    agg = (
        port_df.groupby(["province", "port_scope"], as_index=False)["value_usd_2025"]
        .sum()
    )
    piv = agg.pivot(index="province", columns="port_scope", values="value_usd_2025").fillna(0.0)
    for col in ("Dalam Provinsi", "Luar Provinsi"):
        if col not in piv.columns:
            piv[col] = 0.0
    piv["total"] = piv["Dalam Provinsi"] + piv["Luar Provinsi"]
    piv = piv[piv["total"] > 0].sort_values("total", ascending=False)
    if piv.empty:
        fig.update_layout(title="Komposisi Pelabuhan Muat: Dalam vs Luar Provinsi (2025)")
        return _style(fig, 380)

    labels = [PROVINCE_SHORT_LABELS.get(p, p) for p in piv.index]
    dalam_pct = (piv["Dalam Provinsi"] / piv["total"] * 100).tolist()
    luar_pct = (piv["Luar Provinsi"] / piv["total"] * 100).tolist()

    fig.add_trace(
        go.Bar(
            name="Dalam Provinsi",
            x=labels,
            y=dalam_pct,
            customdata=piv["Dalam Provinsi"].tolist(),
            text=[f"{v:.1f}%" if v > 0 else "" for v in dalam_pct],
            textposition="inside",
            marker_color=COLORS["blue"],
            hovertemplate="<b>%{x}</b><br>Dalam Provinsi: %{y:.2f}%<br>Nilai: USD %{customdata:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Luar Provinsi",
            x=labels,
            y=luar_pct,
            customdata=piv["Luar Provinsi"].tolist(),
            text=[f"{v:.1f}%" if v > 0 else "" for v in luar_pct],
            textposition="inside",
            marker_color="#F59E0B",
            hovertemplate="<b>%{x}</b><br>Luar Provinsi: %{y:.2f}%<br>Nilai: USD %{customdata:,.0f}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Porsi Muat Ekspor: Pelabuhan Dalam vs Luar Provinsi (2025)",
        barmode="stack",
        yaxis_title="Persentase Nilai Ekspor Terfilter (%)",
        yaxis_range=[0, 105],
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return _style(fig, 400)


def port_pareto_bar(port_df: pd.DataFrame, top_n: int = 15) -> go.Figure:
    """Grafik peringkat nilai ekspor (USD) per pelabuhan muat dan provinsi asal (Top N)."""
    active = port_df[port_df["value_usd_2025"] > 0].copy()
    if active.empty:
        fig = go.Figure()
        fig.update_layout(title="Peringkat Pelabuhan Muat Ekspor (2025)")
        return _style(fig, 400)

    top = active.sort_values("value_usd_2025", ascending=False).head(top_n).sort_values("value_usd_2025", ascending=True)
    top["label"] = top.apply(
        lambda r: f"{r['pelabuhan_muat']} ({PROVINCE_SHORT_LABELS.get(r['province'], r['province'])})",
        axis=1,
    )
    colors = [COLORS["blue"] if s == "Dalam Provinsi" else "#F59E0B" for s in top["port_scope"]]

    fig = go.Figure(
        go.Bar(
            x=top["value_usd_2025"],
            y=top["label"],
            orientation="h",
            marker_color=colors,
            customdata=list(zip(top["port_scope"], top["share_pct_2025"], top["port_type"])),
            text=[f"USD {v/1e6:,.1f} jt ({s:.1f}%)" for v, s in zip(top["value_usd_2025"], top["share_pct_2025"])],
            textposition="outside",
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Nilai Ekspor 2025: USD %{x:,.0f}<br>"
                "Porsi Provinsi: %{customdata[1]:.2f}%<br>"
                "Lokasi Muat: %{customdata[0]} · %{customdata[2]}<extra></extra>"
            ),
        )
    )
    max_x = float(top["value_usd_2025"].max()) if not top.empty else 1.0
    fig.update_layout(
        title=f"Top {len(top)} Pelabuhan Muat Ekspor (2025)",
        xaxis_title="Nilai Ekspor FOB (USD)",
        xaxis_range=[0, max_x * 1.32],
    )
    return _style(fig, max(400, min(640, 32 * len(top) + 110)))


def port_yoy_comparison_bar(port_df: pd.DataFrame, top_n: int = 12) -> go.Figure:
    """Perbandingan nilai ekspor FOB (USD) 2024 vs 2025 untuk pelabuhan muat utama."""
    active = port_df[(port_df["value_usd_2024"] > 0) | (port_df["value_usd_2025"] > 0)].copy()
    fig = go.Figure()
    if active.empty:
        fig.update_layout(title="Perbandingan Nilai Ekspor Pelabuhan Muat: 2024 vs 2025")
        return _style(fig, 380)

    top = active.sort_values("value_usd_2025", ascending=False).head(top_n).copy()
    top["label"] = top.apply(
        lambda r: f"{r['pelabuhan_muat']} ({PROVINCE_SHORT_LABELS.get(r['province'], r['province'])})",
        axis=1,
    )

    fig.add_trace(
        go.Bar(
            name="2024",
            x=top["label"],
            y=top["value_usd_2024"],
            marker_color=COLORS["sky"],
            hovertemplate="<b>%{x}</b><br>2024: USD %{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="2025",
            x=top["label"],
            y=top["value_usd_2025"],
            marker_color=COLORS["navy"],
            customdata=top["yoy_pct"],
            hovertemplate="<b>%{x}</b><br>2025: USD %{y:,.0f}<br>YoY: %{customdata:+.2f}%<extra></extra>",
        )
    )
    fig.update_layout(
        title=f"Perbandingan Nilai Ekspor Pelabuhan Muat Utama: 2024 vs 2025 (Top {len(top)})",
        barmode="group",
        yaxis_title="Nilai Ekspor FOB (USD)",
        xaxis_tickangle=-25,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return _style(fig, 430)


def harbor_top_origin_provinces_pie(origins_df: pd.DataFrame, selected_harbor: str, top_n: int = 8) -> go.Figure:
    """Diagram donat/pie provinsi asal yang mengirim ekspor melalui satu pelabuhan muat terpilih (2025)."""
    sub = origins_df[
        (origins_df["pelabuhan_muat"] == selected_harbor) & (origins_df["value_usd_2025"] > 0)
    ].copy()
    if sub.empty:
        fig = go.Figure()
        fig.update_layout(title=f"Provinsi Asal Pengirim melalui {selected_harbor} (2025)")
        return _style(fig, 440)

    sub = sub.sort_values("value_usd_2025", ascending=False).copy()
    sub["prov_label"] = sub["origin_province"].map(lambda p: PROVINCE_SHORT_LABELS.get(p, p.title()))
    if len(sub) > top_n:
        top = sub.iloc[:top_n][["prov_label", "value_usd_2025"]].copy()
        others_val = float(sub.iloc[top_n:]["value_usd_2025"].sum())
        if others_val > 0:
            top = pd.concat([top, pd.DataFrame([{"prov_label": "Lainnya", "value_usd_2025": others_val}])], ignore_index=True)
    else:
        top = sub[["prov_label", "value_usd_2025"]].copy()

    color_map = {PROVINCE_SHORT_LABELS.get(k, k): v for k, v in PROVINCE_COLORS.items()}
    palette = BLUE_SEQUENCE + ["#F59E0B", "#10B981", "#6366F1", "#94A3B8"]
    colors = [color_map.get(lbl, palette[i % len(palette)]) for i, lbl in enumerate(top["prov_label"])]

    fig = px.pie(
        top,
        names="prov_label",
        values="value_usd_2025",
        hole=0.52,
    )
    fig.update_traces(
        marker=dict(colors=colors),
        hovertemplate="Provinsi Asal: %{label}<br>Nilai Ekspor 2025: USD %{value:,.0f}<br>Porsi: %{percent}<extra></extra>",
        textposition="inside",
        texttemplate="%{percent}",
        insidetextfont=dict(color="white", size=13),
    )
    fig.update_layout(
        title=f"Komposisi Provinsi Pengirim via {selected_harbor} (2025)",
        legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=1.02),
    )
    return _style(fig, 440)


def port_cluster_estimate_pie(
    harbor_clusters_df: pd.DataFrame,
    port_col: str,
    selected_harbor: str,
    title: str | None = None,
) -> go.Figure:
    """Diagram donat/pie estimasi komposisi klaster komoditas untuk satu pelabuhan terpilih (2025)."""
    fig = go.Figure()
    sub = harbor_clusters_df[harbor_clusters_df[port_col] == selected_harbor].copy()
    if sub.empty:
        fig.update_layout(title=title or f"Estimasi Komposisi Klaster · {selected_harbor} (2025)")
        return _style(fig, 440)

    agg = (
        sub.groupby("cluster_name", as_index=False)["estimated_value_usd"]
        .sum()
        .sort_values("estimated_value_usd", ascending=False)
    )
    agg = agg[agg["estimated_value_usd"] > 0]
    if agg.empty:
        fig.update_layout(title=title or f"Estimasi Komposisi Klaster · {selected_harbor} (2025)")
        return _style(fig, 440)

    fig = px.pie(
        agg,
        names="cluster_name",
        values="estimated_value_usd",
        hole=0.52,
        color="cluster_name",
        color_discrete_map=CLUSTER_COLORS,
    )
    fig.update_traces(
        hovertemplate="Klaster: %{label}<br>Estimasi Nilai 2025: USD %{value:,.0f}<br>Porsi: %{percent}<extra></extra>",
        textposition="inside",
        texttemplate="%{percent}",
        insidetextfont=dict(color="white", size=13),
    )
    fig.update_layout(
        title=title or f"Estimasi Komposisi Klaster · {selected_harbor} (2025)",
        legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=1.02),
    )
    return _style(fig, 440)


def port_cluster_estimate_bar(
    harbor_clusters_df: pd.DataFrame,
    port_col: str,
    title: str = "Estimasi Komposisi Klaster Komoditas per Pelabuhan (2025)",
    top_n: int = 12,
) -> go.Figure:
    """Grafik batang bertumpuk estimasi nilai ekspor/impor per klaster pada pelabuhan teratas."""
    fig = go.Figure()
    if harbor_clusters_df.empty:
        fig.update_layout(title=title)
        return _style(fig, 380)

    df = harbor_clusters_df.copy()
    df["port_label"] = df.apply(
        lambda r: f"{r[port_col]} ({PROVINCE_SHORT_LABELS.get(r['province'], r['province'])})",
        axis=1,
    )
    top_labels = (
        df.groupby("port_label")["estimated_value_usd"]
        .sum()
        .sort_values(ascending=False)
        .head(top_n)
        .index.tolist()
    )
    sub = df[df["port_label"].isin(top_labels)].copy()
    ordered_labels = list(reversed(top_labels))

    cluster_order = (
        sub.groupby("cluster_name")["estimated_value_usd"]
        .sum()
        .sort_values(ascending=False)
        .index.tolist()
    )
    for cluster in cluster_order:
        c_sub = sub[sub["cluster_name"] == cluster].set_index("port_label").reindex(ordered_labels).fillna(0.0)
        fig.add_trace(
            go.Bar(
                name=cluster,
                y=ordered_labels,
                x=c_sub["estimated_value_usd"].tolist(),
                orientation="h",
                marker_color=CLUSTER_COLORS.get(cluster, COLORS["blue"]),
                customdata=c_sub["cluster_share_pct"].tolist(),
                hovertemplate=(
                    "<b>%{y}</b><br>"
                    f"Klaster: {cluster}<br>"
                    "Estimasi Nilai 2025: USD %{x:,.0f}<br>"
                    "Porsi Klaster Provinsi: %{customdata:.1f}%<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        title=title,
        barmode="stack",
        xaxis_title="Estimasi Nilai (USD)",
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="left", x=0),
    )
    return _style(fig, max(420, min(660, 36 * len(ordered_labels) + 150)))


def import_port_ranking_bar(port_df: pd.DataFrame, top_n: int = 15) -> go.Figure:
    """Grafik peringkat nilai impor CIF (USD) per pelabuhan bongkar Regional V (2025)."""
    active = port_df[port_df["value_usd_2025"] > 0].copy()
    if active.empty:
        fig = go.Figure()
        fig.update_layout(title="Peringkat Pelabuhan Bongkar Impor (2025)")
        return _style(fig, 400)

    top = active.sort_values("value_usd_2025", ascending=False).head(top_n).sort_values("value_usd_2025", ascending=True)
    top["label"] = top.apply(
        lambda r: f"{r['pelabuhan_bongkar']} ({PROVINCE_SHORT_LABELS.get(r['province'], r['province'])})",
        axis=1,
    )
    colors = [PROVINCE_COLORS.get(p, COLORS["blue"]) for p in top["province"]]

    fig = go.Figure(
        go.Bar(
            x=top["value_usd_2025"],
            y=top["label"],
            orientation="h",
            marker_color=colors,
            customdata=list(zip(top["share_pct_2025"], top["port_type"], top["weight_kg_2025"])),
            text=[f"USD {v/1e6:,.1f} jt ({s:.1f}%)" for v, s in zip(top["value_usd_2025"], top["share_pct_2025"])],
            textposition="outside",
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Nilai Impor CIF 2025: USD %{x:,.0f}<br>"
                "Porsi Provinsi: %{customdata[0]:.2f}%<br>"
                "Jenis: %{customdata[1]}<br>"
                "Berat Bersih 2025: %{customdata[2]:,.0f} kg<extra></extra>"
            ),
        )
    )
    max_x = float(top["value_usd_2025"].max()) if not top.empty else 1.0
    fig.update_layout(
        title=f"Top {len(top)} Pelabuhan Bongkar Impor Regional V (2025)",
        xaxis_title="Nilai Impor CIF (USD)",
        xaxis_range=[0, max_x * 1.32],
    )
    return _style(fig, max(400, min(640, 32 * len(top) + 110)))


def import_port_yoy_bar(port_df: pd.DataFrame, top_n: int = 12) -> go.Figure:
    """Perbandingan nilai impor CIF (USD) 2024 vs 2025 untuk pelabuhan bongkar utama."""
    active = port_df[(port_df["value_usd_2024"] > 0) | (port_df["value_usd_2025"] > 0)].copy()
    fig = go.Figure()
    if active.empty:
        fig.update_layout(title="Perbandingan Nilai Impor Pelabuhan Bongkar: 2024 vs 2025")
        return _style(fig, 380)

    top = active.sort_values("value_usd_2025", ascending=False).head(top_n).copy()
    top["label"] = top.apply(
        lambda r: f"{r['pelabuhan_bongkar']} ({PROVINCE_SHORT_LABELS.get(r['province'], r['province'])})",
        axis=1,
    )
    fig.add_trace(
        go.Bar(
            name="2024",
            x=top["label"],
            y=top["value_usd_2024"],
            marker_color=COLORS["sky"],
            hovertemplate="<b>%{x}</b><br>2024: USD %{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="2025",
            x=top["label"],
            y=top["value_usd_2025"],
            marker_color=COLORS["navy"],
            customdata=top["yoy_pct"],
            hovertemplate="<b>%{x}</b><br>2025: USD %{y:,.0f}<br>YoY: %{customdata:+.2f}%<extra></extra>",
        )
    )
    fig.update_layout(
        title=f"Perbandingan Nilai Impor Pelabuhan Bongkar Utama: 2024 vs 2025 (Top {len(top)})",
        barmode="group",
        yaxis_title="Nilai Impor CIF (USD)",
        xaxis_tickangle=-25,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return _style(fig, 430)



def province_city_cluster_map(
    city_summary: pd.DataFrame,
    city_shapes: dict[str, dict[str, object]],
    province: str,
    title_prefix: str = "Domestik",
    unit_label: str = "perusahaan",
) -> go.Figure:
    """Peta kabupaten/kota pada satu provinsi yang mewarnai wilayah sesuai klaster dominan."""
    fig = go.Figure()
    if not city_shapes:
        fig.update_layout(title=f"{title_prefix} - Peta Dominasi Klaster · {PROVINCE_SHORT_LABELS.get(province, province)}")
        return _style(fig, 480)

    all_bounds = [data["bounds"] for data in city_shapes.values()]
    min_x = min(b[0] for b in all_bounds)
    max_x = max(b[1] for b in all_bounds)
    min_y = min(b[2] for b in all_bounds)
    max_y = max(b[3] for b in all_bounds)
    span_x = max_x - min_x
    span_y = max_y - min_y
    pad_x = span_x * 0.015
    pad_y = span_y * 0.02
    aspect = (span_x / span_y) if span_y else 1.5
    map_height = 720 if aspect < 1.4 else (600 if aspect < 2.0 else 500)

    summary_by_city = city_summary.set_index("kabupaten_kota").to_dict("index") if not city_summary.empty else {}
    legend_clusters: list[str] = []

    for city, shape_data in city_shapes.items():
        info = summary_by_city.get(city)
        has_data = info is not None
        cluster = str(info.get("dominant_cluster", "Tidak ada data")) if info else "Tidak ada data"
        fill_color = CLUSTER_COLORS.get(cluster, "#4296D0") if has_data else "#DCE6F0"
        if has_data and cluster not in legend_clusters:
            legend_clusters.append(cluster)

        fig.add_shape(
            type="path",
            path=str(shape_data["path"]),
            fillcolor=fill_color,
            opacity=0.92 if has_data else 0.55,
            line=dict(color="#FFFFFF", width=1.1),
            layer="below",
        )

    for cluster in legend_clusters:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker=dict(size=12, color=CLUSTER_COLORS.get(cluster, "#4296D0"), symbol="square"),
                name=cluster,
                showlegend=True,
                hoverinfo="skip",
            )
        )

    xs, ys, hovers, marker_colors = [], [], [], []
    for city, shape_data in city_shapes.items():
        cx, cy = shape_data["centroid"]
        info = summary_by_city.get(city)
        if info:
            cluster = str(info["dominant_cluster"])
            dom_count = int(info["dominant_count"])
            total = int(info["total_companies"])
            share = float(info["share_pct"])
            top_3 = str(info["top_3_summary"])
            mitra_line = ""
            if "partnered_count" in info and pd.notna(info["partnered_count"]):
                partnered = int(info["partnered_count"])
                non_partnered = int(info["non_partnered_count"])
                mitra_line = f"<br>Mitra: {partnered:,} · Non-Mitra: {non_partnered:,}"
            hover_text = (
                f"<b>{city}</b><br>"
                f"Klaster Dominan: <b>{cluster}</b><br>"
                f"Jumlah: {dom_count:,} dari {total:,} {unit_label} ({share:.1%})"
                f"{mitra_line}<br><br>"
                f"<b>Top 3 Klaster:</b><br>{top_3}"
            )
            marker_color = "#102A43"
        else:
            hover_text = f"<b>{city}</b><br><i>Tidak ada data {unit_label}</i>"
            marker_color = "#94A3B8"

        xs.append(cx)
        ys.append(cy)
        hovers.append(hover_text)
        marker_colors.append(marker_color)

    fig.add_trace(
        go.Scatter(
            x=xs,
            y=ys,
            mode="markers",
            marker=dict(size=7, color=marker_colors, line=dict(color="#FFFFFF", width=1.4)),
            hovertext=hovers,
            hoverinfo="text",
            showlegend=False,
        )
    )

    province_label = PROVINCE_SHORT_LABELS.get(province, province)
    fig.update_layout(
        title=f"{title_prefix} - Peta Dominasi Klaster per Kabupaten/Kota · {province_label}",
        height=map_height,
        margin=dict(l=0, r=0, t=44, b=12),
        font=dict(family="Aptos, Segoe UI, sans-serif", color=COLORS["ink"], size=12),
        title_font=dict(size=16, color=COLORS["ink"]),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(234, 243, 250, 0.35)",
        legend=dict(
            orientation="v",
            yanchor="middle",
            y=0.5,
            xanchor="left",
            x=1.01,
            title_text="Klaster Dominan",
            font=dict(size=11),
        ),
        xaxis=dict(range=[min_x - pad_x, max_x + pad_x], constrain="domain", visible=False, showgrid=False, zeroline=False),
        yaxis=dict(
            range=[max_y + pad_y, min_y - pad_y],
            scaleanchor="x",
            scaleratio=1,
            constrain="domain",
            visible=False,
            showgrid=False,
            zeroline=False,
        ),
    )
    return fig


def port_location_split_bar(port_df: pd.DataFrame) -> go.Figure:
    """Grafik batang bertumpuk komposisi ekspor Dalam Provinsi vs Luar Provinsi dari data pelabuhan terfilter."""
    fig = go.Figure()
    if port_df.empty:
        fig.update_layout(title="Komposisi Pelabuhan Muat: Dalam vs Luar Provinsi (2025)")
        return _style(fig, 380)

    agg = (
        port_df.groupby(["province", "port_scope"], as_index=False)["value_usd_2025"]
        .sum()
    )
    piv = agg.pivot(index="province", columns="port_scope", values="value_usd_2025").fillna(0.0)
    for col in ("Dalam Provinsi", "Luar Provinsi"):
        if col not in piv.columns:
            piv[col] = 0.0
    piv["total"] = piv["Dalam Provinsi"] + piv["Luar Provinsi"]
    piv = piv[piv["total"] > 0].sort_values("total", ascending=False)
    if piv.empty:
        fig.update_layout(title="Komposisi Pelabuhan Muat: Dalam vs Luar Provinsi (2025)")
        return _style(fig, 380)

    labels = [PROVINCE_SHORT_LABELS.get(p, p) for p in piv.index]
    dalam_pct = (piv["Dalam Provinsi"] / piv["total"] * 100).tolist()
    luar_pct = (piv["Luar Provinsi"] / piv["total"] * 100).tolist()

    fig.add_trace(
        go.Bar(
            name="Dalam Provinsi",
            x=labels,
            y=dalam_pct,
            customdata=piv["Dalam Provinsi"].tolist(),
            text=[f"{v:.1f}%" if v > 0 else "" for v in dalam_pct],
            textposition="inside",
            marker_color=COLORS["blue"],
            hovertemplate="<b>%{x}</b><br>Dalam Provinsi: %{y:.2f}%<br>Nilai: USD %{customdata:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Luar Provinsi",
            x=labels,
            y=luar_pct,
            customdata=piv["Luar Provinsi"].tolist(),
            text=[f"{v:.1f}%" if v > 0 else "" for v in luar_pct],
            textposition="inside",
            marker_color="#F59E0B",
            hovertemplate="<b>%{x}</b><br>Luar Provinsi: %{y:.2f}%<br>Nilai: USD %{customdata:,.0f}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Porsi Muat Ekspor: Pelabuhan Dalam vs Luar Provinsi (2025)",
        barmode="stack",
        yaxis_title="Persentase Nilai Ekspor Terfilter (%)",
        yaxis_range=[0, 105],
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return _style(fig, 400)


def port_pareto_bar(port_df: pd.DataFrame, top_n: int = 15) -> go.Figure:
    """Grafik peringkat nilai ekspor (USD) per pelabuhan muat dan provinsi asal (Top N)."""
    active = port_df[port_df["value_usd_2025"] > 0].copy()
    if active.empty:
        fig = go.Figure()
        fig.update_layout(title="Peringkat Pelabuhan Muat Ekspor (2025)")
        return _style(fig, 400)

    top = active.sort_values("value_usd_2025", ascending=False).head(top_n).sort_values("value_usd_2025", ascending=True)
    top["label"] = top.apply(
        lambda r: f"{r['pelabuhan_muat']} ({PROVINCE_SHORT_LABELS.get(r['province'], r['province'])})",
        axis=1,
    )
    colors = [COLORS["blue"] if s == "Dalam Provinsi" else "#F59E0B" for s in top["port_scope"]]

    fig = go.Figure(
        go.Bar(
            x=top["value_usd_2025"],
            y=top["label"],
            orientation="h",
            marker_color=colors,
            customdata=list(zip(top["port_scope"], top["share_pct_2025"], top["port_type"])),
            text=[f"USD {v/1e6:,.1f} jt ({s:.1f}%)" for v, s in zip(top["value_usd_2025"], top["share_pct_2025"])],
            textposition="outside",
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Nilai Ekspor 2025: USD %{x:,.0f}<br>"
                "Porsi Provinsi: %{customdata[1]:.2f}%<br>"
                "Lokasi Muat: %{customdata[0]} · %{customdata[2]}<extra></extra>"
            ),
        )
    )
    max_x = float(top["value_usd_2025"].max()) if not top.empty else 1.0
    fig.update_layout(
        title=f"Top {len(top)} Pelabuhan Muat Ekspor (2025)",
        xaxis_title="Nilai Ekspor FOB (USD)",
        xaxis_range=[0, max_x * 1.32],
    )
    return _style(fig, max(400, min(640, 32 * len(top) + 110)))


def port_yoy_comparison_bar(port_df: pd.DataFrame, top_n: int = 12) -> go.Figure:
    """Perbandingan nilai ekspor FOB (USD) 2024 vs 2025 untuk pelabuhan muat utama."""
    active = port_df[(port_df["value_usd_2024"] > 0) | (port_df["value_usd_2025"] > 0)].copy()
    fig = go.Figure()
    if active.empty:
        fig.update_layout(title="Perbandingan Nilai Ekspor Pelabuhan Muat: 2024 vs 2025")
        return _style(fig, 380)

    top = active.sort_values("value_usd_2025", ascending=False).head(top_n).copy()
    top["label"] = top.apply(
        lambda r: f"{r['pelabuhan_muat']} ({PROVINCE_SHORT_LABELS.get(r['province'], r['province'])})",
        axis=1,
    )

    fig.add_trace(
        go.Bar(
            name="2024",
            x=top["label"],
            y=top["value_usd_2024"],
            marker_color=COLORS["sky"],
            hovertemplate="<b>%{x}</b><br>2024: USD %{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="2025",
            x=top["label"],
            y=top["value_usd_2025"],
            marker_color=COLORS["navy"],
            customdata=top["yoy_pct"],
            hovertemplate="<b>%{x}</b><br>2025: USD %{y:,.0f}<br>YoY: %{customdata:+.2f}%<extra></extra>",
        )
    )
    fig.update_layout(
        title=f"Perbandingan Nilai Ekspor Pelabuhan Muat Utama: 2024 vs 2025 (Top {len(top)})",
        barmode="group",
        yaxis_title="Nilai Ekspor FOB (USD)",
        xaxis_tickangle=-25,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return _style(fig, 430)


def harbor_top_origin_provinces_pie(origins_df: pd.DataFrame, selected_harbor: str, top_n: int = 8) -> go.Figure:
    """Diagram donat/pie provinsi asal yang mengirim ekspor melalui satu pelabuhan muat terpilih (2025)."""
    sub = origins_df[
        (origins_df["pelabuhan_muat"] == selected_harbor) & (origins_df["value_usd_2025"] > 0)
    ].copy()
    if sub.empty:
        fig = go.Figure()
        fig.update_layout(title=f"Provinsi Asal Pengirim melalui {selected_harbor} (2025)")
        return _style(fig, 440)

    sub = sub.sort_values("value_usd_2025", ascending=False).copy()
    sub["prov_label"] = sub["origin_province"].map(lambda p: PROVINCE_SHORT_LABELS.get(p, p.title()))
    if len(sub) > top_n:
        top = sub.iloc[:top_n][["prov_label", "value_usd_2025"]].copy()
        others_val = float(sub.iloc[top_n:]["value_usd_2025"].sum())
        if others_val > 0:
            top = pd.concat([top, pd.DataFrame([{"prov_label": "Lainnya", "value_usd_2025": others_val}])], ignore_index=True)
    else:
        top = sub[["prov_label", "value_usd_2025"]].copy()

    color_map = {PROVINCE_SHORT_LABELS.get(k, k): v for k, v in PROVINCE_COLORS.items()}
    palette = BLUE_SEQUENCE + ["#F59E0B", "#10B981", "#6366F1", "#94A3B8"]
    colors = [color_map.get(lbl, palette[i % len(palette)]) for i, lbl in enumerate(top["prov_label"])]

    fig = px.pie(
        top,
        names="prov_label",
        values="value_usd_2025",
        hole=0.52,
    )
    fig.update_traces(
        marker=dict(colors=colors),
        hovertemplate="Provinsi Asal: %{label}<br>Nilai Ekspor 2025: USD %{value:,.0f}<br>Porsi: %{percent}<extra></extra>",
        textposition="inside",
        texttemplate="%{percent}",
        insidetextfont=dict(color="white", size=13),
    )
    fig.update_layout(
        title=f"Komposisi Provinsi Pengirim via {selected_harbor} (2025)",
        legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=1.02),
    )
    return _style(fig, 440)


def port_cluster_estimate_pie(
    harbor_clusters_df: pd.DataFrame,
    port_col: str,
    selected_harbor: str,
    title: str | None = None,
) -> go.Figure:
    """Diagram donat/pie estimasi komposisi klaster komoditas untuk satu pelabuhan terpilih (2025)."""
    fig = go.Figure()
    sub = harbor_clusters_df[harbor_clusters_df[port_col] == selected_harbor].copy()
    if sub.empty:
        fig.update_layout(title=title or f"Estimasi Komposisi Klaster · {selected_harbor} (2025)")
        return _style(fig, 440)

    agg = (
        sub.groupby("cluster_name", as_index=False)["estimated_value_usd"]
        .sum()
        .sort_values("estimated_value_usd", ascending=False)
    )
    agg = agg[agg["estimated_value_usd"] > 0]
    if agg.empty:
        fig.update_layout(title=title or f"Estimasi Komposisi Klaster · {selected_harbor} (2025)")
        return _style(fig, 440)

    fig = px.pie(
        agg,
        names="cluster_name",
        values="estimated_value_usd",
        hole=0.52,
        color="cluster_name",
        color_discrete_map=CLUSTER_COLORS,
    )
    fig.update_traces(
        hovertemplate="Klaster: %{label}<br>Estimasi Nilai 2025: USD %{value:,.0f}<br>Porsi: %{percent}<extra></extra>",
        textposition="inside",
        texttemplate="%{percent}",
        insidetextfont=dict(color="white", size=13),
    )
    fig.update_layout(
        title=title or f"Estimasi Komposisi Klaster · {selected_harbor} (2025)",
        legend=dict(orientation="v", yanchor="middle", y=0.5, xanchor="left", x=1.02),
    )
    return _style(fig, 440)


def port_cluster_estimate_bar(
    harbor_clusters_df: pd.DataFrame,
    port_col: str,
    title: str = "Estimasi Komposisi Klaster Komoditas per Pelabuhan (2025)",
    top_n: int = 12,
) -> go.Figure:
    """Grafik batang bertumpuk estimasi nilai ekspor/impor per klaster pada pelabuhan teratas."""
    fig = go.Figure()
    if harbor_clusters_df.empty:
        fig.update_layout(title=title)
        return _style(fig, 380)

    df = harbor_clusters_df.copy()
    df["port_label"] = df.apply(
        lambda r: f"{r[port_col]} ({PROVINCE_SHORT_LABELS.get(r['province'], r['province'])})",
        axis=1,
    )
    top_labels = (
        df.groupby("port_label")["estimated_value_usd"]
        .sum()
        .sort_values(ascending=False)
        .head(top_n)
        .index.tolist()
    )
    sub = df[df["port_label"].isin(top_labels)].copy()
    ordered_labels = list(reversed(top_labels))

    cluster_order = (
        sub.groupby("cluster_name")["estimated_value_usd"]
        .sum()
        .sort_values(ascending=False)
        .index.tolist()
    )
    for cluster in cluster_order:
        c_sub = sub[sub["cluster_name"] == cluster].set_index("port_label").reindex(ordered_labels).fillna(0.0)
        fig.add_trace(
            go.Bar(
                name=cluster,
                y=ordered_labels,
                x=c_sub["estimated_value_usd"].tolist(),
                orientation="h",
                marker_color=CLUSTER_COLORS.get(cluster, COLORS["blue"]),
                customdata=c_sub["cluster_share_pct"].tolist(),
                hovertemplate=(
                    "<b>%{y}</b><br>"
                    f"Klaster: {cluster}<br>"
                    "Estimasi Nilai 2025: USD %{x:,.0f}<br>"
                    "Porsi Klaster Provinsi: %{customdata:.1f}%<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        title=title,
        barmode="stack",
        xaxis_title="Estimasi Nilai (USD)",
        legend=dict(orientation="h", yanchor="top", y=-0.16, xanchor="left", x=0),
    )
    return _style(fig, max(420, min(660, 36 * len(ordered_labels) + 150)))


def import_port_ranking_bar(port_df: pd.DataFrame, top_n: int = 15) -> go.Figure:
    """Grafik peringkat nilai impor CIF (USD) per pelabuhan bongkar Regional V (2025)."""
    active = port_df[port_df["value_usd_2025"] > 0].copy()
    if active.empty:
        fig = go.Figure()
        fig.update_layout(title="Peringkat Pelabuhan Bongkar Impor (2025)")
        return _style(fig, 400)

    top = active.sort_values("value_usd_2025", ascending=False).head(top_n).sort_values("value_usd_2025", ascending=True)
    top["label"] = top.apply(
        lambda r: f"{r['pelabuhan_bongkar']} ({PROVINCE_SHORT_LABELS.get(r['province'], r['province'])})",
        axis=1,
    )
    colors = [PROVINCE_COLORS.get(p, COLORS["blue"]) for p in top["province"]]

    fig = go.Figure(
        go.Bar(
            x=top["value_usd_2025"],
            y=top["label"],
            orientation="h",
            marker_color=colors,
            customdata=list(zip(top["share_pct_2025"], top["port_type"], top["weight_kg_2025"])),
            text=[f"USD {v/1e6:,.1f} jt ({s:.1f}%)" for v, s in zip(top["value_usd_2025"], top["share_pct_2025"])],
            textposition="outside",
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Nilai Impor CIF 2025: USD %{x:,.0f}<br>"
                "Porsi Provinsi: %{customdata[0]:.2f}%<br>"
                "Jenis: %{customdata[1]}<br>"
                "Berat Bersih 2025: %{customdata[2]:,.0f} kg<extra></extra>"
            ),
        )
    )
    max_x = float(top["value_usd_2025"].max()) if not top.empty else 1.0
    fig.update_layout(
        title=f"Top {len(top)} Pelabuhan Bongkar Impor Regional V (2025)",
        xaxis_title="Nilai Impor CIF (USD)",
        xaxis_range=[0, max_x * 1.32],
    )
    return _style(fig, max(400, min(640, 32 * len(top) + 110)))


def import_port_yoy_bar(port_df: pd.DataFrame, top_n: int = 12) -> go.Figure:
    """Perbandingan nilai impor CIF (USD) 2024 vs 2025 untuk pelabuhan bongkar utama."""
    active = port_df[(port_df["value_usd_2024"] > 0) | (port_df["value_usd_2025"] > 0)].copy()
    fig = go.Figure()
    if active.empty:
        fig.update_layout(title="Perbandingan Nilai Impor Pelabuhan Bongkar: 2024 vs 2025")
        return _style(fig, 380)

    top = active.sort_values("value_usd_2025", ascending=False).head(top_n).copy()
    top["label"] = top.apply(
        lambda r: f"{r['pelabuhan_bongkar']} ({PROVINCE_SHORT_LABELS.get(r['province'], r['province'])})",
        axis=1,
    )
    fig.add_trace(
        go.Bar(
            name="2024",
            x=top["label"],
            y=top["value_usd_2024"],
            marker_color=COLORS["sky"],
            hovertemplate="<b>%{x}</b><br>2024: USD %{y:,.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            name="2025",
            x=top["label"],
            y=top["value_usd_2025"],
            marker_color=COLORS["navy"],
            customdata=top["yoy_pct"],
            hovertemplate="<b>%{x}</b><br>2025: USD %{y:,.0f}<br>YoY: %{customdata:+.2f}%<extra></extra>",
        )
    )
    fig.update_layout(
        title=f"Perbandingan Nilai Impor Pelabuhan Bongkar Utama: 2024 vs 2025 (Top {len(top)})",
        barmode="group",
        yaxis_title="Nilai Impor CIF (USD)",
        xaxis_tickangle=-25,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return _style(fig, 430)
