# The interface: people, agents and CI run the same targets.
EXAMPLES := payroll ledger datechk orders loan
export COBFRONT ?= $(or $(shell command -v cobfront),$(CURDIR)/deps/cobfront/target/release/cobfront)

.PHONY: help deps test unit end-to-end examples site clean $(EXAMPLES)
help:        ## list the targets
	@grep -hE '^[a-z-]+: .*##|^[a-z-]+:  +##' $(MAKEFILE_LIST) | sed 's/:.*## /\t/' | expand -t 14

deps:        ## build cobfront, the COBOL parser, into deps/
	scripts/get-deps.sh

test: unit end-to-end ## all tests

unit:        ## tests that need only Python
	python3 -m unittest -v tests.test_units

end-to-end:  ## tests that compile and run COBOL and Rust
	python3 -m unittest -v tests.test_end_to_end

examples: $(EXAMPLES) ## check the examples again and rewrite their reports (-j runs them together)

$(EXAMPLES):
	python3 -m rustproof modernize examples/$@/$@.cbl --replay examples/$@/rounds -o examples/$@ --mutants 100

site:        ## the GitHub Pages site, into build/site
	python3 site/build.py

clean:       ## remove what was built
	rm -rf build
