"""Build a self-contained copy of the public rules-only application for local use."""
from pathlib import Path
import re

root=Path(__file__).resolve().parents[1]
web=root/"三引擎"/"static"
output=root/"docs"/"one-thing"/"index.html"
output.parent.mkdir(exist_ok=True)
html=(web/"index.html").read_text(encoding="utf8")
css=(web/"web/paper.css").read_text(encoding="utf8")
html=html.replace('<link rel="stylesheet" href="/web/paper.css">','<style>\n'+css+'</style>')
parts=["'use strict';\nconst oneModules=Object.create(null);"]
for name in ("catalog","guard","ui","diary","pages","more","recognize","speech","app"):
    js=(web/"web"/(name+".js")).read_text(encoding="utf8")
    js=re.sub(r"^import (\{[^}]+\}) from '\./(\w+)\.js'\s*$",
              r"const \1=oneModules.\2;", js, flags=re.M)
    exported=re.findall(r"^export (?:const|(?:async )?function) ([\w$]+)",js,re.M)
    if name=="ui":
        exported.append("names")
    js=re.sub(r"^export ","",js,flags=re.M)
    assert not re.search(r"^(?:import|export) |</script",js,flags=re.M|re.I)
    parts.append("oneModules."+name+"=(()=>{\n"+js+"\nreturn {"+",".join(exported)+"}\n})();")
html=html.replace('<script type="module" src="/web/app.js"></script>',"<script>\n"+"\n".join(parts)+"\n</script>")
assert '<script src=' not in html and 'fetch(' not in html and '/api/' not in html
output.write_text(html,encoding="utf8",newline="\n")
print(output)
