from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd
import streamlit as st


FILE_NAME = "Data Eksportir Wilayah Regional V Tahun 2020 (BPS).xlsx"
SVG_MAP_FILE = "country.svg"
PROVINCE_SVG_IDS = {
    "IDJI": "JAWA TIMUR",
    "IDBA": "BALI",
    "IDNB": "NUSA TENGGARA BARAT",
    "IDNT": "NUSA TENGGARA TIMUR",
}
REQUIRED_COLUMNS = [
    "company_name",
    "province",
    "kabupaten_kota",
    "address",
    "contact",
    "telp",
    "fax",
    "email",
    "website",
    "Verifikasi",
    "Kategori",
]
EMAIL_PATTERN = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
REGIONAL_PROVINCES = ["JAWA TIMUR", "BALI", "NUSA TENGGARA BARAT", "NUSA TENGGARA TIMUR"]
EXPORT_CLUSTERS = [
    "Pertanian & Perkebunan",
    "Peternakan & Perikanan",
    "Makanan, Minuman & Tembakau Olahan",
    "Kayu, Kertas & Furnitur",
    "Tekstil, Garmen, Kulit & Alas Kaki",
    "Kimia, Farmasi, Plastik & Karet",
    "Logam, Perhiasan, Keramik & Kaca",
    "Mesin, Elektronik, Kendaraan & Instrumen",
    "Mineral & Energi",
    "Lain-lain & Tidak Terklasifikasi",
]
PROVINCE_ALIASES = {
    "JAWA TIMUR": "JAWA TIMUR",
    "EAST JAVA": "JAWA TIMUR",
    "BALI": "BALI",
    "NUSA TENGGARA BARAT": "NUSA TENGGARA BARAT",
    "NTB": "NUSA TENGGARA BARAT",
    "WEST NUSA TENGGARA": "NUSA TENGGARA BARAT",
    "NUSA TENGGARA TIMUR": "NUSA TENGGARA TIMUR",
    "NTT": "NUSA TENGGARA TIMUR",
    "EAST NUSA TENGGARA": "NUSA TENGGARA TIMUR",
}
CLUSTER_ALIASES = {
    re.sub(r"\W+", "", cluster.casefold()): cluster for cluster in EXPORT_CLUSTERS
}


def find_workbook() -> Path | None:
    """Cari workbook pada lokasi data/ terlebih dahulu, lalu folder proyek."""
    project_dir = Path(__file__).resolve().parent
    candidates = [project_dir / "data" / FILE_NAME, project_dir / FILE_NAME]
    return next((path for path in candidates if path.is_file()), None)


def find_svg_map() -> Path | None:
    """Cari file peta SVG (country.svg) pada data/ atau folder proyek."""
    project_dir = Path(__file__).resolve().parent
    candidates = [project_dir / "data" / SVG_MAP_FILE, project_dir / SVG_MAP_FILE]
    return next((path for path in candidates if path.is_file()), None)


def _polygon_centroid(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Hitung pusat poligon sederhana dengan metode shoelace, fallback ke pusat bounding box."""
    if len(points) < 3:
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        return (sum(xs) / len(xs), sum(ys) / len(ys))
    area = 0.0
    cx = 0.0
    cy = 0.0
    for index in range(len(points)):
        x1, y1 = points[index]
        x2, y2 = points[(index + 1) % len(points)]
        cross = x1 * y2 - x2 * y1
        area += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(area) < 1e-6:
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    factor = 1.0 / (3.0 * area)
    return (cx * factor, cy * factor)


def _largest_subpath_centroid(path_d: str) -> tuple[float, float]:
    """Ambil centroid pulau terbesar dari SVG path multi-poligon."""
    best_points: list[tuple[float, float]] = []
    best_area = -1.0
    for subpath in path_d.split("M"):
        nums = [float(value) for value in re.findall(r"-?\d+(?:\.\d+)?", subpath)]
        if len(nums) < 4:
            continue
        points = list(zip(nums[0::2], nums[1::2]))
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        bbox_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        if bbox_area > best_area:
            best_area = bbox_area
            best_points = points
    if not best_points:
        return (0.0, 0.0)
    return _polygon_centroid(best_points)


@st.cache_data(show_spinner=False)
def load_province_svg_shapes(svg_path: str, modified_time: float) -> dict[str, dict[str, object]]:
    """Ekstrak path SVG, centroid, dan batas koordinat untuk 4 provinsi Regional V."""
    del modified_time
    tree = ET.parse(svg_path)
    root = tree.getroot()
    shapes: dict[str, dict[str, object]] = {}
    for element in root.iter():
        if not element.tag.endswith("path"):
            continue
        css_class = element.attrib.get("class", "")
        path_d = element.attrib.get("d", "")
        if not path_d:
            continue
        for code, province in PROVINCE_SVG_IDS.items():
            if f"sm_state_{code}" not in css_class:
                continue
            nums = [float(value) for value in re.findall(r"-?\d+(?:\.\d+)?", path_d)]
            xs = nums[0::2]
            ys = nums[1::2]
            shapes[province] = {
                "path": path_d,
                "centroid": _largest_subpath_centroid(path_d),
                "bounds": (min(xs), max(xs), min(ys), max(ys)),
            }
            break
    return shapes


def summarize_dominant_clusters(
    cluster_frame: pd.DataFrame,
    directory_frame: pd.DataFrame,
    basis: str = "value_usd",
) -> pd.DataFrame:
    """Rangkum klaster paling dominan di setiap provinsi berdasarkan nilai ekspor atau jumlah eksportir."""
    if basis == "exporter_count":
        exploded = directory_frame[["province", "category_list"]].explode("category_list")
        exploded = exploded.rename(columns={"category_list": "cluster_name"})
        grouped = (
            exploded.groupby(["province", "cluster_name"], as_index=False)
            .size()
            .rename(columns={"size": "metric_value"})
        )
    else:
        grouped = (
            cluster_frame.groupby(["province", "cluster_name"], as_index=False)["value_usd"]
            .sum()
            .rename(columns={"value_usd": "metric_value"})
        )

    rows = []
    for province in REGIONAL_PROVINCES:
        prov_rows = grouped[grouped["province"].eq(province)].sort_values("metric_value", ascending=False)
        if prov_rows.empty:
            rows.append({
                "province": province,
                "dominant_cluster": "Tidak tersedia",
                "dominant_value": 0.0,
                "total_value": 0.0,
                "share_pct": 0.0,
                "top_3_summary": "Tidak ada data",
            })
            continue
        total_value = float(prov_rows["metric_value"].sum())
        top = prov_rows.iloc[0]
        top_3_lines = []
        for rank, (_, item) in enumerate(prov_rows.head(3).iterrows(), start=1):
            share = (float(item["metric_value"]) / total_value * 100) if total_value else 0.0
            top_3_lines.append(f"{rank}. {item['cluster_name']} ({share:.1f}%)")
        rows.append({
            "province": province,
            "dominant_cluster": str(top["cluster_name"]),
            "dominant_value": float(top["metric_value"]),
            "total_value": total_value,
            "share_pct": (float(top["metric_value"]) / total_value) if total_value else 0.0,
            "top_3_summary": "<br>".join(top_3_lines),
        })
    return pd.DataFrame(rows)


def find_export_files() -> list[Path]:
    """Temukan file transaksi ekspor di data/ dan folder proyek."""
    project_dir = Path(__file__).resolve().parent
    candidates: set[Path] = set()
    for folder in (project_dir / "data", project_dir):
        if folder.is_dir():
            candidates.update(path for pattern in ("*.csv", "*.xlsx", "*.parquet") for path in folder.glob(pattern))
    return sorted(
        path for path in candidates
        if path.name.casefold() != FILE_NAME.casefold()
        and not path.name.startswith("~$")
        and path.suffix.casefold() in {".csv", ".xlsx", ".parquet"}
    )


def _normalize_export_columns(frame: pd.DataFrame) -> pd.DataFrame | None:
    aliases = {
        "province": {"province", "provinsi", "provinsi pengirim", "sender province"},
        "destination": {"destination", "negara tujuan", "country", "destination country", "negara"},
        "cluster_name": {"cluster_name", "cluster name", "cluster", "klaster", "kategori", "komoditas"},
        "value_usd": {"value_usd", "value usd", "export value", "nilai ekspor", "revenue", "estimated export", "estimasi ekspor"},
    }
    normalized = {re.sub(r"\s+", " ", str(column).strip().casefold()): column for column in frame.columns}
    rename = {}
    for target, options in aliases.items():
        source = next((normalized[option] for option in options if option in normalized), None)
        if source is None:
            return None
        rename[source] = target
    result = frame.rename(columns=rename)[["province", "destination", "cluster_name", "value_usd"]].copy()
    result["province"] = result["province"].map(lambda value: PROVINCE_ALIASES.get(_text(value).upper(), _text(value).upper()))
    result["destination"] = result["destination"].map(_text)
    result["cluster_name"] = result["cluster_name"].map(
        lambda value: CLUSTER_ALIASES.get(re.sub(r"\W+", "", _text(value).casefold()), _text(value))
    )
    result["value_usd"] = pd.to_numeric(
        result["value_usd"].astype("string").str.replace(r"[^0-9.\-]", "", regex=True),
        errors="coerce",
    )
    result = result.dropna(subset=["value_usd"])
    result = result[
        result["province"].isin(REGIONAL_PROVINCES)
        & result["destination"].ne("")
        & result["cluster_name"].ne("")
        & result["value_usd"].gt(0)
    ]
    return result


def _normalize_recap_country(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame[["province", "destination", "value_usd"]].copy()
    result["province"] = result["province"].map(lambda value: PROVINCE_ALIASES.get(_text(value).upper(), _text(value).upper()))
    result["destination"] = result["destination"].map(_text)
    result["value_usd"] = pd.to_numeric(result["value_usd"], errors="coerce")
    result = result.dropna(subset=["value_usd"])
    result = result[
        result["province"].isin(REGIONAL_PROVINCES)
        & result["destination"].ne("")
        & result["value_usd"].gt(0)
    ]
    return result.groupby(["province", "destination"], as_index=False)["value_usd"].sum()


def _normalize_recap_cluster(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame[["province", "cluster_name", "value_usd"]].copy()
    result["province"] = result["province"].map(lambda value: PROVINCE_ALIASES.get(_text(value).upper(), _text(value).upper()))
    result["cluster_name"] = result["cluster_name"].map(
        lambda value: CLUSTER_ALIASES.get(re.sub(r"\W+", "", _text(value).casefold()), _text(value))
    )
    result["value_usd"] = pd.to_numeric(result["value_usd"], errors="coerce")
    result = result.dropna(subset=["value_usd"])
    result = result[
        result["province"].isin(REGIONAL_PROVINCES)
        & result["cluster_name"].ne("")
        & result["value_usd"].gt(0)
    ]
    return result.groupby(["province", "cluster_name"], as_index=False)["value_usd"].sum()


def _generate_estimated_exports(
    cluster_counts: tuple[tuple[str, str, int], ...],
) -> pd.DataFrame:
    """Buat estimasi transparan untuk demonstrasi analitik, bukan data aktual BPS."""
    destinations = {
        "Timor Leste": ([0, 1, 2, 3, 4], 0.65),
        "Jepang": ([0, 1, 2, 3, 4, 5, 6, 7], 1.15),
        "Amerika Serikat": ([0, 2, 3, 4, 5, 6, 7], 1.25),
        "Tiongkok": ([0, 1, 2, 3, 5, 6, 7, 8], 1.35),
        "Australia": ([0, 1, 2, 3, 4, 5, 8], 0.95),
        "Singapura": ([0, 1, 2, 3, 5, 6, 7, 8], 1.05),
        "Malaysia": ([0, 1, 2, 3, 4, 5, 6], 0.9),
        "Korea Selatan": ([0, 2, 3, 4, 5, 6, 7], 1.0),
        "Thailand": ([0, 1, 2, 3, 4, 5, 6], 0.82),
        "Vietnam": ([0, 1, 2, 3, 4, 5, 6, 7], 0.86),
        "Filipina": ([0, 1, 2, 3, 4, 5, 6], 0.78),
        "India": ([0, 1, 2, 3, 5, 6, 7, 8], 0.92),
        "Belanda": ([0, 2, 3, 4, 5, 6, 7], 0.88),
        "Jerman": ([0, 2, 3, 4, 5, 6, 7], 0.91),
        "Inggris": ([0, 2, 3, 4, 5, 6, 7], 0.84),
        "Taiwan": ([0, 1, 2, 3, 4, 5, 6, 7], 0.93),
        "Hong Kong": ([0, 1, 2, 3, 4, 5, 6, 7], 0.89),
        "Arab Saudi": ([0, 1, 2, 3, 5, 8], 0.75),
        "Uni Emirat Arab": ([0, 1, 2, 3, 5, 6, 8], 0.81),
        "Selandia Baru": ([0, 1, 2, 3, 4, 5, 6], 0.72),
        "Italia": ([0, 2, 3, 4, 5, 6, 7], 0.79),
        "Prancis": ([0, 2, 3, 4, 5, 6, 7], 0.83),
        "Spanyol": ([0, 1, 2, 3, 4, 5, 6], 0.7),
        "Kanada": ([0, 1, 2, 3, 4, 5, 6, 7], 0.76),
        "Brunei Darussalam": ([0, 1, 2, 3, 4, 5], 0.58),
        "Bangladesh": ([0, 1, 2, 3, 4, 5, 6], 0.67),
        "Pakistan": ([0, 1, 2, 3, 5, 6, 8], 0.63),
        "Sri Lanka": ([0, 1, 2, 3, 4, 5, 6], 0.61),
        "Myanmar": ([0, 1, 2, 3, 4, 5, 6], 0.55),
        "Kamboja": ([0, 1, 2, 3, 4, 5, 6], 0.57),
        "Papua Nugini": ([0, 1, 2, 3, 4, 5, 8], 0.52),
        "Afrika Selatan": ([0, 1, 2, 3, 4, 5, 6, 8], 0.66),
    }
    base_values = [180_000, 240_000, 310_000, 280_000, 220_000, 350_000, 270_000, 400_000, 190_000, 90_000]
    province_factors = {"JAWA TIMUR": 1.0, "BALI": 0.34, "NUSA TENGGARA BARAT": 0.28, "NUSA TENGGARA TIMUR": 0.22}
    counts = {(province, cluster): count for province, cluster, count in cluster_counts}
    rows = []
    for province in REGIONAL_PROVINCES:
        for destination, (active_clusters, destination_factor) in destinations.items():
            active_clusters = (*active_clusters, 9)
            for cluster_index in active_clusters:
                cluster = EXPORT_CLUSTERS[cluster_index]
                exporter_count = counts.get((province, cluster), 0)
                if exporter_count == 0:
                    continue
                estimated_value = round(
                    exporter_count * base_values[cluster_index] * destination_factor * province_factors[province]
                )
                rows.append({
                    "province": province,
                    "destination": destination,
                    "cluster_name": cluster,
                    "value_usd": estimated_value,
                })
    return pd.DataFrame(rows, columns=["province", "destination", "cluster_name", "value_usd"])


@st.cache_data(show_spinner="Memuat tabel nilai ekspor...")
def load_export_data(
    files_signature: tuple[tuple[str, float], ...],
    cluster_counts: tuple[tuple[str, str, int], ...],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, str, bool]:
    """Muat tabel negara/klaster aktual, detail rute bila tersedia, atau fallback estimasi."""
    for file_name, _modified_time in files_signature:
        path = Path(file_name)
        if path.suffix.casefold() != ".xlsx":
            continue
        try:
            workbook = pd.ExcelFile(path, engine="openpyxl")
            if {"Country_by_Province", "Cluster_by_Province"}.issubset(workbook.sheet_names):
                country_raw = pd.read_excel(workbook, sheet_name="Country_by_Province")
                cluster_raw = pd.read_excel(workbook, sheet_name="Cluster_by_Province")
                countries = _normalize_recap_country(country_raw)
                clusters = _normalize_recap_cluster(cluster_raw)
                if not countries.empty and not clusters.empty:
                    cluster_shares = clusters.copy()
                    cluster_shares["province_cluster_total"] = cluster_shares.groupby("province")["value_usd"].transform("sum")
                    cluster_shares["product_share"] = (
                        cluster_shares["value_usd"] / cluster_shares["province_cluster_total"]
                    )
                    routes = countries.merge(
                        cluster_shares[["province", "cluster_name", "product_share"]],
                        on="province",
                        how="inner",
                    )
                    routes["value_usd"] = routes["value_usd"] * routes["product_share"]
                    routes = routes.drop(columns="product_share")
                    routes["is_estimated"] = True
                    return countries, clusters, routes, path.name, False
        except (OSError, ValueError, ImportError):
            continue

    frames = []
    for file_name, _modified_time in files_signature:
        path = Path(file_name)
        try:
            if path.suffix.casefold() == ".csv":
                raw = pd.read_csv(path)
            elif path.suffix.casefold() == ".parquet":
                raw = pd.read_parquet(path)
            else:
                raw = pd.read_excel(path, engine="openpyxl")
            normalized = _normalize_export_columns(raw)
            if normalized is not None and not normalized.empty:
                frames.append(normalized)
        except Exception:
            continue
    if frames:
        routes = pd.concat(frames, ignore_index=True)
        countries = routes.groupby(["province", "destination"], as_index=False)["value_usd"].sum()
        clusters = routes.groupby(["province", "cluster_name"], as_index=False)["value_usd"].sum()
        routes = routes.groupby(["province", "destination", "cluster_name"], as_index=False)["value_usd"].sum()
        routes["is_estimated"] = False
        return countries, clusters, routes, "Data transaksi lokal", False
    estimated = _generate_estimated_exports(cluster_counts)
    countries = estimated.groupby(["province", "destination"], as_index=False)["value_usd"].sum()
    clusters = estimated.groupby(["province", "cluster_name"], as_index=False)["value_usd"].sum()
    routes = estimated.groupby(["province", "destination", "cluster_name"], as_index=False)["value_usd"].sum()
    routes["is_estimated"] = True
    return countries, clusters, routes, "Estimasi demonstrasi (bukan nilai ekspor aktual)", True


def _text(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _clean_company_name(value: object) -> str:
    name = _text(value)
    name = re.sub(r"^[\s\W_]+", "", name)
    name = re.sub(r"^[A-Za-z]\s+(?=[A-Za-z])", "", name)
    return re.sub(r"\s+", " ", name).strip(" ,;\t")


def _name_key(value: object) -> str:
    name = _clean_company_name(value).casefold()
    return re.sub(r"[^\w]", "", name, flags=re.UNICODE)


def _clean_number(value: object) -> str:
    raw = _text(value)
    if not raw:
        return ""
    if re.fullmatch(r"[+-]?\d+(?:\.0+)?", raw):
        raw = raw.split(".", 1)[0]
    elif re.search(r"[eE][+-]?\d+", raw):
        try:
            raw = format(Decimal(raw), "f")
        except InvalidOperation:
            pass
    digits = re.sub(r"\D", "", raw)
    return digits


def _clean_website(value: object) -> str:
    website = _text(value)
    if not website:
        return ""
    if not re.match(r"^https?://", website, flags=re.IGNORECASE):
        website = f"https://{website}"
    return website


def _clean_sheet(frame: pd.DataFrame, sheet_name: str) -> pd.DataFrame:
    frame = frame.dropna(axis=1, how="all").copy()
    frame.columns = [str(column).strip() for column in frame.columns]
    for column in REQUIRED_COLUMNS:
        if column not in frame.columns:
            frame[column] = pd.NA

    frame = frame[REQUIRED_COLUMNS].copy()
    frame["source_sheet"] = sheet_name
    frame["raw_company_name"] = frame["company_name"].map(_text)
    frame["company_name"] = frame["company_name"].map(_clean_company_name)

    for column in ["province", "kabupaten_kota", "address", "contact", "email", "Verifikasi", "Kategori"]:
        frame[column] = frame[column].map(_text)
    frame["telp"] = frame["telp"].map(_clean_number)
    frame["fax"] = frame["fax"].map(_clean_number)

    frame["raw_email"] = frame["email"]
    missing_email = frame["email"].eq("")
    extracted = frame.loc[missing_email, "contact"].str.extract(f"({EMAIL_PATTERN.pattern})", flags=re.IGNORECASE, expand=False)
    frame.loc[missing_email, "email"] = extracted.fillna("").str.lower()
    frame["email"] = frame["email"].str.strip().str.lower()

    frame["website"] = frame["website"].map(_clean_website)
    frame["has_phone"] = frame["telp"].ne("")
    frame["has_email"] = frame["email"].ne("")
    frame["has_website"] = frame["website"].ne("")

    def split_categories(value: str) -> list[str]:
        categories = [item.strip() for item in value.split(";") if item.strip()]
        return categories or ["Tidak Terklasifikasi"]

    frame["category_list"] = frame["Kategori"].map(split_categories)
    frame["category_count"] = frame["category_list"].map(len)
    frame["exporter_type"] = pd.cut(
        frame["category_count"],
        bins=[0, 1, 3, float("inf")],
        labels=["Spesialis (1 Kategori)", "Multi-Sektor (2-3 Kategori)", "Generalis / Trading House (>3 Kategori)"],
    ).astype("string")
    return frame


def _mark_duplicates(frame: pd.DataFrame) -> pd.DataFrame:
    name_city = frame["company_name"].map(_name_key) + "|" + frame["kabupaten_kota"].str.casefold().str.strip()
    valid_name_city = frame["company_name"].map(_name_key).ne("") & frame["kabupaten_kota"].ne("")
    name_duplicate = valid_name_city & name_city.duplicated(keep=False)

    phone_address = frame["telp"] + "|" + frame["address"].str.casefold().str.replace(r"\s+", " ", regex=True).str.strip()
    valid_phone_address = frame["telp"].ne("") & frame["address"].ne("")
    contact_duplicate = valid_phone_address & phone_address.duplicated(keep=False)
    frame["is_potential_duplicate"] = name_duplicate | contact_duplicate
    return frame


@st.cache_data(show_spinner="Memuat dan membersihkan data eksportir...")
def load_data(file_path: str, modified_time: float) -> pd.DataFrame:
    """Gabungkan seluruh sheet data, kecuali sheet agregat Ringkasan."""
    del modified_time  # Menjadi bagian cache key agar perubahan file memicu pembacaan ulang.
    sheets = pd.read_excel(file_path, sheet_name=None, engine="openpyxl")
    frames = [_clean_sheet(data, name) for name, data in sheets.items() if name.strip().casefold() != "ringkasan"]
    if not frames:
        return pd.DataFrame(columns=REQUIRED_COLUMNS + ["source_sheet", "category_list", "exporter_type", "is_potential_duplicate"])
    return _mark_duplicates(pd.concat(frames, ignore_index=True))