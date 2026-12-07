# Poster sources

Builds the 48 × 36 in poster from the project's results (`scaling.csv`) and the January 2013 events (`data/2013-01.npz`).

Run from the project folder:

```
python poster/src/build_poster.py poster/build . 2026-12-07T12:00:00Z
python poster/src/build_standalone.py poster/build/project/Main.dc.html poster/poster.html "#1757ac"
```

- `build_poster.py` fills `poster_template.html` with the charts and writes the canvas artboard (`Main.dc.html`).
- `build_standalone.py` turns the artboard into a plain page (`poster/poster.html`) that opens and prints in any browser.
- Print `poster/poster.html` to PDF at 48 × 36 in with backgrounds on, or use Edge headless:
  `msedge --headless=new --no-pdf-header-footer --print-to-pdf=poster/poster.pdf poster/poster.html`
