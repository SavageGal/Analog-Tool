"""Build dist/Analog-Design-Tool-Setup.exe. Works on Linux and Windows.

Needs NSIS (makensis) and `pip install py7zr zstandard`. Downloads the
official Windows builds of Python and ngspice, checks them, and packs them with the app.
"""

import hashlib
import io
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import py7zr
import zstandard

VERSION = "0.19.0"
PYTHON = ("https://api.nuget.org/v3-flatcontainer/python/3.13.17/python.3.13.17.nupkg",
          "dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5")
NGSPICE = ("https://downloads.sourceforge.net/project/ngspice/ng-spice-rework/47/ngspice-47_64.7z",
           "59225971bd68cdd1199443649aa4615a9e6d684933f205ab49006a3942518f5a")
# ngspice comes with Microsoft's build of LLVM's OpenMP library, which Microsoft
# says isn't redistributable. This is the same library under LLVM's open license.
# https://learn.microsoft.com/cpp/build/reference/openmp-enable-openmp-2-0-support
OPENMP = ("https://conda.anaconda.org/conda-forge/win-64/llvm-openmp-23.1.7-ha52be66_0.conda",
          "1061b2e62b871b6b4849ec434ebd0f51381a399bf74ee83af57cefd4acd947a5")

ROOT = Path(__file__).resolve().parent.parent
APP_FILES = ["app.py", "amplifier.py", "sizing.py", "diffpair.py", "opamp.py", "filter.py", "cascade.py", "mirror.py", "folded.py", "reference.py",
             "corners.py", "mismatch.py", "noise.py", "designs.py", "charts.py", "change.py", "tolerance.py",
             "make_table.py", "ui.html", "README.md",
             "LICENSE", "THIRD-PARTY-NOTICES.txt", "models", "docs"]
# Parts of Python the app never uses
PYTHON_SKIP = {"site-packages", "ensurepip", "idlelib", "tkinter", "turtledemo", "test",
               "lib2to3", "__pycache__"}


def download(source, folder):
    url, expected = source
    path = folder / url.rsplit("/", 1)[1]
    request = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
    with urllib.request.urlopen(request) as response:
        path.write_bytes(response.read())
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        raise SystemExit(f"{path.name} is not the expected file: sha256 {actual}")
    return path


def unpack_conda(path):
    """Return {name: contents} for a .conda package (a zip of .tar.zst files)."""
    files = {}
    with zipfile.ZipFile(path) as package:
        for part in package.namelist():
            if part.endswith(".tar.zst"):
                stream = zstandard.ZstdDecompressor().stream_reader(package.read(part))
                with tarfile.open(fileobj=io.BytesIO(stream.read())) as archive:
                    for member in archive:
                        if member.isfile():
                            files[member.name] = archive.extractfile(member).read()
    return files


def main():
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        app = temp / "app"

        with zipfile.ZipFile(download(PYTHON, temp)) as archive:
            for name in archive.namelist():
                parts = Path(name).parts
                if (parts[0] == "tools" and not PYTHON_SKIP & set(parts)
                        and parts[1] not in ("include", "libs", "Scripts")):
                    target = app / "python" / Path(*parts[1:])
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(name))

        with py7zr.SevenZipFile(download(NGSPICE, temp)) as archive:
            archive.extractall(temp / "ngspice")
        spice = temp / "ngspice" / "Spice64"
        shutil.copytree(spice / "bin", app / "Spice64/bin",
                        ignore=shutil.ignore_patterns("ngspice.exe", "libomp140*"))
        (app / "Spice64/docs").mkdir()
        shutil.copy(spice / "docs/COPYING", app / "Spice64/docs")

        openmp = unpack_conda(download(OPENMP, temp))
        (app / "Spice64/bin/libomp140.x86_64.dll").write_bytes(
            openmp["Library/bin/libomp.dll"])
        (app / "Spice64/docs/LICENSE-LLVM-OPENMP.txt").write_bytes(
            openmp["info/licenses/openmp/LICENSE.TXT"])
        shutil.copy(app / "python/vcruntime140.dll", app / "Spice64/bin")

        for name in APP_FILES:
            source = ROOT / name
            if source.is_dir():
                shutil.copytree(source, app / name)
            else:
                shutil.copy(source, app / name)
        shutil.copy(ROOT / "packaging/app.ico", app)

        subprocess.run(["makensis", "-V2", "-INPUTCHARSET", "UTF8", f"-DVERSION={VERSION}",
                        f"-DAPP={app}", f"-DOUT={dist / 'Analog-Design-Tool-Setup.exe'}",
                        str(ROOT / "packaging/installer.nsi")], check=True)


if __name__ == "__main__":
    main()
