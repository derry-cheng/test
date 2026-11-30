#!/usr/bin/env python3
"""Export the supplied editable PowerPoint masters without proprietary SDKs."""
from pathlib import Path
import tempfile,subprocess,shutil
F=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    for stem in ("fig0_framework","fig_method_detail"):
        subprocess.run(["soffice",f"-env:UserInstallation={str((d/'profile').as_uri())}","--headless","--convert-to","pdf","--outdir",str(d),str(F/(stem+".pptx"))],check=True)
        shutil.copy2(d/(stem+".pdf"),F/(stem+".pdf"))
        subprocess.run(["pdftoppm","-singlefile","-scale-to","2400" if stem=="fig0_framework" else "1400","-png",str(F/(stem+".pdf")),str(F/stem)],check=True)
