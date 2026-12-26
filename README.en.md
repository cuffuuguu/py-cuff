# py-cuff

[繁體中文](README.md) · English

> **Vibe coding needs a janitor.**

Ask your coding agent to run `py-cuff` first. It backs up the project's Python environment before installing dependencies, tracks package changes and lets you roll them back.

py-cuff manages Python environments on Windows and Linux. A second ML project can reuse the PyTorch and CUDA libraries you already have. Missing packages and conflicting versions stay local to the project.

**[Windows x64 installer](https://github.com/cuffuuguu/py-cuff/releases/latest/download/py-cuff-setup-x64.exe)** · **[Linux / WSL 2 installer](https://github.com/cuffuuguu/py-cuff/releases/latest/download/py-cuff-linux-source.tar.gz)** · [Release notes](https://github.com/cuffuuguu/py-cuff/releases/latest)

SHA-256 checksums · [Windows](https://github.com/cuffuuguu/py-cuff/releases/latest/download/SHA256SUMS.txt) · [Linux](https://github.com/cuffuuguu/py-cuff/releases/latest/download/py-cuff-linux-source.tar.gz.sha256)

Use the same interpreter from your terminal, editor and coding agent. The GUI and TUI find uv, venv and Conda environments across drives, compare Python, PyTorch and CUDA versions, and save package inventories before cleanup.

**0.2.2 adds Linux and WSL 2 support.** On Windows, upgrade from 0.2.0 or 0.2.1 with `py-cuff self-update`. On 0.1.0, download and run the installer above once.

```powershell
PS D:\work\caption> py-cuff
D:\work\caption\.venv\Scripts\python.exe

PS D:\work\caption> py-cuff run -m pytest
```

## Install

### Linux and WSL 2

Install Python 3.9 or later and the Linux version of [uv](https://docs.astral.sh/uv/getting-started/installation/). Download the Linux archive and checksum above. Run these commands in the download directory without sudo. Keep the extracted `py-cuff` directory in place.

```bash
sha256sum -c py-cuff-linux-source.tar.gz.sha256
tar -xzf py-cuff-linux-source.tar.gz
cd py-cuff
python3 install.py
export PATH="$HOME/.local/bin:$PATH"
py-cuff --version
py-cuff doctor
```

The installer creates launchers in `~/.local/bin`. It uses uv to install any missing tool dependencies into a private environment. If a new terminal cannot find py-cuff, put the export line in `~/.bashrc` or `~/.zshrc`. Run the installer again if you move the source folder. Run `py-cuff uninstall` to remove launchers while keeping environments and records.

Run `py-cuff` in your project and select `.venv/bin/python` in the editor. Keep separate Windows and Linux virtual environments. In WSL, use a separate checkout under `~/projects`. Scans start at your home directory. Add other mounts by entering their paths.

- Run `py-cuff tui` in a terminal or `py-cuff gui` on a desktop. On a server or in WSL use `py-cuff gui --no-browser` and open the local URL it prints. The optional directory picker requires Tk. You can also type paths directly.
- Settings, history and checkpoints default to `~/.local/state/py-cuff`. Tools and the managed GPU runtime use `~/.local/share/py-cuff`. Both honor XDG settings. System Python is read-only. Interpreter removal is limited to verified uv installations.
- The GPU plan targets Linux x86_64 or aarch64 with glibc 2.28 or later and a compatible NVIDIA driver. Preview with `py-cuff upgrade`. Installation requires `--apply` and uses separate Linux builds of PyTorch and CUDA.
- For an archive install, replace the source and run `python3 install.py` again to update. Git updates require a clean main branch from the official repository.

### Windows

1. On Windows 10 or 11 (x64), download and double-click `py-cuff-setup-x64.exe`. The GUI opens when installation finishes. To open it again, search for **py-cuff** in the Start menu.
2. Open a new terminal and run `py-cuff --version`. Restart your IDE if its terminal cannot find the command.

Setup adds `%LOCALAPPDATA%\Programs\py-cuff\bin` to your user PATH. The app includes its own Python and uv. You do not need to install Python separately. Your system Python, pip and CUDA_PATH stay in place. PyTorch and CUDA are optional downloads.

To uninstall, close py-cuff and remove it from **Settings → Apps** in Windows. Your snapshots and environments stay on disk. A starter environment created with the bundled Python may need the app reinstalled or a different interpreter.

Start with `py-cuff gui`. The local web app scans fixed drives on first launch, starting with E: if present. Use **Scan** to search a particular folder. If you prefer a terminal, run `py-cuff tui` and press **9** to scan. Switch languages in the top right of the GUI or press **L** in the terminal menu.

## Review an agent's changes and keep or undo them

Tell your agent to manage the project with py-cuff and run `py-cuff` at the project root first. It automatically backs up the project environment before installing dependencies. In a new project, the starting point is a lightweight `.venv` with access to shared packages.

```powershell
py-cuff
# Let the agent install dependencies and run tests
py-cuff diff
py-cuff history
```

Repeated calls to `py-cuff`, `py-cuff sync` and `py-cuff run` keep the original checkpoint, even after a failed install. Run `py-cuff commit` to keep the result and release the backup. This does not commit to Git. To undo the work, preview with `py-cuff rollback`, close processes using the environment, then run `py-cuff rollback --apply`. Either choice ends the session. The next run creates a fresh backup.

**Rollback replaces the entire project venv directory.** Keep models, outputs and source files outside it. Any files added inside after the checkpoint will disappear. Changes to project files such as `pyproject.toml`, `uv.lock` and requirements files are reported by name. Review their contents in Git. Unreverted requirements can reinstall packages on the next sync.

- **Scope** — Each project keeps one compressed backup of a single local, unprotected `.venv` or `venv`. Its size depends on the local files. It excludes the external shared directory. Offline restore checks the backup, environment identity and shared package versions. If shared versions change, review the diff before deciding whether to accept the current state with `py-cuff commit`.
- **Status** — `py-cuff --json` reports `checkpoint.state` as `created`, `reused` or `skipped`. Use `py-cuff diff --json` to inspect without starting a checkpoint. To label a session, optionally run `py-cuff begin --label Codex` before the first invocation.
- **After work** — Even without a checkpoint, py-cuff compares package versions around runs and syncs. Use `py-cuff history --all`, the GUI operation log or J in the TUI. The journal retains 500 events per project. Sandbox changes are reported separately and excluded from persistent diffs. Restoring files requires a prior checkpoint.
- **Attribution** — The session label comes from you. Changes detected between commands appear as `external`. The comparisons cannot identify the actor or see installs undone between observations. Size changes refer to logical file sizes, not physical disk usage. Keep the local `changes` directory private.

## Try a script in a disposable environment

For an existing uv project, try an extra dependency with `uv run --no-sync --with rich test.py`. To reuse the configured shared GPU environment from any folder, use Sandbox. It leaves the project's checkpoint untouched.

Run these commands in your project directory. Repeat `--with` before the script, `-m` or `-c`. Arguments after the script name go to the script.

```powershell
py-cuff sandbox run test.py
py-cuff sandbox run --with "rich>=13" --with httpx test.py --epochs 2
py-cuff sandbox run --with pytest -m pytest -q
py-cuff sandbox run -c "import torch; print(torch.__file__, torch.cuda.is_available())"
```

Sandbox creates a temporary uv venv with access to packages and GPU libraries from the default shared venv. With no shared environment it starts empty. It skips the project's own `.venv` and dependency sync. Use `--with` for extra packages or different versions. uv installs only the required wheels.

py-cuff cleans up the temporary environment on completion, script failure or install failure. The script's exit code reaches the caller. uv's download cache and files written by the script remain. To keep a dependency, declare it in your project and run `py-cuff`.

**Only run trusted code.** Sandbox isolates Python dependencies. Scripts retain your account's file and network access. Forced termination or open file handles may leave temporary files behind.

### Protecting shared environments

- The first `py-cuff run` in a new project prepares its own `.venv`. Ordinary project installs go there.
- When linked directly to a shared venv, `py-cuff run` uses a temporary environment for scripts and rejects direct package changes. Run `py-cuff venv` to create a local environment for lasting changes.
- The GUI and TUI block package changes to protected sources. Repeating the GPU upgrade verifies an existing protected runtime without reinstalling. Inspection, export and new shared builds remain available.
- OS permissions stay unchanged. Direct use of pip, uv or Python outside py-cuff can still change shared packages.

## Uninstalling a Python version

Scan your project drives first. In **Workspace**, filter by **Python**, open an installation and select **Check usage and uninstall**. In the TUI, press **P**. The CLI accepts an exact version, an installation ID or a full path to python.exe.

```powershell
py-cuff python list
py-cuff python usage 3.10.8
py-cuff python usage 3.10.8 --json
py-cuff python remove 3.10.8
```

The last command also shows dependencies before asking for the full python.exe path. Press Enter to cancel. Use the ID or path if multiple installations share a version. py-cuff follows interpreter references in pyvenv.cfg and checks project links. A .python-version pin is advisory. Known dependents, unresolved potential dependencies and protected interpreters block removal.

Supported installations include standard uv-managed CPython and uniquely registered 64-bit Python.org installations removable by WinGet. py-cuff saves a package inventory and uses the native uninstaller. Use the environment cleanup commands for Conda environments. Embedded interpreters are protected.

The check covers indexed locations, known projects and the active environment. It cannot find every script, IDE setting, scheduled task or unscanned folder. Close programs using the interpreter before removal.

## Installing GPU PyTorch

On Windows x64 or a supported Linux system, run `py-cuff upgrade` to see versions and destinations without installing anything. To install the release and use it for new projects, run both commands below.

```powershell
py-cuff upgrade --apply --default
py-cuff upgrade --check
```

This release pins Python 3.15.3, PyTorch 2.16.0+cu135 and CUDA Toolkit 13.5.1 in [runtime_upgrade.py](runtime_upgrade.py). Running the same release later uses the same versions. You'll need uv, a working NVIDIA driver and at least 12 GiB of free space. The download is several GB. Files go under `%LOCALAPPDATA%\py-cuff`. The same actions are available under **CUDA** in the GUI or **U** in the TUI.

PyTorch requires the 13.5.0 CUDA runtime. The 13.5.1 compiler toolkit lives in a separate directory. The check runs matrix multiplication, backpropagation and convolution on the GPU. It also checks package dependencies, CUDA headers and the nvcc version. Building custom CUDA extensions requires a compatible C++ compiler.

Omit `--default` to install alongside other environments without changing the default for new projects. Existing links, system Python, CUDA_PATH and the display driver stay in place. Use `py-cuff run` to get the runtime's search paths.

### Check for updates

Starting with v0.2.0, py-cuff checks its own stable GitHub Releases. Click **Update now** on the home page, press **V → U** in the TUI, or use the CLI.

```powershell
py-cuff self-update --check
py-cuff self-update
```

The first command checks only. The second applies the update. Close other py-cuff windows and finish package operations first. The installed app verifies both the GitHub SHA-256 digest and the checksum file, tests the staged version, then swaps the program files. The GUI restarts on the same local port. Settings, project links, inventories, snapshots and Python environments stay in place.

For v0.1.0, run the newer installer manually once. On a first install over a registered source launcher, the installer copies JSON records only if no installed state directory exists. Source checkouts update only by fast-forwarding a clean main branch from the official repository.

Run `py-cuff updates` for a fresh check or `py-cuff updates --cached` to read the last result offline. Open **CUDA** in the GUI or press **V** in the TUI. While in use, these interfaces check at most once every 24 hours automatically. No scheduled task runs after exit. Use `py-cuff updates --auto off` to disable checks and `--auto on` to enable them again.

The table compares the managed GPU environment with Python.org, PyPI and the official PyTorch wheel index. A new PyTorch release can precede its platform wheel for your Python and CUDA combination, so they have separate rows. Checks send no project paths or package inventories and install nothing. Use `py-cuff upgrade --check` for local GPU tests and `py-cuff updates` for new releases.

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

## Start a project with one command

Run `py-cuff` at the project root. If you selected a GPU environment with `py-cuff upgrade --apply --default`, the project can import that copy of PyTorch. Without a shared environment, py-cuff creates an empty starter offline. It does not download PyTorch or CUDA on first use.

```powershell
py-cuff
py-cuff run -c "import torch; print(torch.__file__, torch.cuda.is_available())"
py-cuff run train.py
```

Select `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on Linux in your editor. Ask your coding agent to run `py-cuff` first, then use `py-cuff run` for scripts. Use `py-cuff --json` to see the interpreter and project-local packages.

| Project state | What py-cuff does |
| --- | --- |
| New folder | Creates a lightweight uv `.venv` that imports local packages first, then shared packages. |
| Dependencies changed | Run `py-cuff` or `py-cuff sync` again. It installs missing wheels for ordinary requirements in `requirements.txt`, `requirements.in` and `pyproject.toml`. |
| Two projects need different versions | Installs the conflicting version in the project that needs it. The shared version stays in place. |
| Existing `uv.lock` | Syncs without changing the lock. If it is stale, review changes before running `uv lock`. |
| Existing independent environment or manual link | Returns the selected Python without taking over the environment or installing packages. |

### How sharing works with uv sync

A `.pth` file makes shared modules importable. Small project-local distribution records expose their versions and dependencies to uv. Each local `RECORD` lists only registration files, never the shared code. When versions and sources match, `uv sync --locked` can reuse those packages without copying their contents.

A lock that specifies a different version, CUDA build or source can still require a local install. Plain `uv sync` can create or update the lock and remove undeclared registrations. Run `py-cuff` again after changing requirements or updating shared packages. Keep the shared directory in place.

Automatic installs use wheels only. Incompatible Python versions, editable installs, direct source dependencies and complex configurations require separate handling. For strict isolation, create an independent environment with `uv venv` first. Use `py-cuff doctor` to inspect a project without installing anything.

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

## Running from source

Use Python 3.9 or later. Run `python -E -s launcher.py gui` or `python -E -s launcher.py tui`. To register a checkout on PATH, run `python -E -s install.py`. Run `py-cuff uninstall` before moving that checkout. See [Building for Windows](windows/README.md).

## Local files and tests

The Windows installer stores its index, links and snapshots in `%LOCALAPPDATA%\py-cuff\state`. Windows source checkouts store them separately in `.py-cuff/` or `.pydeck/` for older checkouts. Both folders are ignored by Git. Keep a backup and avoid simultaneous changes to one environment from multiple interfaces.

Browsing uses the Python standard library. Shared builds require uv. Moving a folder to the Recycle Bin requires Send2Trash. Dependency checks use packaging and tomllib or tomli, with fallbacks to compatible modules bundled with pip. Conda and NVIDIA features use the local conda.exe and nvidia-smi.

Run `python -E -s -m unittest -v` from the checkout. Tests use temporary folders and a simulated Recycle Bin. With uv installed, the suite also builds offline from local test wheels. See the [design notes in Chinese](RESEARCH.md) for implementation details.
