CXX ?= g++
CXXFLAGS ?= -O2 -Wall -Wextra -Wpedantic -std=c++17
.PHONY: all check test
all: toolbox
toolbox: src/toolbox.cpp
	$(CXX) $(CXXFLAGS) -o $@ $<
check: toolbox
	./toolbox check
	python3 tools/verify_sources.py
test: toolbox
	python3 tests/test_catalog.py
