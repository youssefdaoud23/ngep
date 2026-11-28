"""Fetch a pinned official OpenUI5 mobile runtime for a local Docker build."""
import hashlib,os,shutil,stat,sys,tempfile,urllib.request,zipfile
from pathlib import Path,PurePosixPath
VERSION="1.148.10"
SIZE=49583718
SHA256="0a53a9a0026d7c78efe346d18d1c31cb5a997d66ff2b263127ace015022b992b"
URL="https://github.com/UI5/openui5/releases/download/"+VERSION+"/openui5-runtime-mobile-"+VERSION+".zip"
def build(dest):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        archive=Path(tmp)/"runtime.zip";digest=hashlib.sha256();n=0
        with urllib.request.urlopen(URL,timeout=45) as source,archive.open("wb") as out:
            while chunk:=source.read(1024*1024):
                n+=len(chunk)
                if n>SIZE:raise ValueError("Unexpected OpenUI5 archive size")
                digest.update(chunk);out.write(chunk)
        if n!=SIZE or digest.hexdigest()!=SHA256:raise ValueError("OpenUI5 archive checksum mismatch")
        with zipfile.ZipFile(archive) as z:
            entries=z.infolist()
            if len(entries)>30000 or sum(x.file_size for x in entries)>700*1024*1024:raise ValueError("Unexpected OpenUI5 archive limits")
            core=[i.filename for i in entries if i.filename=="resources/sap-ui-core.js" or i.filename.endswith("/resources/sap-ui-core.js")]
            if len(core)!=1:raise ValueError("OpenUI5 resource root not found")
            prefix=core[0][:-len("sap-ui-core.js")]
            root_prefix=prefix[:-len("resources/")]
            seen=set()
            for item in entries:
                p=PurePosixPath(item.filename)
                if p.is_absolute() or ".." in p.parts or "\\" in item.filename or stat.S_ISLNK(item.external_attr>>16):raise ValueError("Unsafe OpenUI5 archive entry")
                if item.is_dir():continue
                if item.filename.startswith(prefix):
                    relative=PurePosixPath("resources")/item.filename[len(prefix):]
                elif item.filename.startswith(root_prefix) and len(PurePosixPath(item.filename[len(root_prefix):]).parts)==1 and item.filename[len(root_prefix):].lower().startswith(("license","notice","thirdparty","third-party")):
                    relative=PurePosixPath(item.filename[len(root_prefix):])
                else:continue
                if relative in seen:raise ValueError("Duplicate archive path")
                seen.add(relative);target=dest.joinpath(*relative.parts);target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(item) as src,target.open("xb") as out:shutil.copyfileobj(src,out)
            if not (dest/"resources/sap-ui-core.js").is_file():raise ValueError("Missing OpenUI5 core")
        (dest/"NGEP-OPENUI5-SOURCE.txt").write_text("OpenUI5 "+VERSION+"\n"+URL+"\nSHA-256 "+SHA256+"\nApache-2.0; preserve bundled third-party notices.\n")
if __name__=="__main__":build(sys.argv[1])
