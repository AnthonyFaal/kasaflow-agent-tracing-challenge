.PHONY: run test eval-dry eval
run:
	uvicorn kasaflow.main:app --reload
test:
	python -m pytest
eval-dry:
	python -m scripts.evaluate --dry-run
eval:
	python -m scripts.evaluate --run
