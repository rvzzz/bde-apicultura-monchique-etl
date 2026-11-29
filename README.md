# `bde_apicultura` — Pipeline ETL (*Extract, Transform, Load*) e SQL (PostGIS)

Repositório de apoio ao trabalho final da unidade curricular de **Bases de Dados Espaciais (BDE)** — Mestrado em Ciência e Sistemas de Informação Geográfica (CSIG), **NOVA IMS** (2026/2027), dedicado à modelação e implementação de uma base de dados espacial em **PostgreSQL/PostGIS** para apoio à atividade apícola na **Serra de Monchique**.

Este repositório reúne os *scripts* Python do processo **ETL** (*Extract, Transform, Load*), os ficheiros SQL (DDL, DML e Vistas Espaciais) e o relatório anterior de revisão da literatura realizado na unidade curricular de Ciência e Sistemas de Informação Geográfica (CSIG).

---

## 1. Estrutura dos Ficheiros

| Ficheiro | Finalidade | Fonte / API | Saída |
| :--- | :--- | :--- | :--- |
| `sql/01_criar_bd_e_tabelas_ddl.sql` | **DDL (*Data Definition Language*):** criação da extensão PostGIS, 10 tabelas (3FN), restrições `CHECK`, 6 índices `GiST` e *trigger* `ST_Contains`. | PostgreSQL / PostGIS | Estrutura completa (`EPSG:3763`) |
| `sql/02_inserir_dados_sinteticos_dml.sql` | **DML (*Data Manipulation Language*):** catálogo `especies_meliferas` (10) e dados operacionais simulados (`apicultores`, `apiarios`, `colmeias`, `inspecoes_sanitarias`). | Estudo de caso simulado | 646 registos inseridos |
| `sql/03_vistas_espaciais.sql` | Definição exata das **5 Vistas Espaciais Dinâmicas** usadas no QGIS e na análise espacial. | PostGIS | `v_raio_voo_apiarios`, `v_auditoria_legal_apiarios`, `v_distancia_agua_apiarios`, `v_recursos_meliferos_apiarios`, `v_resumo_por_freguesia` |
| `01_extrair_caop_freguesias.py` | Extração dos limites administrativos oficiais (3 freguesias de Monchique, 16 municípios do Algarve e 18 distritos de Portugal Continental). | **DGT — OGC API Features** (`ogcapi.dgterritorio.gov.pt`) | `caop_*.geojson` (`EPSG:4326`) |
| `02_extrair_osm_overpass.py` | Extração vetorial das camadas viária, hidrográfica e edificado na *bounding box* `(37.24, -8.72, 37.42, -8.45)` e mapeamento de *tags* OSM para o esquema 3FN. | **OpenStreetMap — Overpass API** (`overpass-api.de` + espelhos) | `osm_rede_viaria.geojson` (600), `osm_rede_hidrografica.geojson` (450), `osm_edificado.geojson` (400) |
| `02b_extrair_cos2025_dgt.py` | Extração oficial da Carta de Ocupação do Solo (**COS 2025**) por *bounding box* (paginada) e mapeamento Nível 4 → `especies_meliferas` (excluindo urbano, água e rocha). | **DGT — OGC API Features** (`cos2025v1`) | `cos2025_coberto_vegetal.geojson` (2391 polígonos) |
| `03_carregar_postgis.py` | Validação (`--dry-run`), substituição (`--replace-coberto`) e carregamento em lote para PostgreSQL/PostGIS com conversão de coordenadas (`EPSG:4326` → `EPSG:3763`), `ST_Multi`, `ST_MakeValid` e `ANALYZE`. | `psycopg2` + **PostGIS** (`ST_GeomFromGeoJSON`, `ST_Transform`, `ST_Multi`) | Tabelas `freguesias`, `rede_viaria`, `rede_hidrografica`, `edificado`, `coberto_vegetal` |
| `BDE - Trabalho Final - Jose Valerio (20261275).pdf` | Relatório final completo da unidade curricular de Bases de Dados Espaciais (BDE, NOVA IMS, 2026/2027). | NOVA IMS | Relatório final (PDF) |
| `CSIG - Trabalho Final - José Valério (20261275).pdf` | Trabalho prévio de revisão da literatura sobre SIG na apicultura (unidade curricular de CSIG, NOVA IMS, 2026), citado no relatório. | NOVA IMS | Documento PDF de referência |

---

## 2. Notas Técnicas sobre o Processo ETL

1. **Delimitação Espacial (*Bounding Box*):**  
   A extração via **Overpass QL** (*Query Language*) utiliza a caixa envolvente `37.24° N, -8.72° W, 37.42° N, -8.45° W`. Como a diretiva `out geom;` devolve a geometria integral de cada *way* que interseta a caixa, os troços de estradas e ribeiras que atravessam a fronteira do concelho mantêm o seu traçado completo, evitando distorções no cálculo de distâncias para apiários junto ao limite administrativo.
2. **Projeção Cartográfica (`EPSG:4326` → `EPSG:3763`):**  
   Todas as APIs devolvem coordenadas geográficas em WGS84 (`EPSG:4326`). Na inserção em PostgreSQL, cada geometria é convertida no servidor através de:
   ```sql
   ST_Multi(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326), 3763))
   ```
   garantindo uniformidade geométrica (`MultiPolygon` / `MultiLineString`) e medições métricas em metros e hectares.
3. **Dados Operacionais Simulados:**  
   Os registos de `apicultores` (6), `apiarios` (18), `colmeias` (504), `inspecoes_sanitarias` (108) e o catálogo `especies_meliferas` (10) são simulados (face à confidencialidade do cadastro DGAV) e inseridos via `sql/02_inserir_dados_sinteticos_dml.sql`, com atribuição automática de `id_freguesia` pelo *trigger* espacial `ST_Contains`.

---

## 3. Como Executar

```bash
# 1. Instalar dependências Python
pip install -r requirements.txt

# 2. Criar a estrutura da base de dados (DDL) em PostgreSQL/PostGIS
psql -U postgres -d bde_apicultura -f sql/01_criar_bd_e_tabelas_ddl.sql

# 3. Extrair dados geográficos reais (DGT/CAOP, OpenStreetMap e DGT/COS 2025)
python 01_extrair_caop_freguesias.py
python 02_extrair_osm_overpass.py
python 02b_extrair_cos2025_dgt.py

# 4. Validar a preparação dos dados sem escrever na BD (--dry-run)
python 03_carregar_postgis.py --dry-run

# 5. Carregar camadas espaciais em PostgreSQL/PostGIS
# (definir PGDATABASE e PGPASSWORD no ambiente; em PowerShell: $env:PGDATABASE="bde_apicultura"; $env:PGPASSWORD="...")
PGDATABASE=bde_apicultura PGPASSWORD=sua_password python 03_carregar_postgis.py

# 6. Inserir dados operacionais simulados (DML) e criar as 5 vistas espaciais
psql -U postgres -d bde_apicultura -f sql/02_inserir_dados_sinteticos_dml.sql
psql -U postgres -d bde_apicultura -f sql/03_vistas_espaciais.sql
```
