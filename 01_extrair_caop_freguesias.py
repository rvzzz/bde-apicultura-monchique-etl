"""
01_extrair_caop_freguesias.py
Extração dos limites administrativos oficiais (CAOP) através da OGC API Features
da Direção-Geral do Território (DGT):
  - Freguesias do concelho de Monchique (3 polígonos);
  - Municípios do distrito de Faro / Algarve (16 polígonos);
  - Distritos de Portugal Continental (18 polígonos).

Os dados são descarregados em GeoJSON (EPSG:4326) e guardados em ./dados_extraidos/
para posterior transformação para ETRS89 / PT-TM06 (EPSG:3763) na carga PostGIS.
"""

import json
import os
import urllib.parse
import urllib.request

BASE_URL = "https://ogcapi.dgterritorio.gov.pt/collections"
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_extraidos")


def fetch_ogc_features(collection: str, params: dict) -> dict:
    """Consulta uma coleção da OGC API Features da DGT e devolve um FeatureCollection GeoJSON."""
    query_str = urllib.parse.urlencode(params)
    url = f"{BASE_URL}/{collection}/items?{query_str}"
    req = urllib.request.Request(url, headers={"User-Agent": "BDE-Monchique-ETL/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def save_geojson(data: dict, filename: str) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return path


def main() -> None:
    print("[1/3] A extrair freguesias de Monchique (DGT / CAOP)...")
    freguesias = fetch_ogc_features(
        "freguesias",
        {"municipio": "Monchique", "f": "json", "limit": 10},
    )
    p1 = save_geojson(freguesias, "caop_monchique_freguesias.geojson")
    print(f"      -> {len(freguesias.get('features', []))} freguesias guardadas em: {p1}")

    print("[2/3] A extrair municípios do distrito de Faro (Algarve)...")
    municipios_all = fetch_ogc_features(
        "municipios",
        {"f": "json", "limit": 350},
    )
    faro_feats = [
        ft for ft in municipios_all.get("features", [])
        if (ft.get("properties", {}).get("distrito_ilha") or "").strip().lower() == "faro"
    ]
    municipios = {"type": "FeatureCollection", "features": faro_feats}
    p2 = save_geojson(municipios, "caop_algarve_municipios.geojson")
    print(f"      -> {len(faro_feats)} municípios de Faro guardados em: {p2}")

    print("[3/3] A extrair distritos de Portugal Continental...")
    distritos = fetch_ogc_features(
        "distritos",
        {"f": "json", "limit": 50},
    )
    p3 = save_geojson(distritos, "caop_portugal_distritos.geojson")
    print(f"      -> {len(distritos.get('features', []))} distritos guardados em: {p3}")


if __name__ == "__main__":
    main()
