# Pipeline ETL (arhitectură bazată pe fișiere: DuckDB + PMTiles).
# Necesită: python deps (requirements.txt), GDAL/ogr2ogr, tippecanoe.

.PHONY: install download data tiles all

install:
	pip install -r requirements.txt

download:
	python download.py

# Construiește harta.duckdb + uat.geojson + hex.geojson din sursele descărcate.
data:
	python build_duckdb.py

# Generează tiles.pmtiles din GeoJSON-uri.
tiles:
	./build_tiles.sh

# Pipeline complet.
all: data tiles
	@echo "ETL complet: harta.duckdb + tiles.pmtiles"
