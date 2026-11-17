"""
02_extrair_osm_overpass.py
Extração vetorial de dados territoriais reais da Serra de Monchique a partir do
OpenStreetMap (OSM) via Overpass API (linguagem Overpass QL).

Camadas extraídas dentro da Bounding Box (Sul: 37.24, Oeste: -8.72, Norte: 37.42, Este: -8.45):
  1. rede_viaria        -> até 600 segmentos viários (EN, EM e Caminhos Rurais)
  2. rede_hidrografica  -> até 450 cursos de água (rios, ribeiras e barrancos)
  3. edificado          -> até 400 polígonos de edifícios e habitações
  4. coberto_vegetal    -> até 400 manchas de vegetação/floresta mapeadas para especies_meliferas

Nota: Como a Overpass API devolve a geometria completa das vias e linhas de água que
intersetam a bounding box, alguns troços prolongam-se ligeiramente além dos limites
administrativos do concelho de Monchique (comportamento mantido propositadamente na BD).
"""

import json
import os
import time
import urllib.parse
import urllib.request

OVERPASS_ENDPOINTS = [
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]
BBOX = (37.24, -8.72, 37.42, -8.45)  # (south, west, north, east)
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_extraidos")


def query_overpass(ql_query: str) -> dict:
    """Executa uma consulta Overpass QL via POST com fallback entre servidores espelho."""
    data = urllib.parse.urlencode({"data": ql_query}).encode("utf-8")
    last_err = None
    for endpoint in OVERPASS_ENDPOINTS:
        for attempt in range(2):
            try:
                req = urllib.request.Request(
                    endpoint,
                    data=data,
                    headers={"User-Agent": "BDE-Monchique-ETL/1.0"},
                )
                with urllib.request.urlopen(req, timeout=60) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except Exception as err:
                last_err = err
                time.sleep(2)
    raise RuntimeError(f"Falha em todos os servidores Overpass: {last_err}")


def way_to_linestring_coords(element: dict) -> list:
    """Converte um elemento 'way' do Overpass (com out geom) em coordenadas GeoJSON [lon, lat]."""
    return [[pt["lon"], pt["lat"]] for pt in element.get("geometry", [])]


def way_to_polygon_coords(element: dict) -> list | None:
    """Converte um elemento 'way' fechado do Overpass em anel exterior GeoJSON."""
    coords = way_to_linestring_coords(element)
    if len(coords) < 4:
        return None
    if coords[0] != coords[-1]:
        coords.append(coords[0])
    return [coords]


def classify_highway(tags: dict) -> str:
    hw = tags.get("highway", "")
    if hw in ("trunk", "primary", "primary_link"):
        return "Estrada Nacional"
    if hw in ("secondary", "secondary_link", "tertiary", "tertiary_link", "unclassified", "residential"):
        return "Estrada Municipal"
    return "Caminho Rural / Florestal"


def classify_building(tags: dict) -> str:
    b = tags.get("building", "yes").lower()
    if b in ("commercial", "retail", "office", "industrial", "hotel", "public", "school"):
        return "Comércio / Serviços"
    if b in ("yes", "house", "residential", "apartments", "detached", "farm", "cabin"):
        return "Habitação"
    return "Edificação"


def classify_vegetation_to_species_id(tags: dict) -> int:
    """Mapeia tags OSM (natural/landuse/leaf_type/name) para id_especie (1..9)."""
    natural = tags.get("natural", "").lower()
    landuse = tags.get("landuse", "").lower()
    text = f"{tags.get('name', '')} {tags.get('species', '')} {tags.get('leaf_type', '')}".lower()

    if "medronh" in text or "arbutus" in text:
        return 1  # Medronheiro
    if natural == "heath" or "urze" in text:
        return 2  # Urze-branca / Urze-molar
    if "castanh" in text or "castanea" in text:
        return 3  # Castanheiro
    if "eucalipt" in text or "eucalyptus" in text:
        return 4  # Eucalipto
    if "esteva" in text or "sobro" in text or "sobreir" in text:
        return 5  # Esteva
    if "alecrim" in text:
        return 6  # Alecrim
    if "rosmaninho" in text or "lavanda" in text:
        return 7  # Rosmaninho / Lavanda-brava
    if landuse == "orchard":
        return 8  # Laranjeira (Pomares)
    if landuse in ("farmland", "meadow") or natural == "grassland":
        return 9  # Flora Herbácea de Vale
    if natural == "scrub":
        return 6  # Matos autóctones
    if landuse == "forest" or natural == "wood":
        return 4 if "needleleaved" not in text else 3
    return 9


def save_geojson(features: list, filename: str) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, filename)
    fc = {"type": "FeatureCollection", "features": features}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False)
    return path


def extract_rede_viaria() -> None:
    s, w, n, e = BBOX
    ql = f"""
    [out:json][timeout:45];
    way["highway"~"^(trunk|primary|secondary|tertiary|unclassified|residential|track|service|path)$"]({s},{w},{n},{e});
    out geom 600;
    """
    raw = query_overpass(ql)
    features = []
    for el in raw.get("elements", [])[:600]:
        coords = way_to_linestring_coords(el)
        if len(coords) < 2:
            continue
        tags = el.get("tags", {})
        nome = tags.get("ref") or tags.get("name") or "Caminho Municipal"
        features.append({
            "type": "Feature",
            "properties": {
                "osm_id": el["id"],
                "nome_via": nome[:150],
                "tipo_via": classify_highway(tags),
            },
            "geometry": {"type": "LineString", "coordinates": coords},
        })
    p = save_geojson(features, "osm_rede_viaria.geojson")
    print(f"[1/4] rede_viaria: {len(features)} segmentos guardados em {p}")


def extract_rede_hidrografica() -> None:
    s, w, n, e = BBOX
    ql = f"""
    [out:json][timeout:45];
    way["waterway"~"^(river|stream)$"]({s},{w},{n},{e});
    out geom 450;
    """
    raw = query_overpass(ql)
    features = []
    for el in raw.get("elements", [])[:450]:
        coords = way_to_linestring_coords(el)
        if len(coords) < 2:
            continue
        tags = el.get("tags", {})
        ww = tags.get("waterway", "stream")
        features.append({
            "type": "Feature",
            "properties": {
                "osm_id": el["id"],
                "nome_curso": (tags.get("name") or "Linha de Água")[:150],
                "tipo": "Rio" if ww == "river" else "Ribeira / Barranco",
                "perenidade": "Temporária" if tags.get("intermittent") == "yes" else "Permanente",
            },
            "geometry": {"type": "LineString", "coordinates": coords},
        })
    p = save_geojson(features, "osm_rede_hidrografica.geojson")
    print(f"[2/4] rede_hidrografica: {len(features)} cursos guardados em {p}")


def extract_edificado() -> None:
    s, w, n, e = BBOX
    ql = f"""
    [out:json][timeout:45];
    way["building"]({s},{w},{n},{e});
    out geom 400;
    """
    raw = query_overpass(ql)
    features = []
    for el in raw.get("elements", []):
        ring = way_to_polygon_coords(el)
        if not ring:
            continue
        tags = el.get("tags", {})
        features.append({
            "type": "Feature",
            "properties": {
                "osm_id": el["id"],
                "tipo_edificio": classify_building(tags),
            },
            "geometry": {"type": "Polygon", "coordinates": ring},
        })
        if len(features) >= 400:
            break
    p = save_geojson(features, "osm_edificado.geojson")
    print(f"[3/4] edificado: {len(features)} polígonos guardados em {p}")


def extract_coberto_vegetal() -> None:
    s, w, n, e = BBOX
    ql = f"""
    [out:json][timeout:45];
    (
      way["landuse"~"^(forest|orchard|farmland|meadow)$"]({s},{w},{n},{e});
      way["natural"~"^(wood|scrub|heath|grassland)$"]({s},{w},{n},{e});
    );
    out geom 400;
    """
    raw = query_overpass(ql)
    features = []
    for el in raw.get("elements", []):
        ring = way_to_polygon_coords(el)
        if not ring:
            continue
        tags = el.get("tags", {})
        features.append({
            "type": "Feature",
            "properties": {
                "osm_id": el["id"],
                "id_especie": classify_vegetation_to_species_id(tags),
                "osm_tag": tags.get("landuse") or tags.get("natural") or "",
            },
            "geometry": {"type": "Polygon", "coordinates": ring},
        })
        if len(features) >= 400:
            break
    p = save_geojson(features, "osm_coberto_vegetal.geojson")
    print(f"[4/4] coberto_vegetal: {len(features)} manchas guardadas em {p}")


def main() -> None:
    steps = [
        ("osm_rede_viaria.geojson", extract_rede_viaria),
        ("osm_rede_hidrografica.geojson", extract_rede_hidrografica),
        ("osm_edificado.geojson", extract_edificado),
        # Abordagem inicial via OSM (mantida comentada como registo histórico;
        # substituída pela COS 2025 oficial em 02b_extrair_cos2025_dgt.py):
        # ("osm_coberto_vegetal.geojson", extract_coberto_vegetal),
    ]
    for fname, fn in steps:
        if os.path.exists(os.path.join(OUTPUT_DIR, fname)):
            print(f"[SKIP] {fname} já existe em {OUTPUT_DIR}")
            continue
        fn()
        time.sleep(2)


if __name__ == "__main__":
    main()
