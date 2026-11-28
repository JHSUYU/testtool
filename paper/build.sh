#!/bin/sh
# Build paper.pdf.  Needs pdflatex + bibtex (TeX Live under /bulk/agent-serving/tex/texlive on this node).
set -e
cd "$(dirname "$0")"
export PATH=/bulk/agent-serving/tex/texlive/bin/x86_64-linux:$PATH
/bulk/agent-serving/venv/bin/python gen_numbers.py
pdflatex -interaction=nonstopmode -halt-on-error paper.tex > build.log 2>&1 || { grep -E "^!|^l\.[0-9]+" build.log | head -20; exit 1; }
bibtex paper >> build.log 2>&1 || true
pdflatex -interaction=nonstopmode paper.tex >> build.log 2>&1
pdflatex -interaction=nonstopmode paper.tex >> build.log 2>&1
grep -E "Output written|undefined|Overfull \\\\hbox \([0-9]{2,}" build.log | sort | uniq -c | tail -12
