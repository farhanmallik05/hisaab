.PHONY: smoke test eval api console demo-reset warm

PYTHON ?= python

smoke:
	$(PYTHON) -m engine.sie --smoke

warm:
	$(PYTHON) -m engine.sie --warm

test:
	SIE_CACHE_ONLY=1 pytest -v

eval:
	$(PYTHON) -m eval.run_eval

api:
	uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload

console:
	cd console && npm run dev

demo-reset:
	curl -X POST http://localhost:8000/admin/reset -H "Authorization: Bearer $${MUNIM_API_TOKEN:-dev-munim-secret}"
