PYTHON ?= python3
.PHONY: all play test parity clean check audit upstream
all:
	$(PYTHON) build.py
check:
	$(PYTHON) build.py --check
test parity:
	$(PYTHON) build.py --test
play:
	@test -f out/yr-snes.sfc && test -f build/yr-snes/game.sym || $(PYTHON) build.py
	.venv/bin/python -B yr/tools/emulate.py
clean:
	$(PYTHON) -B -c 'from pathlib import Path; import shutil; p=Path("build/yr-snes"); (p/"cartridge.json").is_file() and shutil.rmtree(p)'
audit:
	$(PYTHON) tests/source_audit.py --history
upstream:
	$(PYTHON) -B -m builder.port
