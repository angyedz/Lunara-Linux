.PHONY: iso test check

iso:
	sudo bash scripts/build-iso.sh

check:
	for script in scripts/*.sh rootfs/usr/lib/lunara/smoke-check; do bash -n "$script" || exit; done
	python3 -m py_compile tests/boot.py

test:
	python3 tests/boot.py dist/lunara-amd64.iso
