"""Render a .docx to PDF with LibreOffice after refreshing its indexes (used by build_docx.py).

    python3 scripts/lo_render.py in.docx out.pdf
Needs LibreOffice with its Python UNO bridge. Only the page layout is used; the .docx is not modified.
"""
import subprocess, time, sys, os, uno
from com.sun.star.beans import PropertyValue
src, out_pdf = map(os.path.abspath, sys.argv[1:3])
out_docx = "-"
profile = "file:///tmp/cryosand_lo_profile"
env = dict(os.environ, SAL_USE_VCLPLUGIN="svp")
proc = subprocess.Popen(["soffice", "--headless", "--norestore", "--nologo",
    "-env:UserInstallation=" + profile, "--accept=pipe,name=csupd;urp;"], env=env)
ctx = None
local = uno.getComponentContext()
resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
for _ in range(60):
    try:
        ctx = resolver.resolve("uno:pipe,name=csupd;urp;StarOffice.ComponentContext"); break
    except Exception:
        time.sleep(1)
smgr = ctx.ServiceManager
desktop = smgr.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
def P(n, v):
    p = PropertyValue(); p.Name = n; p.Value = v; return p
doc = desktop.loadComponentFromURL(uno.systemPathToFileUrl(src), "_blank", 0, (P("Hidden", True),))
for _ in range(2):
    idx = doc.getDocumentIndexes()
    for i in range(idx.getCount()):
        idx.getByIndex(i).update()
    doc.getTextFields().refresh()
    doc.refresh()
if out_docx != "-":
    doc.storeToURL(uno.systemPathToFileUrl(out_docx), (P("FilterName", "MS Word 2007 XML"),))
doc.storeToURL(uno.systemPathToFileUrl(out_pdf), (P("FilterName", "writer_pdf_Export"),))
print("indexes:", doc.getDocumentIndexes().getCount())
doc.close(True)
try: desktop.terminate()
except Exception: pass
proc.wait(timeout=30)
