.PHONY: test test-backend test-frontend

test: test-backend test-frontend

test-backend:
	pytest -q

test-frontend:
	cd frontend && npm test -- --run
