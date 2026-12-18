GO ?= go
ROUTER_GOOS ?= linux
ROUTER_ARCHES ?= amd64 arm64
BIN_DIR := bin

.PHONY: build test vet clean

build:
	@mkdir -p $(BIN_DIR)
	@for arch in $(ROUTER_ARCHES); do \
		echo "==> kinweave-haos-bridge ($(ROUTER_GOOS)/$$arch, stripped)"; \
		CGO_ENABLED=0 GOOS=$(ROUTER_GOOS) GOARCH=$$arch $(GO) build -trimpath \
			-ldflags "-s -w" \
			-o $(BIN_DIR)/kinweave-haos-bridge-$$arch-stripped \
			./cmd/kinweave-haos-bridge || exit 1; \
	done

test:
	CGO_ENABLED=0 $(GO) test ./...

vet:
	$(GO) vet ./...

clean:
	rm -rf $(BIN_DIR)
