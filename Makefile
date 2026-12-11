export PYTHONPATH := src
MODEL ?= qwen2.5-coder:7b

install:
	pip install -r requirements.txt

data:
	python -m sqlagent.data_gen

app:
	streamlit run app/streamlit_app.py

demo:
	LLM_PROVIDER=demo streamlit run app/streamlit_app.py

ask:
	python -m sqlagent.cli "$(Q)"

eval:
	python -m sqlagent.evaluate --model $(MODEL)

eval-oracle:
	python -m sqlagent.evaluate --oracle

test:
	pytest -q
