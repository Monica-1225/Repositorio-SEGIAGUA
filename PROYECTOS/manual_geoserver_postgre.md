# Paso a Paso: PostgreSQL + GeoServer WMS + Visor Interactivo

Esta guía cubre todo el proceso desde cero: crear el modelo normalizado y la tabla `geovisor.geovisor` en PostgreSQL/PostGIS, actualizarla cada vez que se suba `boletas`, publicarla en GeoServer con estilos por categoría (`uso`, `id_desarol`, `sistema_emision`), y montar un visor web interactivo donde los filtros **se rellenan solos** sin escribir valores fijos en el código.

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

Cada vez que se exporte `boletas` de la otra base y se resuba manualmente aPostgreSQL, **solo se ejecuta `CALL geovisor.actualizar_todo();`**. Limpia los guiones al vuelo y actualiza los 4 campos de facturación (`ano_de_facturacion`, `bimestre`, `consumo_bimestral`, `cargo_del_bimestre`) sin tocar `predio` ni `cuenta`.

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

## Paso 3: Publicar en GeoServer y crear los estilos SLD

### 3.1 Conectar el Store y publicar capas
1. En GeoServer: **Stores → Add new Store → PostGIS**.
2. Ingresar conexión a BD y en **schema** escribir `geovisor`.
3. En **Layers → Add a new layer**, publicar:
   - `geovisor` (la tabla de puntos, `Declared SRS: EPSG:4326`, *Compute from data*).
   - Existen tablas de polígonos para `alcaldias`, `colonias` y `region_manzana` guardadas en carpeta compartida de Padrón,  se publican desde el **mismo Store**.

### 3.2 Consultar los valores exactos de `sistema_emision`
Aunque en el visor web las opciones **se rellenan solas** (ver Paso 4), para los colores del estilo SLD en GeoServer se necesitan los 5 textos exactos. Estos se obtienen con:

```sql
SELECT DISTINCT sistema_emision FROM geovisor.geovisor ORDER BY 1;
```

### 3.3 Crear 3 estilos SLD + 1 estilo de resaltado
En **Styles → Add a new style** crea:
1. **`estilo_uso`**: 3 reglas `<Rule>` sobre `uso` (`DOMESTICO`, `NO DOMESTICO`, `MIXTO`).
2. **`estilo_desarol`**: 4 reglas `<Rule>` sobre `id_desarol` (`1`, `2`, `3`, `4`).
3. **`estilo_sistema`**: 5 reglas `<Rule>` sobre `sistema_emision` usando los 5 textos del `SELECT DISTINCT`.
4. **`estilo_resaltado`**: para polígonos de alcaldía/colonia seleccionada (borde `#FACC15` de `3px`, relleno `#FACC15` con opacidad `0.15`).

En la capa `geovisor:geovisor` → pestaña **Publishing**, asigna `estilo_uso` como *Default Style* y agrega `estilo_desarol` y `estilo_sistema` en *Additional Styles*.

---

## Paso 4: Visor web interactivo (con filtros que se rellenan solos)

**¿Las opciones de `SISTEMA_DE_EMISION` (y Alcaldías) se rellenan solas?**  
**Sí.** Al abrir la página, el JavaScript consulta el servicio **WFS de GeoServer** (en formato JSON) para descubrir automáticamente qué valores existen en `sistema_emision`, `uso`, `id_desarol` y `alcaldia` y construir los checkboxes y selectores sin escribir valores fijos en el código.

### Guardar este archivo como `visor_wms.html` y ajusta únicamente la variable `GEOSERVER_URL` y los nombres de las capas:

```html
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Geovisor Interactivo WMS</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    html, body, #map { height: 100%; margin: 0; }
  </style>
</head>
<body class="flex h-screen bg-slate-100 text-slate-800">
  <!-- Panel lateral de filtros interactivos -->
  <aside class="w-80 bg-white border-r border-slate-200 p-4 overflow-y-auto flex flex-col gap-4 z-10 shadow">
    <div>
      <h1 class="text-base font-bold text-sky-900">Geovisor Interactivo</h1>
      <p class="text-xs text-slate-500">Filtros y vistas dinámicas sobre GeoServer WMS</p>
    </div>

    <!-- Selector de vista / color -->
    <div>
      <label class="block text-xs font-semibold text-slate-600 mb-1">Colorear puntos por:</label>
      <select id="select-estilo" class="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs">
        <option value="estilo_uso">Uso (Doméstico / No Doméstico / Mixto)</option>
        <option value="estilo_desarol">Nivel de Desarrollo (1 - 4)</option>
        <option value="estilo_sistema">Sistema de Emisión</option> <!---agregar las opciones del SELECT de SQL-->
      </select>
    </div>

    <!-- Checkboxes automáticos (se llenan solos desde WFS) -->
    <div>
      <div class="text-xs font-semibold text-slate-600 mb-1">Uso</div>
      <div id="box-uso" class="space-y-1 text-xs text-slate-700">Cargando...</div>
    </div>

    <div>
      <div class="text-xs font-semibold text-slate-600 mb-1">Desarrollo (id_desarol)</div>
      <div id="box-desarol" class="grid grid-cols-2 gap-1 text-xs text-slate-700">Cargando...</div>
    </div>

    <div>
      <div class="text-xs font-semibold text-slate-600 mb-1">Sistema de Emisión</div>
      <div id="box-sistema" class="space-y-1 text-xs text-slate-700">Cargando...</div>
    </div>

    <!-- Filtros territoriales -->
    <div class="border-t pt-3 space-y-2">
      <div>
        <label class="block text-xs font-semibold text-slate-600 mb-1">Alcaldía (filtra y resalta):</label>
        <select id="select-alcaldia" class="w-full border border-slate-300 rounded-lg px-2 py-1.5 text-xs">
          <option value="">-- Todas las alcaldías --</option>
        </select>
      </div>
      <div>
        <label class="block text-xs font-semibold text-slate-600 mb-1">Colonia (contiene texto):</label>
        <input id="input-colonia" type="text" placeholder="Ej. INSURGENTES"
          class="w-full border border-slate-300 rounded-lg px-2 py-1.5 text-xs" />
      </div>
      <div>
        <label class="block text-xs font-semibold text-slate-600 mb-1">Región-Manzana (separadas por coma):</label>
        <input id="input-regmanz" type="text" placeholder="Ej. 014-025, 014-026"
          class="w-full border border-slate-300 rounded-lg px-2 py-1.5 text-xs" />
      </div>
    </div>

    <!-- Capas de contexto -->
    <div class="border-t pt-3 space-y-1 text-xs">
      <div class="font-semibold text-slate-600 mb-1">Capas de referencia</div>
      <label class="flex items-center gap-2"><input type="checkbox" id="chk-alcaldias" checked /> Alcaldías</label>
      <label class="flex items-center gap-2"><input type="checkbox" id="chk-colonias" /> Colonias</label>
      <label class="flex items-center gap-2"><input type="checkbox" id="chk-regmanz" /> Región-Manzana</label>
    </div>

    <div class="flex gap-2 pt-2">
      <button id="btn-aplicar" class="flex-1 bg-sky-700 hover:bg-sky-800 text-white text-xs font-semibold py-2 rounded-lg">
        Aplicar filtros
      </button>
      <button id="btn-limpiar" class="px-3 border border-slate-300 hover:bg-slate-100 text-xs rounded-lg">
        Limpiar
      </button>
    </div>
  </aside>

  <!-- Mapa -->
  <main class="flex-1 relative">
    <div id="map"></div>
  </main>

  <script>
    const GEOSERVER_URL = "http://localhost:8080/geoserver/geovisor";
    const WMS_URL = `${GEOSERVER_URL}/wms`;
    const WFS_URL = `${GEOSERVER_URL}/wfs`;

    const map = L.map("map").setView([19.35, -99.15], 11);
    L.tileLayer("https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png", {
      attribution: "&copy; OpenStreetMap &copy; CARTO"
    }).addTo(map);

    // Capas de contexto
    const capaAlcaldias = L.tileLayer.wms(WMS_URL, { layers: "geovisor:alcaldias", format: "image/png", transparent: true }).addTo(map);
    const capaColonias  = L.tileLayer.wms(WMS_URL, { layers: "geovisor:colonias", format: "image/png", transparent: true });
    const capaRegManz   = L.tileLayer.wms(WMS_URL, { layers: "geovisor:region_manzana", format: "image/png", transparent: true });

    // Capa de resaltado para alcaldía seleccionada
    const capaResaltado = L.tileLayer.wms(WMS_URL, {
      layers: "geovisor:alcaldias",
      styles: "estilo_resaltado",
      format: "image/png",
      transparent: true,
      CQL_FILTER: "1=0"
    }).addTo(map);

    // Capa principal de puntos
    const capaPuntos = L.tileLayer.wms(WMS_URL, {
      layers: "geovisor:geovisor",
      styles: "estilo_uso",
      format: "image/png",
      transparent: true
    }).addTo(map);

    // Llenar checkboxes automáticamente vía WFS
    async function cargarOpcionesDesdeWFS() {
      const url = `${WFS_URL}?service=WFS&version=1.1.0&request=GetFeature&typeName=geovisor:geovisor&propertyName=uso,id_desarol,sistema_emision,alcaldia&outputFormat=application/json&maxFeatures=5000`;
      try {
        const res = await fetch(url);
        const data = await res.json();
        const sets = { uso: new Set(), id_desarol: new Set(), sistema_emision: new Set(), alcaldia: new Set() };

        data.features.forEach(f => {
          const p = f.properties || {};
          if (p.uso) sets.uso.add(p.uso);
          if (p.id_desarol) sets.id_desarol.add(String(p.id_desarol));
          if (p.sistema_emision) sets.sistema_emision.add(p.sistema_emision);
          if (p.alcaldia) sets.alcaldia.add(p.alcaldia);
        });

        renderCheckboxes("box-uso", "f-uso", [...sets.uso].sort());
        renderCheckboxes("box-desarol", "f-desarol", [...sets.id_desarol].sort());
        renderCheckboxes("box-sistema", "f-sistema", [...sets.sistema_emision].sort());

        const selAlc = document.getElementById("select-alcaldia");
        [...sets.alcaldia].sort().forEach(a => {
          const opt = document.createElement("option");
          opt.value = a;
          opt.textContent = a;
          selAlc.appendChild(opt);
        });
      } catch (e) {
        console.error("No se pudieron cargar opciones WFS (revisa CORS en GeoServer):", e);
      }
    }

    function renderCheckboxes(containerId, name, values) {
      const box = document.getElementById(containerId);
      box.innerHTML = values.map(v => `
        <label class="flex items-center gap-2 cursor-pointer">
          <input type="checkbox" name="${name}" value="${v}" checked />
          <span class="truncate">${v}</span>
        </label>
      `).join("");
    }

    function aplicarFiltros() {
      const estilo = document.getElementById("select-estilo").value;
      const conds = [];

      const leerGrupo = (name, col) => {
        const all = [...document.querySelectorAll(`input[name="${name}"]`)];
        const checked = all.filter(c => c.checked).map(c => `'${c.value.replace(/'/g, "''")}'`);
        if (all.length > 0 && checked.length === 0) return "1=0";
        if (checked.length > 0 && checked.length < all.length) return `${col} IN (${checked.join(",")})`;
        return null;
      };

      [leerGrupo("f-uso", "uso"), leerGrupo("f-desarol", "id_desarol"), leerGrupo("f-sistema", "sistema_emision")]
        .filter(Boolean)
        .forEach(c => conds.push(c));

      const alcaldia = document.getElementById("select-alcaldia").value;
      if (alcaldia) {
        conds.push(`alcaldia = '${alcaldia.replace(/'/g, "''")}'`);
        capaResaltado.setParams({ CQL_FILTER: `alcaldia = '${alcaldia.replace(/'/g, "''")}'` });
      } else {
        capaResaltado.setParams({ CQL_FILTER: "1=0" });
      }

      const colonia = document.getElementById("input-colonia").value.trim();
      if (colonia) conds.push(`colonia ILIKE '%${colonia.replace(/'/g, "''")}%'`);

      const rm = document.getElementById("input-regmanz").value
        .split(",").map(s => s.trim()).filter(Boolean).map(s => `'${s.replace(/'/g, "''")}'`);
      if (rm.length) conds.push(`concatenate(region, '-', manzana) IN (${rm.join(",")})`);

      capaPuntos.setParams({
        styles: estilo,
        CQL_FILTER: conds.length ? conds.join(" AND ") : "INCLUDE"
      });
    }

    // Eventos UI
    document.getElementById("btn-aplicar").onclick = aplicarFiltros;
    document.getElementById("select-estilo").onchange = aplicarFiltros;
    document.getElementById("btn-limpiar").onclick = () => {
      document.querySelectorAll('aside input[type="checkbox"][name]').forEach(c => c.checked = true);
      document.getElementById("select-alcaldia").value = "";
      document.getElementById("input-colonia").value = "";
      document.getElementById("input-regmanz").value = "";
      aplicarFiltros();
    };

    document.getElementById("chk-alcaldias").onchange = e => e.target.checked ? capaAlcaldias.addTo(map) : map.removeLayer(capaAlcaldias);
    document.getElementById("chk-colonias").onchange  = e => e.target.checked ? capaColonias.addTo(map) : map.removeLayer(capaColonias);
    document.getElementById("chk-regmanz").onchange   = e => e.target.checked ? capaRegManz.addTo(map) : map.removeLayer(capaRegManz);

    // Clic en punto -> GetFeatureInfo con liga_maps
    map.on("click", async (e) => {
      const size = map.getSize();
      const b = map.getBounds();
      const params = new URLSearchParams({
        service: "WMS", version: "1.1.1", request: "GetFeatureInfo",
        layers: "geovisor:geovisor", query_layers: "geovisor:geovisor",
        info_format: "application/json", srs: "EPSG:4326",
        bbox: `${b.getWest()},${b.getSouth()},${b.getEast()},${b.getNorth()}`,
        width: size.x, height: size.y,
        x: Math.round(e.containerPoint.x), y: Math.round(e.containerPoint.y)
      });
      const res = await fetch(`${WMS_URL}?${params}`);
      const json = await res.json();
      const f = json.features && json.features[0];
      if (!f) return;
      const p = f.properties;
      L.popup().setLatLng(e.latlng).setContent(`
        <div class="text-xs space-y-1">
          <div class="font-bold text-sky-900">Cuenta: ${p.cuenta}</div>
          <div><b>Nombre:</b> ${p.nombre || "—"}</div>
          <div><b>Uso:</b> ${p.uso || "—"} · <b>Desarol:</b> ${p.id_desarol || "—"}</div>
          <div><b>Sistema:</b> ${p.sistema_emision || "—"}</div>
          <div><b>Última boleta:</b> ${p.ano_de_facturacion || "—"} / Bim ${p.bimestre || "—"}</div>
          <div><b>Consumo:</b> ${p.consumo_bimestral ?? "—"} m³ · <b>Cargo:</b> $${p.cargo_del_bimestre ?? "—"}</div>
          ${p.liga_maps ? `<a href="${p.liga_maps}" target="_blank" class="text-sky-700 underline block pt-1">Abrir en Google Maps</a>` : ""}
        </div>
      `).openOn(map);
    });

    cargarOpcionesDesdeWFS();
  </script>
</body>
</html>
```

> **Nota sobre CORS en GeoServer**: Si se abre `visor_wms.html` desde otro puerto distinto al `8080` de GeoServer, se requiere habilitar CORS en el archivo `web.xml` de GeoServer para que las peticiones `fetch` de WFS y `GetFeatureInfo` funcionen sin bloqueo del navegador.