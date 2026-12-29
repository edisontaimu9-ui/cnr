.PHONY: up down test backup restore-test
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

keys-table:
	docker compose exec -T db psql -v ON_ERROR_STOP=1 -U cnr -d cnr < infra/sql/api_keys.sql
