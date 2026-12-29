"""Build the pinned, dependency-free Rust runtime into platform wheels."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from setuptools import Distribution, setup
from setuptools.command.build_py import build_py
from wheel.bdist_wheel import bdist_wheel


class NativeDistribution(Distribution):
    def has_ext_modules(self):
        return True


class BuildNative(build_py):
    def run(self):
        super().run()
        cargo = os.environ.get("TGSTUDY_CARGO") or shutil.which("cargo")
        if not cargo:
            raise RuntimeError(
                "Building Telegram Study Logger requires current stable Rust and a C linker. "
                "Arch: sudo pacman -S rust base-devel. Windows/macOS: see README."
            )
        root = Path(__file__).parent.resolve()
        subprocess.run(
            [
                cargo,
                "build",
                "--release",
                "--locked",
                "--offline",
                "--manifest-path",
                str(root / "native/Cargo.toml"),
            ],
            check=True,
        )
        name = (
            "tgstudy_asr.dll"
            if sys.platform == "win32"
            else "libtgstudy_asr.dylib"
            if sys.platform == "darwin"
            else "libtgstudy_asr.so"
        )
        output = Path(self.build_lib) / "tgstudy/_native"
        output.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / "native/target/release" / name, output / name)
        # Attribution accompanies installed wheels as well as source archives.
        shutil.copy2(root / "native/vendor/tinyasr/LICENSE", output / "TinyASR-LICENSE")
        shutil.copy2(root / "native/vendor/ORIGIN.md", output / "TinyASR-ORIGIN.md")


class NativeWheel(bdist_wheel):
    def get_tag(self):
        _, _, platform = super().get_tag()
        # ctypes uses the stable C interface, not the CPython extension ABI.
        return "py3", "none", platform


setup(
    distclass=NativeDistribution,
    cmdclass={"build_py": BuildNative, "bdist_wheel": NativeWheel},
)
