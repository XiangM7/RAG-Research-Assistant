install:
	python3 -m venv .venv
	.venv/bin/pip install -r backend/requirements.txt
	.venv/bin/pip install -r frontend/requirements.txt
	cd frontend && npm install

test:
	PYTHONPATH=backend .venv/bin/pytest backend/tests -q

run-backend:
	PYTHONPATH=backend .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

run-frontend:
	streamlit run frontend/streamlit_app.py

docker-up:
	docker compose up --build

docker-down:
	docker compose down
