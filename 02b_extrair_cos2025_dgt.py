"""
02b_extrair_cos2025_dgt.py
Extração oficial da Carta de Ocupação do Solo (COS 2025 - cos2025v1) através da
OGC API Features da Direção-Geral do Território (DGT) para a área de Monchique.

Substitui o coberto vegetal incompleto do OpenStreetMap por uma cobertura oficial
e contínua de todo o território (Nível 4 da COS 2025), mapeada para as 9 classes
botânicas de `especies_meliferas` (id_especie 1..9).
"""

import json
import os
import urllib.request

BASE_URL = "https://ogcapi.dgterritorio.gov.pt/collections/cos2025v1/items"
BBOX_STR = "-8.72,37.24,-8.45,37.42"  # (west, south, east, north)
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_extraidos")

# Mapeamento direto dos códigos COS 2025 (Nível 4) para id_especie (1..9)
COS_TO_ESPECIE = {
    # Eucaliptais e folhosas de crescimento rápido -> 4 (Eucalipto)
    "5.1.1.6": 4, "5.1.1.7": 4,
    # Sobreiro, azinheira e sistemas agroflorestais de sobro -> 5 (Esteva / Bosques de Sobro)
    "5.1.1.1": 5, "5.1.1.2": 5, "4.2.1.1": 5, "4.1.1.1": 5,
    # Castanheiro e outras folhosas -> 3 (Castanheiro / Soutos)
    "5.1.1.4": 3, "5.1.1.8": 3, "4.2.1.4": 3,
    # Pinheiros e resinosas (polinização anemófila, baixo potencial melífero; resina p/ própolis) -> 10
    "5.1.2.1": 10, "5.1.2.2": 10, "5.1.2.3": 10, "4.2.2.1": 10,
    # Vegetação esparsa -> 7 (Rosmaninho / Lavanda-brava)
    "7.1.3.1": 7,
    # Pomares e olival -> 8 (Laranjeira / Pomares)
    "2.2.2.1": 8, "2.2.2.2": 8, "2.2.3.1": 8,
    # Culturas temporárias, pastagens e hortas -> 9 (Flora Herbácea de Vale)
    "2.1.1.1": 9, "3.1.1.1": 9, "3.1.2.1": 9, "2.4.1.1": 9, "1.8.1.1": 9, "1.8.1.2": 9,
}


def feature_centroid_lat(geom: dict) -> float:
    """Calcula a latitude aproximada do centroide do primeiro anel do polígono."""
    gtype = geom.get("type", "")
    coords = geom.get("coordinates", [])
    ring = coords[0][0] if gtype == "MultiPolygon" else coords[0]
    if not ring:
        return 37.30
    return sum(pt[1] for pt in ring) / len(ring)


def map_cos_to_species(props: dict, geom: dict) -> int | None:
    """Devolve id_especie (1..9) para polígonos vegetais/agrícolas ou None para excluir."""
    code = (props.get("cos25v1_n4_c") or "").strip()
    if code == "6.1.1.1":  # Matos: diferenciação altitudinal/espacial na serra
        lat = feature_centroid_lat(geom)
        return 2 if lat >= 37.315 else 1  # Urze em altitude (Fóia/Picota) vs Medronheiro
    return COS_TO_ESPECIE.get(code)


def main() -> None:
    url = f"{BASE_URL}?bbox={BBOX_STR}&f=json&limit=100"
    all_raw = []
    page = 0
    while url:
        page += 1
        req = urllib.request.Request(url, headers={"User-Agent": "BDE-Monchique-ETL/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        feats = data.get("features", [])
        if not feats:
            break
        all_raw.extend(feats)
        print(f"  Página {page:2d}: +{len(feats)} polígonos (total lido: {len(all_raw)})")
        url = next((lk["href"] for lk in data.get("links", []) if lk.get("rel") == "next"), None)

    veg_features = []
    for ft in all_raw:
        geom = ft.get("geometry")
        props = ft.get("properties", {})
        if not geom:
            continue
        id_esp = map_cos_to_species(props, geom)
        if id_esp is None:
            continue
        veg_features.append({
            "type": "Feature",
            "properties": {
                "cos_id": props.get("id"),
                "cos25_cod": props.get("cos25v1_n4_c"),
                "cos25_classe": props.get("cos25v1_n4_l"),
                "id_especie": id_esp,
            },
            "geometry": geom,
        })

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_path = os.path.join(OUTPUT_DIR, "cos2025_coberto_vegetal.geojson")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": veg_features}, f, ensure_ascii=False)

    print(f"\n[OK] COS 2025: {len(veg_features)} polígonos vegetais guardados em {out_path}")
    print(f"     ({len(all_raw) - len(veg_features)} polígonos não-vegetais excluídos: urbano, água, rocha)")


if __name__ == "__main__":
    main()
