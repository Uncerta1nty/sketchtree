"""Turn the canvas artboard (Main.dc.html) into a plain HTML page that opens and prints anywhere."""
import re
import sys

src, out, accent = sys.argv[1], sys.argv[2], (sys.argv[3] if len(sys.argv) > 3 else "#1757ac")
s = open(src, encoding="utf-8").read()
s = s.replace('<script src="./support.js"></script>\n', "")
s = re.sub(r'<script type="text/x-dc".*?</script>\n', "", s, flags=re.S)
for tag in ("<x-dc>", "</x-dc>", "<helmet>", "</helmet>"):
    s = s.replace(tag + "\n", "").replace(tag, "")
s = s.replace("{{accent}}", accent)
s = s.replace(
    "body{margin:0}",
    "@page{size:48in 36in;margin:0}\n"
    "html,body{margin:0;background:#fbfaf7;-webkit-print-color-adjust:exact;print-color-adjust:exact}",
)
assert "{{" not in s and "x-dc" not in s, "template leftovers"
open(out, "w", encoding="utf-8").write(s)
print("wrote", out, len(s))
