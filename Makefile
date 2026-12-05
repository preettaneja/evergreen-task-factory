.PHONY: install test run validate report doctor
install:
	pip install -e '.[dev]'
test:
	python -m pytest
doctor:
	evergreen doctor
run:
	evergreen run
validate:
	evergreen validate
report:
	evergreen report
