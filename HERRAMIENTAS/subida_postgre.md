# Paso a Paso: base Geovisor en PostgreSQL 

Esta guía cubre todo el proceso desde cero: crear el modelo normalizado y la tabla `geovisor.geovisor` en PostgreSQL/PostGIS, actualizarla cada vez que se suba `boletas`. 

---

## Paso 1: Generar las tablas, índices y carga inicial en PostgreSQL

Ejecutar este bloque en **pgAdmin** o **psql** dentro de la base donde ya existen `geovisor.base_maestra` y `geovisor.boletas`.

Incluye:
- Tablas normalizadas (`alcaldia`, `colonia`, `desarrollo`, `uso`, `sistema_emision`, `predio`, `cuenta`, `facturacion`) con sus `PK` y `FK`, usando `cuenta` como llave maestra.
- **Limpieza automática de guiones en `cuenta`** (`REPLACE(TRIM(...), '-', '')`): convierte `12-34-567-890-123-456` de `boletas` a `1234567890123456` al vuelo para que cruce 100% con `base_maestra`.
- Tabla final `geovisor.geovisor` con los 26 campos + `region` y `manzana` + `liga_maps` generada desde `geom_espacial` (o `x_utm`/`y_utm` en `EPSG:32614` convertido a `4326`).
- Índices `GIST` y `BTREE` para que los filtros de GeoServer respondan rápido.
- **Carga inicial optimizada (sin `LATERAL` sobre `boletas`)**: extrae la última boleta por cuenta en una sola pasada (`tmp_ultima_boleta` con índice) y usa `work_mem = '512MB'` para que los cruces se hagan en RAM en minutos en lugar de horas.

```sql
-- ============================================================================
-- 0. MEMORIA DE SESIÓN PARA QUE LOS CRUCES Y ORDENAMIENTOS CORRAN EN RAM
-- ============================================================================
SET work_mem = '512MB';
SET maintenance_work_mem = '1GB';

-- ============================================================================
-- 1. ESQUEMA Y POSTGIS
-- ============================================================================
CREATE SCHEMA IF NOT EXISTS geovisor;
CREATE EXTENSION IF NOT EXISTS postgis;

-- ============================================================================
-- 2. CATÁLOGOS NORMALIZADOS (3FN)
-- ============================================================================
CREATE TABLE IF NOT EXISTS geovisor.alcaldia (
    id_alcaldia SERIAL PRIMARY KEY,
    alcaldia    TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS geovisor.colonia (
    id_colonia  SERIAL PRIMARY KEY,
    id_alcaldia INTEGER NOT NULL REFERENCES geovisor.alcaldia(id_alcaldia),
    colonia     TEXT NOT NULL,
    UNIQUE (id_alcaldia, colonia)
);

CREATE TABLE IF NOT EXISTS geovisor.desarrollo (
    id_desarrollo SERIAL PRIMARY KEY,
    id_desarol    TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS geovisor.uso (
    id_uso SERIAL PRIMARY KEY,
    uso    TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS geovisor.sistema_emision (
    id_sistema_emision SERIAL PRIMARY KEY,
    sistema_de_emision TEXT NOT NULL UNIQUE
);

-- ============================================================================
-- 3. TABLAS PRINCIPALES: PREDIO, CUENTA Y FACTURACIÓN
-- ============================================================================
CREATE TABLE IF NOT EXISTS geovisor.predio (
    id_predio     SERIAL PRIMARY KEY,
    id_alcaldia   INTEGER REFERENCES geovisor.alcaldia(id_alcaldia),
    id_colonia    INTEGER REFERENCES geovisor.colonia(id_colonia),
    id_desarrollo INTEGER REFERENCES geovisor.desarrollo(id_desarrollo),
    calle         TEXT,
    num_int       INTEGER,
    num_ext       TEXT,
    cod_postal    INTEGER,
    diametro_t    INTEGER,
    num_viviendas INTEGER,
    num_locales   INTEGER,
    x_utm         NUMERIC(14,4),
    y_utm         NUMERIC(14,4),
    geom_point    GEOMETRY(Point, 4326),
    liga_maps     TEXT
);

CREATE TABLE IF NOT EXISTS geovisor.cuenta (
    cuenta            TEXT PRIMARY KEY,
    nombre            TEXT,
    id_predio         INTEGER NOT NULL REFERENCES geovisor.predio(id_predio),
    id_uso            INTEGER REFERENCES geovisor.uso(id_uso),
    tomas_adicionales TEXT
);

CREATE TABLE IF NOT EXISTS geovisor.facturacion (
    id_facturacion     SERIAL PRIMARY KEY,
    cuenta             TEXT NOT NULL REFERENCES geovisor.cuenta(cuenta) ON DELETE CASCADE,
    id_sistema_emision INTEGER REFERENCES geovisor.sistema_emision(id_sistema_emision),
    ano_de_facturacion TEXT,
    bimestre           SMALLINT,
    cargo_del_bimestre NUMERIC(18,2),
    consumo_bimestral  NUMERIC(18,2),
    UNIQUE (cuenta, ano_de_facturacion, bimestre)
);

CREATE INDEX IF NOT EXISTS idx_predio_geom ON geovisor.predio USING GIST (geom_point);
CREATE INDEX IF NOT EXISTS idx_fact_cuenta ON geovisor.facturacion (cuenta);

-- ============================================================================
-- 4. TABLA FINAL PARA GEOSERVER: geovisor.geovisor
-- ============================================================================
CREATE TABLE IF NOT EXISTS geovisor.geovisor (
    cuenta              TEXT PRIMARY KEY,
    nombre              TEXT,
    uso                 TEXT,
    alcaldia            TEXT,
    colonia             TEXT,
    region              TEXT,
    manzana             TEXT,
    id_desarol          TEXT,
    calle               TEXT,
    num_ext             TEXT,
    num_int             INTEGER,
    cod_postal          INTEGER,
    diametro_t          INTEGER,
    num_viviendas       INTEGER,
    num_locales         INTEGER,
    x_utm               NUMERIC(14,4),
    y_utm               NUMERIC(14,4),
    geom_point          GEOMETRY(Point, 4326),
    lon                 DOUBLE PRECISION,
    lat                 DOUBLE PRECISION,
    liga_maps           TEXT,
    sistema_emision     TEXT,
    ano_de_facturacion  TEXT,
    bimestre            SMALLINT,
    cargo_del_bimestre  NUMERIC(18,2),
    consumo_bimestral   NUMERIC(18,2),
    tomas_adicionales   TEXT,
    fecha_actualizacion TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_geovisor_geom            ON geovisor.geovisor USING GIST (geom_point);
CREATE INDEX IF NOT EXISTS idx_geovisor_uso             ON geovisor.geovisor (uso);
CREATE INDEX IF NOT EXISTS idx_geovisor_desarol         ON geovisor.geovisor (id_desarol);
CREATE INDEX IF NOT EXISTS idx_geovisor_sistema_emision ON geovisor.geovisor (sistema_emision);
CREATE INDEX IF NOT EXISTS idx_geovisor_alcaldia        ON geovisor.geovisor (alcaldia);
CREATE INDEX IF NOT EXISTS idx_geovisor_colonia         ON geovisor.geovisor (colonia);
CREATE INDEX IF NOT EXISTS idx_geovisor_region_manzana  ON geovisor.geovisor (region, manzana);

-- ============================================================================
-- 5. CARGA INICIAL OPTIMIZADA (1 sola pasada sobre boletas, sin LATERAL)
-- ============================================================================

-- 5.1 Catálogos
INSERT INTO geovisor.alcaldia (alcaldia)
SELECT DISTINCT TRIM(m.alcaldia) FROM geovisor.base_maestra m
WHERE COALESCE(TRIM(m.alcaldia), '') <> ''
ON CONFLICT (alcaldia) DO NOTHING;

INSERT INTO geovisor.colonia (id_alcaldia, colonia)
SELECT DISTINCT a.id_alcaldia, TRIM(m.colonia)
FROM geovisor.base_maestra m
JOIN geovisor.alcaldia a ON a.alcaldia = TRIM(m.alcaldia)
WHERE COALESCE(TRIM(m.colonia), '') <> ''
ON CONFLICT (id_alcaldia, colonia) DO NOTHING;

INSERT INTO geovisor.desarrollo (id_desarol)
SELECT DISTINCT TRIM(m.id_desarol) FROM geovisor.base_maestra m
WHERE COALESCE(TRIM(m.id_desarol), '') <> ''
ON CONFLICT (id_desarol) DO NOTHING;

INSERT INTO geovisor.uso (uso)
SELECT DISTINCT TRIM(m.uso) FROM geovisor.base_maestra m
WHERE COALESCE(TRIM(m.uso), '') <> ''
ON CONFLICT (uso) DO NOTHING;

INSERT INTO geovisor.sistema_emision (sistema_de_emision)
SELECT DISTINCT TRIM(b."SISTEMA_DE_EMISION") FROM geovisor.boletas b
WHERE COALESCE(TRIM(b."SISTEMA_DE_EMISION"), '') <> ''
ON CONFLICT (sistema_de_emision) DO NOTHING;

-- 5.2 Extraer la última boleta por cuenta en UNA sola lectura de boletas
--     (limpiando guiones de NUMERO_DE_CUENTA_PRINCIPAL al vuelo)
DROP TABLE IF EXISTS tmp_ultima_boleta;
CREATE TEMP TABLE tmp_ultima_boleta AS
SELECT DISTINCT ON (REPLACE(TRIM(b."NUMERO_DE_CUENTA_PRINCIPAL"), '-', ''))
    REPLACE(TRIM(b."NUMERO_DE_CUENTA_PRINCIPAL"), '-', '') AS cuenta_limpia,
    TRIM(b."SISTEMA_DE_EMISION")          AS sistema_emision,
    COALESCE(NULLIF(TRIM(b."ANO_DE_FACTURACION"), ''), 'SIN_ANO') AS ano_de_facturacion,
    COALESCE(b."BIMESTRE"::SMALLINT, 0)   AS bimestre,
    ROUND(COALESCE(b."CARGO_DEL_BIMESTRE", 0), 2)::NUMERIC(18,2) AS cargo_del_bimestre,
    ROUND(COALESCE(b."CONSUMO_BIMESTRAL", 0), 2)::NUMERIC(18,2)  AS consumo_bimestral,
    b."BANDERA_DE_NUMERO_DE_TOMAS"        AS bandera_tomas
FROM geovisor.boletas b
WHERE COALESCE(REPLACE(TRIM(b."NUMERO_DE_CUENTA_PRINCIPAL"), '-', ''), '') <> ''
ORDER BY
    REPLACE(TRIM(b."NUMERO_DE_CUENTA_PRINCIPAL"), '-', ''),
    NULLIF(regexp_replace(b."ANO_DE_FACTURACION", '[^0-9]', '', 'g'), '')::INTEGER DESC NULLS LAST,
    b."BIMESTRE" DESC NULLS LAST;

CREATE INDEX idx_tmp_ub_cuenta ON tmp_ultima_boleta (cuenta_limpia);
ANALYZE tmp_ultima_boleta;

-- 5.3 Preparar base_maestra limpia + geometría EPSG:4326
TRUNCATE TABLE geovisor.facturacion, geovisor.cuenta, geovisor.predio RESTART IDENTITY CASCADE;

DROP TABLE IF EXISTS tmp_base_limpia;
CREATE TEMP TABLE tmp_base_limpia AS
SELECT ROW_NUMBER() OVER (ORDER BY cuenta_limpia) AS rn, *
FROM (
    SELECT DISTINCT ON (REPLACE(TRIM(m.cuenta), '-', ''))
        REPLACE(TRIM(m.cuenta), '-', '') AS cuenta_limpia,
        TRIM(m.nombre) AS nombre,
        a.id_alcaldia,
        c.id_colonia,
        d.id_desarrollo,
        u.id_uso,
        TRIM(m.region) AS region,
        TRIM(m.manzana) AS manzana,
        TRIM(m.calle) AS calle,
        CASE WHEN TRIM(m.num_int) ~ '^[0-9]+$' THEN TRIM(m.num_int)::INTEGER END AS num_int,
        TRIM(m.num_ext) AS num_ext,
        CASE WHEN TRIM(m.cod_postal) ~ '^[0-9]+$' THEN TRIM(m.cod_postal)::INTEGER END AS cod_postal,
        CASE WHEN TRIM(m.diametro_t) ~ '^[0-9]+$' THEN TRIM(m.diametro_t)::INTEGER END AS diametro_t,
        CASE WHEN TRIM(m.num_vivien) ~ '^[0-9]+$' THEN TRIM(m.num_vivien)::INTEGER END AS num_viviendas,
        CASE WHEN TRIM(m.num_locale) ~ '^[0-9]+$' THEN TRIM(m.num_locale)::INTEGER END AS num_locales,
        CASE WHEN TRIM(m.x_utm) ~ '^-?[0-9]+(\.[0-9]+)?$' THEN TRIM(m.x_utm)::NUMERIC(14,4) END AS x_utm,
        CASE WHEN TRIM(m.y_utm) ~ '^-?[0-9]+(\.[0-9]+)?$' THEN TRIM(m.y_utm)::NUMERIC(14,4) END AS y_utm,
        COALESCE(
            CASE
                WHEN m.geom_espacial IS NOT NULL AND ST_SRID(m.geom_espacial) IN (0, 32614)
                    THEN ST_Transform(ST_SetSRID(ST_PointOnSurface(m.geom_espacial), 32614), 4326)
                WHEN m.geom_espacial IS NOT NULL
                    THEN ST_Transform(ST_PointOnSurface(m.geom_espacial), 4326)
            END,
            CASE
                WHEN TRIM(m.x_utm) ~ '^-?[0-9]+(\.[0-9]+)?$'
                 AND TRIM(m.y_utm) ~ '^-?[0-9]+(\.[0-9]+)?$'
                    THEN ST_Transform(ST_SetSRID(ST_MakePoint(TRIM(m.x_utm)::DOUBLE PRECISION, TRIM(m.y_utm)::DOUBLE PRECISION), 32614), 4326)
            END
        ) AS geom_4326
    FROM geovisor.base_maestra m
    LEFT JOIN geovisor.alcaldia a   ON a.alcaldia    = TRIM(m.alcaldia)
    LEFT JOIN geovisor.colonia c    ON c.id_alcaldia = a.id_alcaldia AND c.colonia = TRIM(m.colonia)
    LEFT JOIN geovisor.desarrollo d ON d.id_desarol  = TRIM(m.id_desarol)
    LEFT JOIN geovisor.uso u        ON u.uso         = TRIM(m.uso)
    WHERE COALESCE(REPLACE(TRIM(m.cuenta), '-', ''), '') <> ''
) sub;

CREATE INDEX idx_tmp_bl_cuenta ON tmp_base_limpia (cuenta_limpia);
ANALYZE tmp_base_limpia;

-- 5.4 Poblar predio y cuenta (Hash Join rápido)
INSERT INTO geovisor.predio (
    id_alcaldia, id_colonia, id_desarrollo, calle, num_int, num_ext,
    cod_postal, diametro_t, num_viviendas, num_locales, x_utm, y_utm,
    geom_point, liga_maps
)
SELECT
    id_alcaldia, id_colonia, id_desarrollo, calle, num_int, num_ext,
    cod_postal, diametro_t, num_viviendas, num_locales, x_utm, y_utm,
    geom_4326,
    CASE
        WHEN geom_4326 IS NOT NULL
        THEN 'https://www.google.com/maps?q=' || ST_Y(geom_4326)::TEXT || ',' || ST_X(geom_4326)::TEXT
    END
FROM tmp_base_limpia
ORDER BY rn;

DROP TABLE IF EXISTS tmp_predios_ord;
CREATE TEMP TABLE tmp_predios_ord AS
SELECT id_predio, ROW_NUMBER() OVER (ORDER BY id_predio) AS rn
FROM geovisor.predio;

INSERT INTO geovisor.cuenta (cuenta, nombre, id_predio, id_uso, tomas_adicionales)
SELECT
    t.cuenta_limpia, t.nombre, p.id_predio, t.id_uso, ub.bandera_tomas
FROM tmp_base_limpia t
JOIN tmp_predios_ord p         ON p.rn = t.rn
LEFT JOIN tmp_ultima_boleta ub ON ub.cuenta_limpia = t.cuenta_limpia;

-- 5.5 Poblar facturación (todas las boletas, limpiando guiones en el JOIN)
INSERT INTO geovisor.facturacion (
    cuenta, id_sistema_emision, ano_de_facturacion, bimestre,
    cargo_del_bimestre, consumo_bimestral
)
SELECT DISTINCT ON (
    c.cuenta,
    COALESCE(NULLIF(TRIM(b."ANO_DE_FACTURACION"), ''), 'SIN_ANO'),
    COALESCE(b."BIMESTRE"::SMALLINT, 0)
)
    c.cuenta,
    se.id_sistema_emision,
    COALESCE(NULLIF(TRIM(b."ANO_DE_FACTURACION"), ''), 'SIN_ANO'),
    COALESCE(b."BIMESTRE"::SMALLINT, 0),
    ROUND(COALESCE(b."CARGO_DEL_BIMESTRE", 0), 2),
    ROUND(COALESCE(b."CONSUMO_BIMESTRAL", 0), 2)
FROM geovisor.boletas b
JOIN geovisor.cuenta c ON c.cuenta = REPLACE(TRIM(b."NUMERO_DE_CUENTA_PRINCIPAL"), '-', '')
LEFT JOIN geovisor.sistema_emision se ON se.sistema_de_emision = TRIM(b."SISTEMA_DE_EMISION")
ON CONFLICT (cuenta, ano_de_facturacion, bimestre) DO NOTHING;

-- 5.6 Poblar tabla final geovisor.geovisor (Hash Join directo con tmp_ultima_boleta)
TRUNCATE TABLE geovisor.geovisor;

INSERT INTO geovisor.geovisor (
    cuenta, nombre, uso, alcaldia, colonia, region, manzana, id_desarol,
    calle, num_ext, num_int, cod_postal, diametro_t,
    num_viviendas, num_locales, x_utm, y_utm,
    geom_point, lon, lat, liga_maps,
    sistema_emision, ano_de_facturacion, bimestre,
    cargo_del_bimestre, consumo_bimestral, tomas_adicionales,
    fecha_actualizacion
)
SELECT
    c.cuenta, c.nombre, u.uso, a.alcaldia, col.colonia,
    t.region, t.manzana, d.id_desarol,
    p.calle, p.num_ext, p.num_int, p.cod_postal, p.diametro_t,
    p.num_viviendas, p.num_locales, p.x_utm, p.y_utm,
    p.geom_point, ST_X(p.geom_point), ST_Y(p.geom_point), p.liga_maps,
    ub.sistema_emision,
    ub.ano_de_facturacion, ub.bimestre,
    ub.cargo_del_bimestre, ub.consumo_bimestral,
    c.tomas_adicionales, NOW()
FROM geovisor.cuenta c
JOIN tmp_base_limpia t           ON t.cuenta_limpia = c.cuenta
JOIN geovisor.predio p           ON p.id_predio     = c.id_predio
LEFT JOIN geovisor.uso u         ON u.id_uso        = c.id_uso
LEFT JOIN geovisor.alcaldia a    ON a.id_alcaldia   = p.id_alcaldia
LEFT JOIN geovisor.colonia col   ON col.id_colonia  = p.id_colonia
LEFT JOIN geovisor.desarrollo d  ON d.id_desarrollo = p.id_desarrollo
LEFT JOIN tmp_ultima_boleta ub   ON ub.cuenta_limpia = c.cuenta;

ANALYZE geovisor.geovisor;
```

---

## Paso 2: Crear el procedimiento de actualización periódica de `boletas`

Cada vez que se exporte `boletas` de la otra base y se resuban manualmente a  PostgreSQL, **solo ejecutar `CALL geovisor.actualizar_todo();`**. Limpia los guiones al vuelo y actualiza los 4 campos de facturación (`ano_de_facturacion`, `bimestre`, `consumo_bimestral`, `cargo_del_bimestre`) sin tocar `predio` ni `cuenta`.

```sql
CREATE OR REPLACE PROCEDURE geovisor.actualizar_todo()
LANGUAGE plpgsql
AS $$
BEGIN
    INSERT INTO geovisor.facturacion (
        cuenta, ano_de_facturacion, bimestre, consumo_bimestral, cargo_del_bimestre
    )
    SELECT DISTINCT ON (
        c.cuenta,
        COALESCE(NULLIF(TRIM(b."ANO_DE_FACTURACION"), ''), 'SIN_ANO'),
        COALESCE(b."BIMESTRE"::SMALLINT, 0)
    )
        c.cuenta,
        COALESCE(NULLIF(TRIM(b."ANO_DE_FACTURACION"), ''), 'SIN_ANO'),
        COALESCE(b."BIMESTRE"::SMALLINT, 0),
        ROUND(COALESCE(b."CONSUMO_BIMESTRAL", 0), 2),
        ROUND(COALESCE(b."CARGO_DEL_BIMESTRE", 0), 2)
    FROM geovisor.boletas b
    JOIN geovisor.cuenta c ON c.cuenta = REPLACE(TRIM(b."NUMERO_DE_CUENTA_PRINCIPAL"), '-', '')
    ON CONFLICT (cuenta, ano_de_facturacion, bimestre) DO UPDATE
    SET consumo_bimestral  = EXCLUDED.consumo_bimestral,
        cargo_del_bimestre = EXCLUDED.cargo_del_bimestre;

    WITH ultima_facturacion AS (
        SELECT DISTINCT ON (f.cuenta)
            f.cuenta, f.ano_de_facturacion, f.bimestre,
            f.consumo_bimestral, f.cargo_del_bimestre
        FROM geovisor.facturacion f
        ORDER BY f.cuenta,
                 NULLIF(regexp_replace(f.ano_de_facturacion, '[^0-9]', '', 'g'), '')::INTEGER DESC NULLS LAST,
                 f.bimestre DESC NULLS LAST
    )
    UPDATE geovisor.geovisor g
    SET ano_de_facturacion  = uf.ano_de_facturacion,
        bimestre            = uf.bimestre,
        consumo_bimestral   = uf.consumo_bimestral,
        cargo_del_bimestre  = uf.cargo_del_bimestre,
        fecha_actualizacion = NOW()
    FROM ultima_facturacion uf
    WHERE g.cuenta = uf.cuenta;
END;
$$;
```

---

