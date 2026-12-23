# py-cuff

[繁體中文](README.md) · English

Run `py-cuff` in a Windows project folder to see which Python the project uses. Run a script with `py-cuff run` to use that interpreter even when your shell points somewhere else.

```powershell
PS D:\work\caption> py-cuff
D:\work\caption\.venv\Scripts\python.exe

PS D:\work\caption> py-cuff run -m pytest
```

## Install

You'll need Windows and Python 3.9 or later. Keep this checkout where you want it to live. Double-click [Install.cmd](Install.cmd) or run `python -E -s install.py` from the checkout, then open a new terminal.

The installer adds `%LOCALAPPDATA%\Programs\py-cuff\bin` to your user PATH. The launchers there use the Python you installed with and load the code from this checkout. Before moving the checkout, run `py-cuff uninstall` and reinstall at the new location. Uninstalling leaves your environments and snapshots in place.

Start with `py-cuff gui`. The local web app scans fixed drives on first launch, starting with E: if present. Use **Scan** to search a particular folder. If you prefer a terminal, run `py-cuff tui` and press **9** to scan. Switch languages in the top right of the GUI or press **L** in the terminal menu.

## Installing GPU PyTorch

On Windows x64, run `py-cuff upgrade` to see versions and destinations without installing anything. To install the release and use it for new projects, run both commands below.

```powershell
py-cuff upgrade --apply --default
py-cuff upgrade --check
```

This release pins Python 3.15.3, PyTorch 2.16.0+cu135 and CUDA Toolkit 13.5.1 in [runtime_upgrade.py](runtime_upgrade.py). Running the same release later uses the same versions. You'll need uv, a working NVIDIA driver and at least 12 GiB of free space. The download is several GB. Files go under `%LOCALAPPDATA%\py-cuff`. The same actions are available under **CUDA** in the GUI or **U** in the TUI.

PyTorch requires the 13.5.0 CUDA runtime. The 13.5.1 compiler toolkit lives in a separate directory. The check runs matrix multiplication, backpropagation and convolution on the GPU. It also checks package dependencies, CUDA headers and the nvcc version. Building custom CUDA extensions requires a compatible C++ compiler.

Omit `--default` to install alongside other environments without changing the default for new projects. Existing links, system Python, CUDA_PATH and the display driver stay in place. Use `py-cuff run` to get the runtime's search paths.

### Check for updates

Run `py-cuff updates` for a fresh check or `py-cuff updates --cached` to read the last result offline. Open **CUDA** in the GUI or press **V** in the TUI. While in use, these interfaces check at most once every 24 hours automatically. No scheduled task runs after exit. Use `py-cuff updates --auto off` to disable checks and `--auto on` to enable them again.

The table compares the managed GPU environment with Python.org, PyPI and the official PyTorch wheel index. A new PyTorch release can precede its Windows wheel for your Python and CUDA combination, so they have separate rows. Checks send no project paths or package inventories and install nothing. Use `py-cuff upgrade --check` for local GPU tests and `py-cuff updates` for new releases.

## Keep the inventory and permanently remove an old environment

If you have retired a project or plan to rebuild its environment later, pass the full environment paths. Never pass the project root. The first command previews the targets. Only the second removes them.

```powershell
py-cuff purge "D:\work\caption\.venv" "D:\miniconda3\envs\old-model"
py-cuff purge --apply "D:\work\caption\.venv" "D:\miniconda3\envs\old-model"
```

**This bypasses the Recycle Bin and does not require a replacement environment.** Everything in each target directory goes, including any datasets, scripts or weights you put there yourself. Move those out first and close processes using the environments. Use absolute paths to indexed project folders named `.venv` or `venv`, or named Conda environments under `envs`. Scan first if necessary. Wildcards, system Python, base, the current shared environment and the managed GPU environment are excluded.

py-cuff saves each inventory under **Snapshots** and writes a combined `purge-*.json` file. Removal starts only after all records pass a read-back check. After each successful removal the tool updates the `removed` list and drops links to the old interpreter. If a later step fails, earlier removals are permanent. Save the JSON printed by the command somewhere safe. It includes local paths, Python and package versions, available CUDA and source metadata, and Conda build IDs. It contains no package files. Programs pointing to the old paths may stop working.

## Can I get rid of a second copy of PyTorch?

First check whether the two projects can run in the same environment. Two installations can both report PyTorch 2.8.0 even if one is a CPU build and the other uses CUDA.

```powershell
py-cuff clean
```

This command only previews cleanup. It lists old virtual environments, reasons to keep them and possible replacements. It uses the local index, so scan new project folders first. Add `--json` for machine-readable results. This workflow is for projects you still use, separate from permanent removal above.

Suppose you want to keep `D:\envs\vision` and retire `D:\work\caption\.venv`.

1. Open the old caption environment in **Workspace**. Choose **Find reusable environments** → **Compare**. Review Python, the PyTorch backend and the package changes. **Reuse** saves an inventory and changes the project link. The old folder stays put.
2. From the caption folder, run the checks below. The first command should print `D:\envs\vision\Scripts\python.exe`.
3. Try a real workload. For inference, use the same weights and input and check the device, output and GPU memory use. Update IDE settings, scheduled tasks and batch files that still point to the old interpreter.
4. Close programs using the old folder and back up anything you saved there. Open **Duplicates** → **Cleanup preview** → **Review**. Check both paths. Type the full path of the folder you intend to retire. In the TUI, press **D** for the preview, then **1**, choose the old environment and press **9**.

```powershell
cd D:\work\caption
py-cuff
py-cuff run -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available())"
py-cuff run -m pytest
```

If you already know which environment to use, you can replace step 1 with `py-cuff use "D:\envs\vision"` from the project folder. A unique name or ID from `py-cuff list` works too. The link applies to programs launched through py-cuff. Typing `python` still uses your shell's search path.

**Retiring an environment moves the entire folder to the Recycle Bin.** Only project folders named `.venv` or `venv` qualify. When reusing another venv, the installed versions must match except for pip, wheel and setuptools. The designated shared environment can use different versions that meet the project's requirements. Remaining links to the old environment, direct-source packages, different Python major/minor versions or incompatible PyTorch backends block retirement.

Before moving the folder, py-cuff saves a snapshot and reads it back. Download the JSON from **Snapshots** to see the original path, Python version, package names, versions, sources and available CUDA metadata. The snapshot contains no wheels, model weights or project files. Restoring a link requires the original environment to exist. Files in the Recycle Bin may still take up disk space.

### Reading the disk figures

**Duplicates** groups packages by name and version. Select a group and choose **Verify contents** to compare candidate files using SHA-256. Files already shared through hard links are excluded from independent copies. Verified bytes measure identical content. The space you get back depends on which environment you retire, the cache and how the filesystem stores the files.

## Starting a project

`py-cuff` first checks the saved project link, then looks for a single local virtual environment. If neither exists, it checks the shared environment. Use `py-cuff use` to resolve an ambiguous choice or a broken link.

If there's no shared environment yet, the first run in an empty folder creates a starter environment offline. Later empty projects use the same starter. A package change affects every project linked to it. For a diagnostic check without creating an environment, run `py-cuff doctor`.

| Command | What it does |
| --- | --- |
| `py-cuff doctor` | Check the project interpreter, PATH order, pip, nvcc and environment variables |
| `py-cuff list --json` | List known Python installations and venv, uv and Conda environments |
| `py-cuff --project "D:\work\caption"` | Resolve a project from another directory |
| `py-cuff run train.py --epochs 2` | Pass arguments to the project's Python and return its exit code |
| `py-cuff gui` / `py-cuff tui` | Manage packages, find config files, compare snapshots and select a CUDA Toolkit |

## Building a shared environment

In **Shared environment**, select the sources, interpreter and PyTorch backend. Review the proposed packages. uv prefers the newest compatible wheels within the constraints py-cuff can read. Check private package names, direct URLs, native Conda libraries and custom CUDA extensions separately. Pin a version with `numpy==1.26.4` or drop a direct requirement with `-numpy`. Another dependency may still pull it in.

A build downloads packages and temporarily needs more space. Keep the uv cache and the environment on the same volume for hard links to work. Once the build passes its checks it becomes the default for new projects. Existing projects keep their links. The **CUDA** page lists the system Toolkit and PyTorch's CUDA build separately.

## Local files and tests

The index, links and snapshots live in `.py-cuff/` under the checkout. Older installations keep using `.pydeck/`. Git ignores both directories. Back up the one you use, including any shared environments inside it. Avoid editing the same environment from two interfaces at once.

Browsing uses the Python standard library. Shared builds require uv. Moving a folder to the Recycle Bin requires Send2Trash. Dependency checks use packaging and tomllib or tomli, with fallbacks to compatible modules bundled with pip. Conda and NVIDIA features use the local conda.exe and nvidia-smi.

Run `python -E -s -m unittest -v` from the checkout. Tests use temporary folders and a simulated Recycle Bin. With uv installed, the suite also builds offline from local test wheels. See the [design notes in Chinese](RESEARCH.md) for implementation details.
