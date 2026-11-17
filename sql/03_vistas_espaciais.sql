-- ============================================================================
-- 03_vistas_espaciais.sql
-- Definição exata das 5 Vistas Espaciais Dinâmicas (Spatial Views) em PostGIS
-- ============================================================================

-- 1. Vista do Raio de Voo / Forrageamento (buffer dinâmico de 1,5 km)
CREATE OR REPLACE VIEW v_raio_voo_apiarios AS
SELECT a.id_apiario,
       a.nome_apiario,
       f.nome_freguesia AS freguesia,
       1500 AS raio_metros,
       ST_Buffer(a.geom, 1500::double precision)::geometry(Polygon, 3763) AS geom
FROM apiarios a
JOIN freguesias f ON f.id_freguesia = a.id_freguesia;

-- 2. Vista de Auditoria Legal de Apiários (Artigos 5.º e 6.º do DL n.º 203/2005)
CREATE OR REPLACE VIEW v_auditoria_legal_apiarios AS
WITH base AS (
    SELECT a.id_apiario,
           a.nome_apiario,
           ap.nome AS nome_apicultor,
           f.nome_freguesia AS freguesia,
           a.geom,
           (SELECT min(ST_Distance(a.geom, e.geom)) FROM edificado e) AS d_edif,
           (SELECT min(ST_Distance(a.geom, r.geom))
            FROM rede_viaria r
            WHERE r.tipo_via IN ('Estrada Nacional', 'Estrada Municipal')) AS d_via,
           (SELECT min(ST_Distance(a.geom, v.geom))
            FROM apiarios v
            WHERE v.id_apiario <> a.id_apiario AND v.ativo) AS d_viz,
           (SELECT v.nome_apiario
            FROM apiarios v
            WHERE v.id_apiario <> a.id_apiario AND v.ativo
            ORDER BY (a.geom <-> v.geom)
            LIMIT 1) AS viz_nome,
           EXISTS (SELECT 1 FROM edificado e WHERE ST_DWithin(a.geom, e.geom, 100)) AS viola_edif,
           EXISTS (SELECT 1 FROM rede_viaria r
                   WHERE r.tipo_via IN ('Estrada Nacional', 'Estrada Municipal')
                     AND ST_DWithin(a.geom, r.geom, 50)) AS viola_via
    FROM apiarios a
    JOIN apicultores ap ON ap.id_apicultor = a.id_apicultor
    JOIN freguesias f ON f.id_freguesia = a.id_freguesia
)
SELECT id_apiario,
       nome_apiario,
       nome_apicultor,
       freguesia,
       round(d_edif::numeric, 1) AS dist_edificado_m,
       round(d_via::numeric, 1) AS dist_estrada_m,
       round(d_viz::numeric, 1) AS dist_vizinho_mais_proximo_m,
       viz_nome AS apiario_vizinho_proximo,
       CASE
           WHEN viola_edif THEN 'NÃO CONFORME (edificação a <100 m — Art. 5.º DL 203/2005)'
           WHEN viola_via THEN 'NÃO CONFORME (via pública a <50 m — Art. 5.º DL 203/2005)'
           WHEN d_viz < 800 THEN 'ALERTA (vizinho a <800 m — Art. 6.º DL 203/2005)'
           ELSE 'CONFORME (cumpre o DL 203/2005)'
       END AS parecer_legal,
       geom
FROM base;

-- 3. Vista de Disponibilidade Hídrica (Operador KNN <-> com CROSS JOIN LATERAL)
CREATE OR REPLACE VIEW v_distancia_agua_apiarios AS
SELECT a.id_apiario,
       a.nome_apiario,
       f.nome_freguesia AS freguesia,
       round(d.dist::numeric, 1) AS dist_agua_metros,
       d.nome_curso AS curso_agua_proximo,
       CASE
           WHEN d.dist <= 500 THEN 'Excelente (< 500 m)'
           WHEN d.dist <= 1000 THEN 'Adequado (500 - 1000 m)'
           ELSE 'Distante (> 1000 m)'
       END AS classificacao_hidrica,
       a.geom
FROM apiarios a
JOIN freguesias f ON f.id_freguesia = a.id_freguesia
CROSS JOIN LATERAL (
    SELECT h.nome_curso, ST_Distance(a.geom, h.geom) AS dist
    FROM rede_hidrografica h
    ORDER BY (a.geom <-> h.geom)
    LIMIT 1
) d;

-- 4. Vista de Recursos Melíferos no Raio de Voo de 1,5 km
DROP VIEW IF EXISTS v_recursos_meliferos_apiarios;
CREATE OR REPLACE VIEW v_recursos_meliferos_apiarios AS
SELECT a.id_apiario,
       a.nome_apiario,
       f.nome_freguesia AS freguesia,
       round(COALESCE(fl.area_muito_alto_m2, 0)::numeric / 10000, 1) AS flora_muito_alto_ha,
       round(COALESCE(fl.area_alto_m2, 0)::numeric / 10000, 1) AS flora_alto_ha,
       round(COALESCE(fl.area_m2, 0)::numeric / 10000, 1) AS flora_melifera_ha,
       round((COALESCE(fl.area_m2, 0) / (pi() * 1500 * 1500) * 100)::numeric, 1) AS perc_raio_com_flora,
       COALESCE(hb.lista_formacoes, 'Sem flora melífera relevante') AS lista_flora_habitats,
       COALESCE(hb.lista_especies, 'Sem espécies registadas') AS lista_especies,
       a.geom
FROM apiarios a
JOIN freguesias f ON f.id_freguesia = a.id_freguesia
LEFT JOIN LATERAL (
    SELECT sum(ST_Area(ST_Intersection(cv.geom, ST_Buffer(a.geom, 1500)))) FILTER (WHERE e.potencial_melifero = 'Muito Alto') AS area_muito_alto_m2,
           sum(ST_Area(ST_Intersection(cv.geom, ST_Buffer(a.geom, 1500)))) FILTER (WHERE e.potencial_melifero = 'Alto') AS area_alto_m2,
           sum(ST_Area(ST_Intersection(cv.geom, ST_Buffer(a.geom, 1500)))) AS area_m2
    FROM coberto_vegetal cv
    JOIN especies_meliferas e ON e.id_especie = cv.id_especie
    WHERE e.potencial_melifero IN ('Muito Alto', 'Alto')
      AND ST_DWithin(cv.geom, a.geom, 1500)
) fl ON true
LEFT JOIN LATERAL (
    SELECT string_agg(DISTINCT e.formacao_vegetal, ' • ' ORDER BY e.formacao_vegetal) AS lista_formacoes,
           string_agg(DISTINCT e.nome_comum, ' • ' ORDER BY e.nome_comum) AS lista_especies
    FROM coberto_vegetal cv
    JOIN especies_meliferas e ON e.id_especie = cv.id_especie
    WHERE e.potencial_melifero IN ('Muito Alto', 'Alto', 'Médio')
      AND ST_DWithin(cv.geom, a.geom, 1500)
) hb ON true;

-- 5. Vista de Resumo Territorial e Densidade Apícola por Freguesia
CREATE OR REPLACE VIEW v_resumo_por_freguesia AS
SELECT f.id_freguesia,
       f.nome_freguesia,
       count(DISTINCT a.id_apiario) AS total_apiarios,
       count(col.id_colmeia) AS total_colmeias,
       count(DISTINCT a.id_apicultor) AS total_apicultores,
       round((ST_Area(f.geom) / 1000000.0)::numeric, 1) AS area_freguesia_km2,
       round(count(col.id_colmeia)::numeric / (ST_Area(f.geom) / 1000000.0)::numeric, 2) AS densidade_colmeias_km2,
       f.geom
FROM freguesias f
LEFT JOIN apiarios a ON a.id_freguesia = f.id_freguesia
LEFT JOIN colmeias col ON col.id_apiario = a.id_apiario AND col.ativa
GROUP BY f.id_freguesia, f.nome_freguesia, f.geom;
