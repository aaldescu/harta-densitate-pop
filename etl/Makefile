# Pipeline ETL. Rulează din folderul etl/ după ce DB (docker) e pornit.

.PHONY: install download seed uat hex all

install:
	pip install -r requirements.txt

download:
	python download.py

# Date sintetice de test (fără descărcări) — pentru a valida stack-ul.
seed:
	python seed.py

uat:
	python build_uat.py

hex:
	python build_hex.py

# Pipeline complet cu date reale (necesită data/ populat — vezi download).
all: uat hex
	@echo "ETL complet."
