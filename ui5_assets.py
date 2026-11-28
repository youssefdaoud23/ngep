"""Static, version-pinned compatibility preview assets. Never serves app data."""
import re
from pathlib import Path
VERSION="1.148.10"
PREFIX="/ui5/"+VERSION+"/resources/"
TYPES={".js":"text/javascript; charset=utf-8",".json":"application/json; charset=utf-8",".css":"text/css; charset=utf-8",".xml":"application/xml; charset=utf-8",".properties":"text/plain; charset=utf-8",".svg":"image/svg+xml",".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg",".gif":"image/gif",".woff":"font/woff",".woff2":"font/woff2",".ttf":"font/ttf",".otf":"font/otf",".less":"text/plain; charset=utf-8",".txt":"text/plain; charset=utf-8",".map":"application/json; charset=utf-8"}
FRAME_POLICY="default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; font-src 'self' data:; object-src 'none'; base-uri 'none'; frame-src 'none'; frame-ancestors 'self'; form-action 'none'; sandbox allow-scripts"
ASSET_POLICY="default-src 'none'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; sandbox"
def resource(web,path):
    if not path.startswith(PREFIX):return None
    relative=path[len(PREFIX):]
    if not re.fullmatch(r"[A-Za-z0-9_@.+~/-]{1,400}",relative) or any(p in ("",".","..") for p in relative.split("/")):return None
    root=(Path(web)/"ui5-runtime"/"resources").resolve()
    file=(root/relative).resolve()
    if not file.is_relative_to(root) or not file.is_file() or file.stat().st_size>24*1024*1024:return None
    mime=TYPES.get(file.suffix.lower())
    if file.name in (".library",".theming"):mime="application/xml; charset=utf-8"
    if not mime:return None
    return file,mime
def available(web):return (Path(web)/"ui5-runtime"/"resources"/"sap-ui-core.js").is_file()
