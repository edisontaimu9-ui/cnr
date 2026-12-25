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
