export PYTHONPATH := src
MODEL ?= qwen2.5-coder:7b
PYTHON ?= python3

.PHONY: install data app demo ask eval eval-oracle test

install:
	$(PYTHON) -m pip install -r requirements.txt

data:
	$(PYTHON) -m sqlagent.data_gen

app:
	$(PYTHON) -m streamlit run app/streamlit_app.py

demo:
	LLM_PROVIDER=demo $(PYTHON) -m streamlit run app/streamlit_app.py

ask:
	$(PYTHON) -m sqlagent.cli "$(Q)"

eval:
	$(PYTHON) -m sqlagent.evaluate --model $(MODEL)

eval-oracle:
	$(PYTHON) -m sqlagent.evaluate --oracle

test:
	$(PYTHON) -m pytest -q
