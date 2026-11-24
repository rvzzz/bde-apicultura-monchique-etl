-- ============================================================================
-- 01_criar_bd_e_tabelas_ddl.sql
-- DDL (Data Definition Language) completo da base de dados espacial: bde_apicultura
-- Modelo Relacional na 3.ª Forma Normal (3FN) | Referencial: ETRS89 / PT-TM06 (EPSG:3763)
-- ============================================================================

-- 1. Criação da base de dados (executar ligado ao postgres, depois ligar a bde_apicultura)
-- CREATE DATABASE bde_apicultura;
-- \c bde_apicultura;

-- 2. Ativação da extensão espacial PostGIS
CREATE EXTENSION IF NOT EXISTS postgis;

-- ============================================================================
-- CATEGORIA 1 — Enquadramento Administrativo e Territorial
-- ============================================================================
CREATE TABLE IF NOT EXISTS freguesias (
    id_freguesia    SERIAL PRIMARY KEY,
    nome_freguesia  VARCHAR(50) NOT NULL UNIQUE,
    geom            geometry(MultiPolygon, 3763) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_freguesias_geom
    ON public.freguesias USING gist (geom);

-- ============================================================================
-- CATEGORIA 2 — Núcleo de Gestão e Exploração Apícola
-- ============================================================================
CREATE TABLE IF NOT EXISTS apicultores (
    id_apicultor            SERIAL PRIMARY KEY,
    id_freguesia_residencia INTEGER REFERENCES freguesias(id_freguesia) ON DELETE SET NULL,
    nif                     VARCHAR(9) NOT NULL UNIQUE,
    numero_dgav             VARCHAR(20) UNIQUE,
    nome                    VARCHAR(100) NOT NULL,
    telefone                VARCHAR(20),
    email                   VARCHAR(100),
    data_registo            DATE DEFAULT CURRENT_DATE
);

CREATE TABLE IF NOT EXISTS apiarios (
    id_apiario              SERIAL PRIMARY KEY,
    id_apicultor            INTEGER NOT NULL REFERENCES apicultores(id_apicultor) ON DELETE RESTRICT,
    id_freguesia            INTEGER NOT NULL REFERENCES freguesias(id_freguesia) ON DELETE RESTRICT,
    nome_apiario            VARCHAR(100) NOT NULL,
    capacidade_max_colmeias INTEGER DEFAULT 30 CHECK (capacidade_max_colmeias >= 1 AND capacidade_max_colmeias <= 100),
    ativo                   BOOLEAN DEFAULT TRUE,
    data_instalacao         DATE DEFAULT CURRENT_DATE,
    geom                    geometry(Point, 3763) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_apiarios_geom
    ON public.apiarios USING gist (geom);

CREATE TABLE IF NOT EXISTS colmeias (
    id_colmeia      SERIAL PRIMARY KEY,
    id_apiario      INTEGER NOT NULL REFERENCES apiarios(id_apiario) ON DELETE CASCADE,
    codigo_colmeia  VARCHAR(20) NOT NULL UNIQUE,
    tipo_modelo     VARCHAR(30) DEFAULT 'Lusitana' CHECK (tipo_modelo IN ('Lusitana', 'Langstroth', 'Dadant', 'Outro')),
    data_instalacao DATE DEFAULT CURRENT_DATE,
    ano_rainha      SMALLINT CHECK (ano_rainha >= 2018),
    ativa           BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS inspecoes_sanitarias (
    id_inspecao         SERIAL PRIMARY KEY,
    id_colmeia          INTEGER NOT NULL REFERENCES colmeias(id_colmeia) ON DELETE CASCADE,
    data_inspecao       DATE NOT NULL DEFAULT CURRENT_DATE,
    estado_vigor        VARCHAR(20) CHECK (estado_vigor IN ('Forte', 'Médio', 'Fraco', 'Morta')),
    presenca_rainha     BOOLEAN DEFAULT TRUE,
    sinais_doenca       VARCHAR(50) DEFAULT 'Nenhum',
    tratamento_aplicado VARCHAR(100),
    observacoes         TEXT
);

-- ============================================================================
-- CATEGORIA 3 — Ecologia, Flora Melífera e Recursos Hídricos
-- ============================================================================
CREATE TABLE IF NOT EXISTS especies_meliferas (
    id_especie          SERIAL PRIMARY KEY,
    nome_cientifico     VARCHAR(100) NOT NULL UNIQUE,
    nome_comum          VARCHAR(100) NOT NULL,
    formacao_vegetal    VARCHAR(150) NOT NULL,
    mes_inicio_floracao SMALLINT CHECK (mes_inicio_floracao >= 1 AND mes_inicio_floracao <= 12),
    mes_fim_floracao    SMALLINT CHECK (mes_fim_floracao >= 1 AND mes_fim_floracao <= 12),
    interesse_apicola   VARCHAR(30) CHECK (interesse_apicola IN ('Néctar', 'Pólen', 'Néctar e Pólen', 'Resina')),
    potencial_melifero  VARCHAR(20) NOT NULL CHECK (potencial_melifero IN ('Muito Alto', 'Alto', 'Médio', 'Baixo', 'Nulo')),
    observacoes         TEXT
);

CREATE TABLE IF NOT EXISTS coberto_vegetal (
    id_coberto  SERIAL PRIMARY KEY,
    id_especie  INTEGER NOT NULL REFERENCES especies_meliferas(id_especie) ON DELETE RESTRICT,
    geom        geometry(MultiPolygon, 3763) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_coberto_vegetal_geom
    ON public.coberto_vegetal USING gist (geom);

CREATE TABLE IF NOT EXISTS rede_hidrografica (
    id_curso_agua   SERIAL PRIMARY KEY,
    nome_curso      VARCHAR(150),
    tipo            VARCHAR(30) DEFAULT 'Ribeira',
    perenidade      VARCHAR(20) DEFAULT 'Permanente' CHECK (perenidade IN ('Permanente', 'Temporária')),
    geom            geometry(MultiLineString, 3763) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rede_hidrografica_geom
    ON public.rede_hidrografica USING gist (geom);

-- ============================================================================
-- CATEGORIA 4 — Infraestruturas e Restrições Legais (DL n.º 203/2005)
-- ============================================================================
CREATE TABLE IF NOT EXISTS rede_viaria (
    id_via      SERIAL PRIMARY KEY,
    nome_via    VARCHAR(150),
    tipo_via    VARCHAR(50) NOT NULL CHECK (tipo_via IN ('Estrada Nacional', 'Estrada Municipal', 'Caminho Rural / Florestal')),
    geom        geometry(MultiLineString, 3763) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rede_viaria_geom
    ON public.rede_viaria USING gist (geom);

CREATE TABLE IF NOT EXISTS edificado (
    id_edificio     SERIAL PRIMARY KEY,
    tipo_edificio   VARCHAR(100) NOT NULL DEFAULT 'Habitação' CHECK (tipo_edificio IN ('Habitação', 'Edificação', 'Comércio / Serviços')),
    geom            geometry(MultiPolygon, 3763) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_edificado_geom
    ON public.edificado USING gist (geom);

-- ============================================================================
-- INTEGRIDADE TOPOLÓGICA — Trigger Espacial (ST_Contains) em apiarios
-- ============================================================================
CREATE OR REPLACE FUNCTION public.fn_apiarios_atribuir_freguesia()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    SELECT f.id_freguesia INTO NEW.id_freguesia
    FROM freguesias f
    WHERE ST_Contains(f.geom, NEW.geom);

    IF NEW.id_freguesia IS NULL THEN
        RAISE EXCEPTION 'O apiário "%" está fora dos limites das freguesias da área de estudo.',
                        NEW.nome_apiario;
    END IF;
    RETURN NEW;
END;
$function$;

DROP TRIGGER IF EXISTS trg_apiarios_freguesia ON apiarios;
CREATE TRIGGER trg_apiarios_freguesia
    BEFORE INSERT OR UPDATE OF geom, id_freguesia ON apiarios
    FOR EACH ROW
    EXECUTE FUNCTION fn_apiarios_atribuir_freguesia();
