# ARIbrain Standalone Build Instructions

## Overview

ARIbrain ships as a standalone app built with PyInstaller: Python, every
dependency, the compiled Cython extensions, and the data files (templates,
atlases, logos) are bundled so end users never install Python.

One spec file, [aribrain.spec](../aribrain.spec), covers all platforms.
PyInstaller cannot cross-compile, so each platform's app is built *on*
that platform. GitHub Actions does this for you: one workflow builds all
four on GitHub's runners and attaches them to a GitHub Release. Building
locally is only for debugging the build itself.

| Platform | Built on | Release file |
|---|---|---|
| macOS, Apple Silicon (M1 and newer) | `macos-15` | `ARIbrain-macOS-AppleSilicon.zip` |
| macOS, Intel | `macos-15-intel` | `ARIbrain-macOS-Intel.zip` |
| Windows 10/11, 64-bit | `windows-latest` | `ARIbrain-Windows.zip` |
| Linux, 64-bit (Ubuntu 22.04 or newer) | `ubuntu-22.04` | `ARIbrain-Linux.tar.gz` |

For day-to-day development setup see [DEVELOPMENT.md](DEVELOPMENT.md).

## Releasing

The workflow lives in
[.github/workflows/build-standalone.yml](../.github/workflows/build-standalone.yml).

1. Bump `version` in `pyproject.toml` **and** in `setup.py` (they are
   duplicated). The spec reads the installed package version for the
   macOS bundle metadata.
2. Commit, merge to `main`.
3. Tag the merge commit on `main` and push the tag:
   ```bash
   git switch main && git pull
   git tag v0.2.0
   git push origin v0.2.0
   ```
4. GitHub builds the four apps in parallel (roughly 20–30 minutes; watch
   it under **Actions**). When all four succeed, it creates a **draft**
   release for the tag with the four files attached and auto-generated
   release notes. If any platform fails, no release is created.
5. Open the draft under **Releases**, download each file and try it
   (at least the platforms you have access to).
6. Press **Publish release**. Only now do the website download links
   serve the new version.

A pull request that changes the build (spec, `setup.py`, `pyproject.toml`,
the C++ core or the workflow) runs the same four builds automatically, so
it is tested on every platform before merging. The files appear as
artifacts at the bottom of the run page; no release is made.

To build without releasing (to test a branch), open **Actions → Build
standalone apps → Run workflow** and pick the branch. The four files
appear as artifacts at the bottom of the run page instead of a release.

### Website download links

The download buttons on aribrain.eu link to the newest *published*
release. The file names do not contain the version, so these links never
change. **Do not rename the files**, or the buttons break:

```
https://github.com/AriBrain/ari-core/releases/latest/download/ARIbrain-macOS-AppleSilicon.zip
https://github.com/AriBrain/ari-core/releases/latest/download/ARIbrain-macOS-Intel.zip
https://github.com/AriBrain/ari-core/releases/latest/download/ARIbrain-Windows.zip
https://github.com/AriBrain/ari-core/releases/latest/download/ARIbrain-Linux.tar.gz
```

A specific version is `releases/download/v0.2.0/<file>` instead of
`releases/latest/download/<file>`. Drafts are never "latest", so testing
a draft cannot break the website.

### What the workflow does per platform

- Installs Python 3.10.11 on every platform. It is the last 3.10 release
  with installers for Windows and Apple Silicon, and the oldest one the
  `requires-python` pin accepts.
- `pip install -e ".[build]"`, which compiles the Cython extensions with
  `-O2` (see *Compiler flags* below) and installs PyInstaller, then checks
  that both extensions import.
- On macOS, `MACOSX_DEPLOYMENT_TARGET=11.0` is set for the whole job so
  the extensions and the bootloader run on macOS 11 and newer. Without it
  they inherit the build machine's SDK minimum, which is how an earlier
  local build ended up requiring macOS 15.5.
- On Linux, installs the system OpenGL/xcb libraries that Qt and VTK need
  so PyInstaller's import analysis can load them.
- `pyinstaller aribrain.spec --clean --noconfirm`.
- Packages the result: `ditto` on macOS (see below), `7z` on Windows,
  `tar` on Linux.

### Why macOS zips must be made with `ditto`

Use `ditto`, never `zip -r`. The bundle contains symlinks (for example
inside the Qt frameworks), and `zip -r` stores them as copies of the files
they point to. That breaks the app's code signature: after unzipping,
`codesign --verify --deep --strict` reports "a sealed resource is missing
or invalid", and macOS tells users that the downloaded app "is damaged and
can't be opened". `ditto` keeps the symlinks, so the signature stays
valid. The workflow unzips its own zip and runs that check before
uploading.

To check a zip by hand:

```bash
mkdir /tmp/zipcheck && ditto -x -k ARIbrain-macOS-AppleSilicon.zip /tmp/zipcheck
codesign --verify --deep --strict /tmp/zipcheck/ARIbrain.app && echo OK
```

## Code signing and notarization (macOS)

Without signing, macOS shows "ARIbrain is damaged" or "cannot be opened
because the developer cannot be verified" on first launch of a downloaded
copy. Users get past it with **System Settings → Privacy & Security →
Open Anyway** (or right-click → Open on older versions). This is
documented in the user guide.

To make that go away the app must be signed with a Developer ID
certificate and notarized by Apple. That needs a paid Apple Developer
account. Once you have one, add these repository secrets
(**Settings → Secrets and variables → Actions**) and the workflow signs
and notarizes automatically. When they are absent the signing steps are
skipped and the app is ad-hoc signed.

| Secret | Value |
|---|---|
| `MACOS_CERT_P12` | The *Developer ID Application* certificate + private key exported from Keychain Access as `.p12`, then base64-encoded: `base64 -i cert.p12 \| pbcopy` |
| `MACOS_CERT_PASSWORD` | The password you set when exporting the `.p12` |
| `MACOS_SIGNING_IDENTITY` | The certificate's common name, e.g. `Developer ID Application: Jane Doe (ABCDE12345)` |
| `APPLE_ID` | The Apple ID email of the developer account |
| `APPLE_TEAM_ID` | The 10-character team ID |
| `APPLE_APP_PASSWORD` | An app-specific password generated at appleid.apple.com (not the account password) |

Mechanics: the workflow imports the certificate into a temporary keychain
and exports `ARIBRAIN_CODESIGN_IDENTITY`. The spec picks that up and tells
PyInstaller to sign every binary with the hardened runtime and
[packaging/entitlements.plist](../packaging/entitlements.plist). After the
build, `notarytool` submits the app, waits for Apple's verdict, and
`stapler` attaches the ticket so the app opens offline.

Windows has an equivalent (an Authenticode certificate removes the
SmartScreen "unrecognized app" warning). It is not wired up; users click
**More info → Run anyway** once.

## Compiler flags

`setup.py` compiles the C++ core with `-O2` by default (MSVC: `/O2`).
Set `ARIBRAIN_DEBUG=1` to get the unoptimized, debug-symbol build for
stepping through the Cython/C++ code:

```bash
ARIBRAIN_DEBUG=1 .venv/bin/pip install -e .
```

Release builds on CI never set it. If you built your dev venv with the
flag, performance you see locally is not what users see.

## Building locally

Useful when the build itself is broken and you want fast iteration.
You only get an app for the machine you are on. Do not publish a local
build: releases come from the workflow so every file matches a tag.

### macOS

```bash
export MACOSX_DEPLOYMENT_TARGET=11.0     # before the Cython compile
rm -f ari_application/cpp_extensions/cython_modules/*.so   # force a recompile with the target
.venv/bin/pip install -e ".[build]"
rm -rf build dist
.venv/bin/pyinstaller aribrain.spec --clean --noconfirm
dist/ARIbrain.app/Contents/MacOS/ARIbrain   # run from a terminal to see tracebacks
```

Check what you built with `file dist/ARIbrain.app/Contents/MacOS/ARIbrain`
(arm64 vs x86_64) and
`otool -l ari_application/cpp_extensions/cython_modules/hommel*.so | grep -A2 LC_BUILD_VERSION`
(`minos` should read `11.0`).

### Windows

Needs Visual Studio Build Tools with the *Desktop development with C++*
workload (the same requirement as `install.ps1`).

```powershell
py -3.10 -m venv .venv
.venv\Scripts\pip install -e ".[build]"
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
.venv\Scripts\pyinstaller aribrain.spec --clean --noconfirm
dist\ARIbrain\ARIbrain.exe
```

The Windows icon is `ari_application/public/logo.ico`, generated from
`logo.jpg` with Pillow. Regenerate it if the logo changes.

### Linux

Build on the oldest distribution you want to support: PyInstaller bundles
Python and the wheels but not glibc, so an app built on Ubuntu 24.04 will
not start on 22.04. CI uses Ubuntu 22.04.

```bash
sudo apt-get install -y g++ libgl1 libegl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-xinerama0
python3.10 -m venv .venv
.venv/bin/pip install -e ".[build]"
rm -rf build dist
.venv/bin/pyinstaller aribrain.spec --clean --noconfirm
dist/ARIbrain/ARIbrain
```

End users on Linux need the same OpenGL/xcb runtime libraries installed
(they are present on any desktop install).

## Testing a build

Always run the binary from a terminal first so tracebacks are visible,
then launch it the way a user would (double-click in Finder/Explorer).
The two differ: Finder gives the process no shell environment and
`cwd=/`, which has exposed path bugs before (see
[reports/BUG_REPORT_standalone_finder_launch.md](reports/BUG_REPORT_standalone_finder_launch.md)).
There is no automated smoke test of the built app yet.

## Troubleshooting

### `No compiled Cython extensions found`
The spec refuses to build without the `.so`/`.pyd` files. Run
`pip install -e ".[build]"` in the same venv that runs PyInstaller.

### Missing imports at runtime
Add the module name to `hidden_imports` in
[aribrain.spec](../aribrain.spec) and rebuild.

### Missing resources
Add the source path to `datas` in the spec and rebuild. At runtime the
app resolves resource paths via `get_package_dir()` in
[ari_application/__init__.py](../ari_application/__init__.py), which
returns `sys._MEIPASS/ari_application` inside a frozen bundle. Any new
code that locates a bundled file must go through that helper, never
`os.path.dirname(__file__)`.

### macOS: "damaged and can't be opened" even after Open Anyway
The zip was made with `zip -r`. Remake it with `ditto` as above.

### macOS: app opens but a `.so` fails to load on another Mac
The extension was compiled without `MACOSX_DEPLOYMENT_TARGET`. Check
`minos` as shown above and recompile.

### Windows: `ARIbrain.exe` closes immediately
Run it from a `cmd` window to see the traceback. The usual cause is a
missing hidden import.
