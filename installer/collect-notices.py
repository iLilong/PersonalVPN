from pathlib import Path
import shutil,sys,importlib.metadata
out=Path("build-notices"); out.mkdir(exist_ok=True)
base=Path(sys.base_prefix)
for file in (base/"LICENSE.txt", base/"LICENSE",base/"README.txt"):
    if file.is_file():
        shutil.copyfile(file,out/("Python-"+file.name))
for root in (base/"tcl",):
    if root.is_dir():
        for n,file in enumerate(sorted(root.rglob("*license*"))):
            if file.is_file(): shutil.copyfile(file,out/(f"TclTk-{n}-"+file.name))
dist=importlib.metadata.distribution("pyinstaller")
for n,file in enumerate(dist.files or []):
    if "license" in Path(file).name.lower() or "copying" in Path(file).name.lower():
        full=dist.locate_file(file)
        if full.is_file(): shutil.copyfile(full,out/(f"PyInstaller-{n}-"+Path(file).name))
if not list(out.iterdir()):
    raise RuntimeError("No license notices collected")
