.PHONY: iso test check

iso:
	mkdir -p dist
	sudo bash scripts/build-iso.sh

check:
	bash -n scripts/build-iso.sh
	bash -n scripts/configure-rootfs.sh
	bash -n rootfs/usr/lib/lunara/smoke-check
	python3 -m py_compile tests/boot.py lpkg/lpkg.py lpkg/extensions.py lpkg/runtime.py lpkg/build-module.py lpkg/apt_guard.py lpkg/ota.py lpkg/module_api.py lpkg/publish-ota.py
	python3 -m unittest discover -s tests -p 'test_*.py'

test:
	python3 tests/boot.py dist/lunara-amd64.iso
