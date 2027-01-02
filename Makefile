.PHONY: lab-database up down test backup restore-test tables copy-database ncp-terms
up:
	docker compose up -d --build --wait
down:
	docker compose down
test:
	uv run ruff check . && uv run pytest
backup:
	docker compose run --rm --build backup
restore-test:
	docker compose run --rm --build backup restore-test.sh

tables:
	cat infra/sql/*.sql | docker compose exec -T db psql -v ON_ERROR_STOP=1 -U cnr -d cnr

# Needs SOURCE_DATABASE_URL in the shell. See docs/database-move.md
copy-database:
	docker compose run --rm -v "$(CURDIR)/tools:/tools:ro" -e SOURCE_DATABASE_URL api \
		/app/.venv/bin/python /tools/copy_database.py $(ARGS)

# Checks the files ncp-terms*.csv in this folder; ARGS=--load writes them. See tools/load_ncp_terms.py
NCP_FILES = $(wildcard ncp-terms*.csv)
ncp-terms:
	docker compose run --rm -v "$(CURDIR)/tools:/tools:ro" \
		$(foreach f,$(NCP_FILES),-v "$(CURDIR)/$(f):/terms/$(f):ro") \
		api /app/.venv/bin/python /tools/load_ncp_terms.py $(addprefix /terms/,$(NCP_FILES)) $(ARGS)

# For a database made before the ML laboratory moved in. Safe to run again.
lab-database:
	docker compose exec -T db bash /docker-entrypoint-initdb.d/lab-database.sh
