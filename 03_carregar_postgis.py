"""
03_carregar_postgis.py
Transformação de coordenadas (EPSG:4326 -> EPSG:3763) e carga em lote dos dados
extraídos em ./dados_extraidos/ para PostgreSQL/PostGIS.

Uso:
  python 03_carregar_postgis.py --dry-run    # Valida os ficheiros e mostra o plano sem gravar na BD
  python 03_carregar_postgis.py              # Executa a carga na base de dados configurada

Variáveis de ambiente suportadas:
  PGHOST (default: localhost), PGPORT (5432), PGDATABASE (bde_apicultura_replica),
  PGUSER (postgres), PGPASSWORD
"""

import argparse
import json
import os
from typing import Callable

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_extraidos")


def load_geojson_features(filename: str) -> list:
    path = os.path.join(DATA_DIR, filename)
    if not os.path.exists(path):
        raise FileNotFoundError(f"Ficheiro não encontrado: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f).get("features", [])


def build_load_specs() -> list:
    """Define o mapeamento entre cada GeoJSON extraído e a respetiva tabela PostGIS (3FN)."""
    return [
        {
            "file": "caop_monchique_freguesias.geojson",
            "table": "freguesias",
            "sql": """
                INSERT INTO freguesias (nome_freguesia, geom)
                VALUES (%s, ST_Multi(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 3763)))
                ON CONFLICT (nome_freguesia) DO NOTHING;
            """,
            "row_fn": lambda ft: (
                ft["properties"].get("freguesia"),
                json.dumps(ft["geometry"]),
            ),
        },
        {
            "file": "osm_rede_viaria.geojson",
            "table": "rede_viaria",
            "sql": """
                INSERT INTO rede_viaria (nome_via, tipo_via, geom)
                VALUES (%s, %s, ST_Multi(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 3763)));
            """,
            "row_fn": lambda ft: (
                ft["properties"].get("nome_via"),
                ft["properties"].get("tipo_via"),
                json.dumps(ft["geometry"]),
            ),
        },
        {
            "file": "osm_rede_hidrografica.geojson",
            "table": "rede_hidrografica",
            "sql": """
                INSERT INTO rede_hidrografica (nome_curso, tipo, perenidade, geom)
                VALUES (%s, %s, %s, ST_Multi(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 3763)));
            """,
            "row_fn": lambda ft: (
                ft["properties"].get("nome_curso"),
                ft["properties"].get("tipo"),
                ft["properties"].get("perenidade"),
                json.dumps(ft["geometry"]),
            ),
        },
        {
            "file": "osm_edificado.geojson",
            "table": "edificado",
            "sql": """
                INSERT INTO edificado (tipo_edificio, geom)
                VALUES (%s, ST_Multi(ST_MakeValid(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 3763))));
            """,
            "row_fn": lambda ft: (
                ft["properties"].get("tipo_edificio"),
                json.dumps(ft["geometry"]),
            ),
        },
        {
            "file": "cos2025_coberto_vegetal.geojson",
            "table": "coberto_vegetal",
            "sql": """
                INSERT INTO coberto_vegetal (id_especie, geom)
                VALUES (%s, ST_Multi(ST_MakeValid(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 3763))));
            """,
            "row_fn": lambda ft: (
                ft["properties"].get("id_especie"),
                json.dumps(ft["geometry"]),
            ),
        },
    ]


def run_etl(dry_run: bool = False, replace_coberto: bool = False) -> None:
    specs = build_load_specs()
    if replace_coberto:
        specs = [sp for sp in specs if sp["table"] == "coberto_vegetal"]
    if dry_run:
        print("=== MODO DRY-RUN (validação sem escrita na BD) ===")
        for sp in specs:
            feats = load_geojson_features(sp["file"])
            sample_row = sp["row_fn"](feats[0]) if feats else ()
            print(f"- {sp['table']:20s} <- {sp['file']} ({len(feats)} registos) | exemplo attrs: {sample_row[:-1]}")
        return

    import getpass
    import psycopg2
    from psycopg2.extras import execute_batch

    pg_pass = os.getenv("PGPASSWORD") or getpass.getpass("Password do PostgreSQL (user postgres): ")
    conn = psycopg2.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
        dbname=os.getenv("PGDATABASE", "bde_apicultura_replica"),
        user=os.getenv("PGUSER", "postgres"),
        password=pg_pass,
    )
    try:
        with conn.cursor() as cur:
            for sp in specs:
                if replace_coberto and sp["table"] == "coberto_vegetal":
                    cur.execute("TRUNCATE TABLE coberto_vegetal RESTART IDENTITY;")
                    print("[INFO] Tabela coberto_vegetal limpa para receber COS 2025.")
                feats = load_geojson_features(sp["file"])
                rows = [sp["row_fn"](ft) for ft in feats if ft.get("geometry")]
                execute_batch(cur, sp["sql"], rows, page_size=200)
                cur.execute(f"ANALYZE {sp['table']};")
                print(f"[OK] {sp['table']}: {len(rows)} registos carregados e índice GiST atualizado.")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Carga ETL para PostgreSQL/PostGIS (EPSG:3763)")
    parser.add_argument("--dry-run", action="store_true", help="Valida ficheiros sem escrever na BD")
    parser.add_argument("--replace-coberto", action="store_true", help="Substitui apenas coberto_vegetal pela COS 2025")
    args = parser.parse_args()
    run_etl(dry_run=args.dry_run, replace_coberto=args.replace_coberto)
