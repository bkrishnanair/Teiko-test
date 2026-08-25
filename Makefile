.PHONY: setup pipeline dashboard test clean

# Default python/pip commands (supports Codespaces and local virtual environments)
PYTHON ?= python3
PIP ?= pip3

setup:
	@echo "Installing project dependencies..."
	$(PIP) install -r requirements.txt

pipeline:
	@echo "Executing complete data pipeline (Parts 1-4)..."
	$(PYTHON) load_data.py
	$(PYTHON) analysis.py
	@echo "Pipeline execution completed successfully."

dashboard:
	@echo "Starting Loblaw Bio interactive dashboard on port 8050..."
	$(PYTHON) dashboard.py --port 8050

test:
	$(PYTHON) test_pipeline.py

clean:
	rm -f clinical_trial.db
	rm -rf outputs/
