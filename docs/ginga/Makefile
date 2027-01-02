.PHONY: all check

all:
	pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex
	pdflatex -no-shell-escape -halt-on-error -interaction=nonstopmode main.tex

check:
	bash analysis/check.sh $(if $(DREAM),"$(DREAM)")
