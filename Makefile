PY := .venv/bin/python

.PHONY: run selftest setup app dmg install-local site clean

run:            ## run Glance (terminal mode)
	$(PY) main.py

selftest:       ## dependency + permission check
	$(PY) main.py --selftest

setup:          ## guided memory setup
	$(PY) -m memory setup

app dmg:        ## build Glance.app + DMG (sign/notarize via env, see RELEASING.md)
	bash packaging/build.sh

install-local:  ## install this checkout as the `glance` command
	bash install.sh

site:           ## preview the landing page
	open site/index.html

clean:
	rm -rf build dist __pycache__ memory/__pycache__
