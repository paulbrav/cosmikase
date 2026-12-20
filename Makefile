PROFILES ?=
ARGS := $(foreach p,$(PROFILES),--profile $(p))
.PHONY: help bundle plan install verify inventory lint test check plugins-test plugins vm-test
help:
	@echo './cosmikase setup'
	@echo 'make bundle [VERSION=pop26-v1.0.0] [OUT=target/pop26-v1.0.0]'
	@echo 'make plan|install|verify [PROFILES="development desktop"]'
	@echo 'make inventory | check | plugins-test | plugins | vm-test ISO=...'
bundle:
	python3 -IB packaging/bundle.py --version "$(VERSION)" --out "$(OUT)"
plan install verify:
	./cosmikase $@ $(ARGS)
inventory:
	./cosmikase inventory
lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .
	uv run --locked ty check
	shellcheck cosmikase install.sh tests/*.sh proof/isolation/guest.sh
test:
	uv run --locked pytest -q
check: lint test
plugins:
	cargo build --release --locked --manifest-path plugins/Cargo.toml --workspace
plugins-test:
	cargo fmt --manifest-path plugins/Cargo.toml --all --check
	cargo test --manifest-path plugins/Cargo.toml --locked --workspace
	cargo clippy --manifest-path plugins/Cargo.toml --locked --workspace --all-targets -- -D warnings
vm-test:
	./tests/vm.sh "$(ISO)"
