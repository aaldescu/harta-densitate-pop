-- Schema DB pentru harta densității populației — Faza 1
-- Rulat automat la prima pornire a containerului PostGIS (docker-entrypoint-initdb.d).

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;  -- căutare fuzzy pe nume

-- ---------------------------------------------------------------------------
-- Județe
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS judet (
  id             serial PRIMARY KEY,
  cod            text UNIQUE,                 -- cod județ (ex. mnemonic sau SIRUTA județ)
  nume           text NOT NULL,
  geom           geometry(MultiPolygon, 3857),
  populatie      integer,
  suprafata_kmp  double precision,
  densitate      double precision             -- populatie / suprafata_kmp
);
CREATE INDEX IF NOT EXISTS idx_judet_geom ON judet USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_judet_nume_trgm ON judet USING GIN (nume gin_trgm_ops);

-- ---------------------------------------------------------------------------
-- UAT — comune, orașe, municipii
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS uat (
  id             serial PRIMARY KEY,
  siruta         text UNIQUE,                 -- cheia de legătură cu datele INS
  nume           text NOT NULL,
  tip            text,                        -- comuna / oras / municipiu
  judet_cod      text REFERENCES judet(cod),
  geom           geometry(MultiPolygon, 3857),
  populatie          integer,                 -- populația care dă densitatea (rezidentă)
  sursa              text,                    -- 'RPL2021'
  an_sursa           smallint,                -- 2021
  populatie_domiciliu integer,               -- TEMPO POP107D (după domiciliu, secundar)
  an_domiciliu       smallint,                -- anul cifrei TEMPO (ex. 2025)
  suprafata_kmp      double precision,
  densitate          double precision,        -- populatie / suprafata_kmp
  clasa_dens         smallint                 -- bucket 0..N pt. colorare
);
CREATE INDEX IF NOT EXISTS idx_uat_geom ON uat USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_uat_nume_trgm ON uat USING GIN (nume gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_uat_judet ON uat (judet_cod);

-- ---------------------------------------------------------------------------
-- Hexagoane H3 400m — densitate fină (Kontur)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS hex_400m (
  h3            text PRIMARY KEY,             -- index H3
  geom          geometry(Polygon, 3857),
  populatie     double precision,             -- Kontur
  arie_kmp      double precision,
  densitate     double precision,
  clasa_dens    smallint,
  uat_siruta    text                          -- UAT care conține hexagonul (agregare)
);
CREATE INDEX IF NOT EXISTS idx_hex_geom ON hex_400m USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_hex_uat ON hex_400m (uat_siruta);

-- ---------------------------------------------------------------------------
-- Praguri clase densitate (loc/km²) — aceleași pe UAT și hexagon pt. comparabilitate.
-- clasa 0: 0-10, 1: 10-50, 2: 50-100, 3: 100-500, 4: 500-1500, 5: 1500-5000, 6: 5000+
-- Funcție folosită de ETL pentru a atribui clasa_dens.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION clasa_densitate(d double precision)
RETURNS smallint AS $$
BEGIN
  IF d IS NULL         THEN RETURN NULL;
  ELSIF d < 10         THEN RETURN 0;
  ELSIF d < 50         THEN RETURN 1;
  ELSIF d < 100        THEN RETURN 2;
  ELSIF d < 500        THEN RETURN 3;
  ELSIF d < 1500       THEN RETURN 4;
  ELSIF d < 5000       THEN RETURN 5;
  ELSE                      RETURN 6;
  END IF;
END;
$$ LANGUAGE plpgsql IMMUTABLE;
