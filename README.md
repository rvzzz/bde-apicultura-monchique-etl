# Pipeline ETL — Extração, Transformação e Carga (`bde_apicultura`)

Este diretório reúne os scripts Python e ficheiros SQL que replicam integralmente o processo de extração, preparação e carregamento dos dados geográficos reais da **Serra de Monchique** para a base de dados espacial **PostgreSQL/PostGIS (`bde_apicultura`)**.

---

## 1. Estrutura dos Ficheiros

| Ficheiro | Finalidade | Fonte / API | Saída |
| :--- | :--- | :--- | :--- |
| `sql/01_criar_bd_e_tabelas_ddl.sql` | **DDL completo:** criação da BD, extensão PostGIS, 10 tabelas (3FN), restrições `CHECK`, 6 índices `GiST` e *trigger* `ST_Contains`. | PostgreSQL / PostGIS | Estrutura completa (`EPSG:3763`) |
| `sql/02_inserir_dados_sinteticos_dml.sql` | **DML completo:** catálogo `especies_meliferas` (9) e dados operacionais simulados (`apicultores`, `apiarios`, `colmeias`, `inspecoes_sanitarias`). | Estudo de caso simulado | 645 registos inseridos |
| `sql/03_vistas_espaciais.sql` | Definição exata das **5 Vistas Espaciais Dinâmicas** usadas no QGIS e na análise espacial. | PostGIS | `v_raio_voo_apiarios`, `v_auditoria_legal_apiarios`, etc. |
| `01_extrair_caop_freguesias.py` | Extração dos limites administrativos oficiais (3 freguesias de Monchique, 16 municípios do Algarve e 18 distritos de Portugal Continental). | **DGT — OGC API Features** (`ogcapi.dgterritorio.gov.pt`) | `caop_*.geojson` (`EPSG:4326`) |
| `02_extrair_osm_overpass.py` | Extração vetorial das camadas viária, hidrográfica e edificado na *bounding box* `(37.24, -8.72, 37.42, -8.45)` e mapeamento de *tags* OSM para o esquema 3FN. | **OpenStreetMap — Overpass API** (`overpass-api.de` + espelhos) | `osm_rede_viaria.geojson` (600), `osm_rede_hidrografica.geojson` (450), `osm_edificado.geojson` (400) |
| `02b_extrair_cos2025_dgt.py` | Extração oficial e contínua da Carta de Ocupação do Solo (**COS 2025**) por *bounding box* (paginada) e mapeamento Nível 4 $\to$ `especies_meliferas` (excluindo urbano, água e rocha). | **DGT — OGC API Features** (`cos2025v1`) | `cos2025_coberto_vegetal.geojson` (2.391 polígonos) |
| `03_carregar_postgis.py` | Validação (`--dry-run`), substituição (`--replace-coberto`) e carga em lote para PostgreSQL/PostGIS com conversão de coordenadas (`EPSG:4326` $\to$ `EPSG:3763`), `ST_Multi`, `ST_MakeValid` e `ANALYZE`. | `psycopg2` + **PostGIS** (`ST_GeomFromGeoJSON`, `ST_Transform`, `ST_Multi`) | Tabelas `freguesias`, `rede_viaria`, `rede_hidrografica`, `edificado`, `coberto_vegetal` |

---

## 2. Notas Técnicas sobre a Extração e Transformação

1. **Delimitação Espacial (*Bounding Box*):**  
   A extração via **Overpass QL** utiliza a caixa envolvente `37.24° N, -8.72° W, 37.42° N, -8.45° W`. Como a diretiva `out geom;` da Overpass API devolve a geometria integral de cada elemento *way* que interseta a caixa, os troços de estradas e ribeiras que atravessam a fronteira do concelho mantêm o seu traçado completo na base de dados. Isto evita distorções no cálculo de distâncias para apiários próximos do limite administrativo.
2. **Projeção Cartográfica (`EPSG:4326` $\to$ `EPSG:3763`):**  
   Todas as APIs devolvem coordenadas geográficas em WGS84 (`EPSG:4326`). Na inserção em PostgreSQL, cada geometria é convertida no servidor através de:
   ```sql
   ST_Multi(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 3763))
   ```
   garantindo uniformidade geométrica (`MultiPolygon` / `MultiLineString`) e medições métricas em metros e hectares.
3. **Dados Operacionais Simulados:**  
   Os registos de `apicultores` (6), `apiarios` (18), `colmeias` (504), `inspecoes_sanitarias` (108) e o catálogo `especies_meliferas` (9) são sintéticos (face à confidencialidade do cadastro DGAV) e carregados diretamente via `INSERT INTO` em SQL, com atribuição automática de `id_freguesia` pelo *trigger* espacial `ST_Contains`.

---

## 3. Como Executar

```bash
# 1. Extrair limites oficiais (CAOP / DGT)
python 01_extrair_caop_freguesias.py

# 2. Extrair camadas territoriais reais (OpenStreetMap / Overpass API)
python 02_extrair_osm_overpass.py

# 3. Validar a preparação dos dados sem escrever na BD (--dry-run)
python 03_carregar_postgis.py --dry-run

# 4. Carregar numa base de dados PostGIS (definindo PGDATABASE / PGPASSWORD)
PGDATABASE=bde_apicultura_replica PGPASSWORD=sua_password python 03_carregar_postgis.py
```
