# py-cuff

繁體中文 · [English](README.en.md)

> **Vibe coding needs a janitor.**
>
> Vibe Coding 時代需要一個清掃工。

讓 AI 助手在專案裡先跑一次 `py-cuff`。它會在安裝依賴前自動備份專案的 Python 環境，記下套件變更。試完不滿意，就能回滾。

py-cuff 把 Windows 和 Linux 上散落各處的 Python 環境放在一起管理。開第二個模型專案時，原有的 PyTorch 和 CUDA 函式庫可以繼續用。缺的套件和有版本衝突的依賴，裝在專案自己的環境裡。

**[Windows x64 安裝程式](https://github.com/cuffuuguu/py-cuff/releases/latest/download/py-cuff-setup-x64.exe)** · **[Linux / WSL 2 安裝包](https://github.com/cuffuuguu/py-cuff/releases/latest/download/py-cuff-linux-source.tar.gz)** · [發行說明](https://github.com/cuffuuguu/py-cuff/releases/latest)

SHA-256 校驗檔 · [Windows](https://github.com/cuffuuguu/py-cuff/releases/latest/download/SHA256SUMS.txt) · [Linux](https://github.com/cuffuuguu/py-cuff/releases/latest/download/py-cuff-linux-source.tar.gz.sha256)

在同一台電腦上，終端機、編輯器和 AI 助手可以用同一支 Python。GUI 和 TUI 也能查看散落各磁碟的 uv、venv、Conda 環境，比較 Python、PyTorch、CUDA 版本，清理前先留下套件清單。

**0.2.2 新增 Linux 和 WSL 2 支援。** Windows 0.2.0 和 0.2.1 使用者可執行 `py-cuff self-update` 升級。0.1.0 使用者請下載安裝程式，手動升級一次。

```powershell
PS D:\work\caption> py-cuff
D:\work\caption\.venv\Scripts\python.exe

PS D:\work\caption> py-cuff run -m pytest
```

## 安裝

### Linux 與 WSL 2

準備 Python 3.9 以上和 Linux 版 [uv](https://docs.astral.sh/uv/getting-started/installation/)。下載上方 Linux 安裝包和校驗檔，在兩個檔案所在的目錄執行下列指令，不需要 sudo。請保留解壓後的 `py-cuff` 目錄。

```bash
sha256sum -c py-cuff-linux-source.tar.gz.sha256
tar -xzf py-cuff-linux-source.tar.gz
cd py-cuff
python3 install.py
export PATH="$HOME/.local/bin:$PATH"
py-cuff --version
py-cuff doctor
```

安裝程式會在 `~/.local/bin` 建立指令，缺少工具依賴時會透過 uv 安裝到獨立環境。若新終端機找不到指令，請把上面的 export 一行加入 `~/.bashrc` 或 `~/.zshrc`。移動原始碼後請重新執行安裝程式。執行 `py-cuff uninstall` 可移除指令，保留環境與紀錄。

進入專案後執行 `py-cuff`。Linux 會使用 `.venv/bin/python`。Windows 和 Linux 的虛擬環境不能混用，在 WSL 建議把 Linux 專案放在 `~/projects` 等獨立目錄。第一次掃描從家目錄開始，其他磁碟或掛載點可手動指定。

- 文字介面用 `py-cuff tui`。桌面版用 `py-cuff gui`。伺服器或 WSL 可用 `py-cuff gui --no-browser`，再開啟它印出的本機網址。圖形目錄選擇器需 Tk，沒有 Tk 時可直接輸入路徑。
- 設定、歷史和檢查點預設保存在 `~/.local/state/py-cuff`，工具與受管理的 GPU 環境在 `~/.local/share/py-cuff`，支援 XDG 目錄設定。系統 Python 僅供檢視。解除安裝解譯器只支援可確認由 uv 管理的版本。
- GPU 安裝計畫使用 Linux x86_64 或 aarch64 的 PyTorch wheel，需 glibc 2.28 以上和相容的 NVIDIA 驅動。先用 `py-cuff upgrade` 看下載目標。只有加入 `--apply` 才會安裝。Windows 版的 CUDA 和 Torch 不會直接套用到 Linux。
- 原始碼壓縮包更新時請替換程式碼並重跑 `python3 install.py`。Git 自動更新只適用於官方儲存庫的乾淨 main 分支。

### Windows

1. 在 Windows 10 或 11（x64）下載並雙擊 `py-cuff-setup-x64.exe`。安裝完成後會自動開啟圖形介面，之後可從開始功能表搜尋 **py-cuff**。
2. 另開 PowerShell 或 CMD，執行 `py-cuff --version`。若 IDE 的終端機找不到指令，請重開 IDE。

安裝程式只安裝給目前使用者，會把 `%LOCALAPPDATA%\Programs\py-cuff\bin` 加入使用者 PATH。已內附執行工具所需的 Python 和 uv，不必事先安裝 Python。系統的 `python`、`pip` 和 `CUDA_PATH` 維持原設定。PyTorch 和 CUDA 可另外選裝。

要移除程式，先關閉 py-cuff，再到 Windows「設定 → 應用程式」解除安裝。快照和環境會保留。若 starter 環境依賴內附的 Python，移除程式後需重新安裝或另選解譯器。

第一次用，執行 `py-cuff gui`。它會在本機瀏覽器開啟管理頁面，掃描固定磁碟，先找 E 槽。只想查某個目錄，在「掃描環境」指定路徑。文字介面則用 `py-cuff tui`，按 **9** 掃描。圖形介面右上角和文字介面的 **L** 都能切換語言。

## 讓 AI 改環境，事後決定留不留

告訴助手「用 py-cuff 管理這個專案，先在專案根目錄跑 `py-cuff`」就可以了。第一次執行會在安裝依賴前自動備份專案環境。新專案會先建立能使用共用套件的輕量 `.venv`，回滾時會回到這個狀態。

```powershell
py-cuff
# 讓助手安裝依賴、執行測試
py-cuff diff
py-cuff history
```

反覆執行 `py-cuff`、`py-cuff sync` 或 `py-cuff run` 都會沿用最初的檢查點，包括安裝失敗後重試。想保留成果就執行 `py-cuff commit`，這只會釋放備份，不會提交 Git。想撤銷時，先執行 `py-cuff rollback` 預覽，關閉使用該環境的程序後，執行 `py-cuff rollback --apply`。兩種操作都會結束這輪工作，下次執行會重新備份。

**回滾會替換整個專案虛擬環境目錄。** 檢查點之後存在裡面的額外檔案也會消失，模型、輸出和原始碼請放在環境外。專案的 `pyproject.toml`、`uv.lock`、requirements 等檔案只列出哪些改過，內容請用 Git 檢查。若需求仍有改動，下次同步可能重新安裝那些套件。

- **範圍**　每個專案同時保留一份壓縮備份，只支援單一、本機、未受保護的 `.venv` 或 `venv`。共用目錄不會複製。備份大小取決於專案本地檔案。回滾可離線執行，會檢查備份、環境身分和共用套件版本。若共用版本已改，先檢查差異，再決定是否用 `py-cuff commit` 接受現況。
- **狀態**　`py-cuff --json` 的 `checkpoint.state` 顯示新建（`created`）、沿用（`reused`）或不支援（`skipped`）。只想查詢目前的檢查點，用 `py-cuff diff --json`。想指定工作標籤，仍可在第一次執行前用 `py-cuff begin --label Codex`。
- **事後**　即使沒執行 begin，py-cuff 也會在執行與同步前後比對套件版本。用 `py-cuff history --all` 跨專案查詢，或到 GUI「操作紀錄」和 TUI 的 J 查看。每個專案保留最近 500 筆事件。Sandbox 的臨時變更會另外標示，不計入正式環境的差異。沒有檢查點就只能查紀錄。
- **如何解讀**　`--label` 是你指定的工作標籤。兩次觀察間發生的變更標成 `external`，無法證明操作者身分，也看不到兩次比對間已撤銷的安裝。容量是環境檔案的邏輯大小差異，不代表實際磁碟占用。紀錄與備份存在本機資料目錄的 `changes` 下，請勿上傳。

## 試跑腳本，用完就清掉環境

已有完整 uv 專案，只想在它上面多試一個套件，可以直接用 `uv run --no-sync --with rich test.py`。若要在任意資料夾沿用全機指定的 GPU 環境，則用 Sandbox。它不建立正式專案檢查點。

在專案目錄執行以下指令。可重複指定 `--with`，放在腳本名稱、`-m` 或 `-c` 之前。腳本後面的參數會原樣傳給程式。

```powershell
py-cuff sandbox run test.py
py-cuff sandbox run --with "rich>=13" --with httpx test.py --epochs 2
py-cuff sandbox run --with pytest -m pytest -q
py-cuff sandbox run -c "import torch; print(torch.__file__, torch.cuda.is_available())"
```

Sandbox 用 uv 建立一次性 venv，沿用預設共用環境的套件與 GPU 函式庫。若還沒選共用環境，就從空白 venv 開始。它不會自動載入專案的 `.venv` 或同步專案依賴。用 `--with` 指定要試裝的套件或不同版本，uv 只安裝需要的 wheel。

正常結束、腳本報錯或安裝失敗時，py-cuff 都會清理暫存環境。腳本的結束碼會傳回終端機。uv 下載快取與腳本輸出的檔案會保留。要把實驗結果留給專案，請在依賴清單中加入需要的套件，再執行 `py-cuff`。

**只執行你信任的程式。** 這裡隔離的是 Python 套件。腳本仍能存取目前帳號可讀寫的檔案和網路。強制終止程序或遇到檔案鎖定時可能留下暫存檔。

### 共用環境保護

- 在新專案第一次執行 `py-cuff run` 會先準備專案 `.venv`。一般專案安裝會留在這裡。
- 如果專案直接連到共用 venv，`py-cuff run` 會透過暫存環境執行腳本，並拒絕直接修改共用來源的套件指令。要保留這個專案的額外套件，先執行 `py-cuff venv` 建立專案自己的環境。
- GUI 和 TUI 會擋下對受保護來源的套件變更。已受保護的 GPU 環境再次執行升級時只做驗證。仍可查看套件、匯出清單、建立新的共用環境。
- py-cuff 沒有變更作業系統的存取權限。從外部直接執行 pip、uv 或 Python，仍然可能改動共用來源。

## 刪除不用的 Python 版本

先在「掃描環境」重掃放專案的磁碟。回到「專案與環境」→ **Python**，點選一筆安裝，再按「查看依賴與解除安裝」。文字介面在主選單按 **P**。指令列可先看清單，再指定版本、ID 或完整的 python.exe 路徑。

```powershell
py-cuff python list
py-cuff python usage 3.10.8
py-cuff python usage 3.10.8 --json
py-cuff python remove 3.10.8
```

最後一行也會先列出依賴，輸入畫面上的完整 python.exe 路徑才會解除安裝。按 Enter 取消。同版本裝在多處時，請用 ID 或路徑。工具會比對 pyvenv.cfg 的實際位置與專案連結，單純指定版本的 .python-version 只作提示。已知環境仍在使用、無法確認基底的相關環境，或是 py-cuff 自己需要的 Python 都會擋下操作。

支援由 uv 管理的標準 CPython，以及可由 Windows 登錄資訊唯一識別、可使用 WinGet 移除的 Python.org 64 位元安裝。會先保存套件快照，再呼叫原生解除安裝工具。Conda 環境仍由環境清理功能管理。其他程式內嵌的 Python 不會直接刪除。

檢查範圍包括索引、已知專案位置和目前的虛擬環境，無法保證找到所有腳本、IDE 設定、排程或未掃描的資料夾。執行前請先關閉使用該 Python 的程式。

## 安裝 GPU 版 PyTorch

在 Windows x64 或支援的 Linux 環境中，先跑 `py-cuff upgrade` 核對版本和位置。只要看計畫就停在這一步。確認後執行下列指令。

```powershell
py-cuff upgrade --apply --default
py-cuff upgrade --check
```

這一版固定使用 Python 3.15.3、PyTorch 2.16.0+cu135 和 CUDA Toolkit 13.5.1。版本固定在 [runtime_upgrade.py](runtime_upgrade.py)，日後重新執行仍會使用同一組。需要可用的 NVIDIA 驅動、uv 和至少 12 GiB 可用空間。程式會下載數 GB，安裝在 `%LOCALAPPDATA%\py-cuff`。也能從「CUDA 管理」或文字選單 **U** 操作。

PyTorch 要求的 CUDA 執行階段是 13.5.0，所以編譯用的 Toolkit 13.5.1 另放在獨立目錄。檢查會在 GPU 上做矩陣乘法、反向傳播與卷積，另外檢查套件相依性、標頭檔和 nvcc 版本。自行編譯 CUDA 擴充還需要相容的 C++ 編譯器。

省略 `--default` 就只做並存安裝。加上它會讓新專案優先使用這份環境，舊專案的連結不變。系統 Python、CUDA_PATH 和顯示卡驅動都不會被覆寫。用 `py-cuff run` 執行時才會套用這份環境的搜尋路徑。

### 檢查更新

從 v0.2.0 起，py-cuff 也會檢查自己的 GitHub 正式版。首頁出現新版時按「立即更新」，或在文字介面按 **V → U**。也可以在終端機執行以下指令。

```powershell
py-cuff self-update --check
py-cuff self-update
```

第一行只查版本，第二行才會套用更新。請先結束其他 py-cuff 視窗和套件操作。安裝版會核對 GitHub 的 SHA-256 與校驗檔，在獨立目錄驗證新版，再替換程式並重新開啟管理頁面。設定、環境索引、專案連結與快照保留在原處。更新工具本身不會升級 Python、PyTorch 或 CUDA。

v0.1.0 沒有自我更新，第一次請手動執行新版安裝程式。若從已註冊的原始碼版轉到安裝版，安裝程式只會在安裝版還沒有資料目錄時複製 JSON 紀錄。原始碼版的自我更新只允許官方儲存庫的乾淨 main 分支快轉，不會重設本機提交。

執行 `py-cuff updates` 立即查詢，或用 `py-cuff updates --cached` 離線看上次結果。GUI 在「CUDA 管理」顯示版本表，TUI 按 **V**。這兩個介面預設在使用期間每 24 小時自動查一次，關掉程式就不會再查。用 `py-cuff updates --auto off` 關閉，用 `--auto on` 恢復。

版本表比較 py-cuff 管理的 GPU 環境與 Python.org、PyPI 和 PyTorch 官方索引。PyTorch 一般發行版和符合目前 Python、CUDA 的平台 wheel 分兩列顯示，因為上架時間可能不同。查詢不會上傳專案路徑或套件清單，也不會安裝任何東西。`py-cuff upgrade --check` 是本機運算測試；要查新版請用 `updates`。

## 只留環境紀錄，永久移除舊環境

如果舊專案已經不用了，或打算下次再重建，直接指定要移除的環境目錄。不要填專案根目錄。第一行只列出目標，第二行才會永久移除。

```powershell
py-cuff purge "D:\work\caption\.venv" "D:\miniconda3\envs\old-model"
py-cuff purge --apply "D:\work\caption\.venv" "D:\miniconda3\envs\old-model"
```

**這個指令不經資源回收筒，也不要求先找替代環境。** 它會移除目錄內的所有檔案。若自己把資料集、腳本或權重放在環境目錄內，請先移到外面。關閉正在用這些環境的程序。只接受索引中完整的專案 `.venv` 或 `venv` 路徑、Conda 的 `envs` 子環境路徑。找不到時先掃描。不能用萬用字元，也不能移除系統 Python、base、目前的共用環境或受管理的 GPU 環境。

py-cuff 會先把每份快照寫入「環境快照」，再將整批紀錄存成 `purge-*.json`。全部讀回核對後才開始移除。每完成一個就更新檔案的 `removed` 清單，並解除指向舊環境的連結。如果途中失敗，已移除的目錄不會自動復原。請把輸出所列的 JSON 另存到安全位置。裡面有本機路徑、Python、套件版本、可辨識的 CUDA 與安裝來源，以及 Conda build，沒有套件檔案。原本依賴舊路徑的程式可能需要重新設定。

## 我有兩份 PyTorch，可以刪掉一份嗎？

先看這兩個專案能不能用同一個環境。即使都顯示 PyTorch 2.8.0，其中一份也可能是 CPU 版，另一份是 CUDA 版。

```powershell
py-cuff clean
```

這個指令只做預演。它會列出舊環境、目前不能回收的原因，以及可能的替代環境。清單來自本機索引，剛新增的專案請先掃描。加上 `--json` 可以讀取結構化結果。以下流程適用於仍要繼續使用的專案，與上面的永久移除分開。

假設想保留 `D:\envs\vision`，回收 `D:\work\caption\.venv`。

1. 在「專案與環境」點開 caption 的舊環境，按「尋找可沿用環境」→「比較」。核對 Python、PyTorch 後端與套件差異。選「沿用此環境」會記錄舊環境並更改專案連結。舊目錄還在。
2. 到 caption 的目錄執行下面的測試。第一行應該印出 `D:\envs\vision\Scripts\python.exe`。
3. 跑一次真正的工作。做推論的專案就用同一份權重和輸入，確認裝置、輸出和顯存用量。把 IDE、排程和批次檔裡寫死的舊路徑一併改掉。
4. 確認沒有程式還在用舊目錄，備份裡面自己加的檔案。到「重複套件」→「清理預演」→「檢視」。看清楚「保留的環境」與「要回收的環境」，輸入要回收的完整路徑才會執行。文字介面按 **D** 預演，從 **1** 選舊環境後按 **9** 回收。

```powershell
cd D:\work\caption
py-cuff
py-cuff run -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available())"
py-cuff run -m pytest
```

如果已經知道要用哪個環境，可以在專案目錄執行 `py-cuff use "D:\envs\vision"` 代替第一步。也可以用 `py-cuff list` 列出的唯一名稱或 ID。換連結只影響從 py-cuff 啟動的程式。直接打 `python` 仍由終端機的 PATH 決定。

**回收會移走整個舊目錄。** py-cuff 只處理專案下名為 `.venv` 或 `venv` 的虛擬環境。切到另一個既有 venv 時，原套件的版本必須吻合，pip、wheel、setuptools 除外。切到共用超集合時，可接受符合專案限制的新版本。仍有其他連結、包含直接來源套件、Python 主次版本不同或 PyTorch 後端不符，都會擋下回收。

回收前會再寫入並讀回快照。從「環境快照」可下載 JSON，查原始路徑、Python 版本、套件名稱、版本與來源，以及可辨識的 CUDA 資訊。快照沒有 wheel、模型或程式檔。要切回原連結，原環境必須還在。檔案留在 Windows 資源回收筒時仍可能占用磁碟。

### 怎麼看空間數字

「重複套件」依名稱和版本分組。選一組再按「驗證內容」，才會讀取候選檔案計算 SHA-256。已經透過硬連結共用的檔案不會再算成獨立副本。這個數字表示內容相同的邏輯大小。實際能省多少，取決於最後移走的環境、快取和磁碟配置。

## 新專案只要跑一次 `py-cuff`

在專案根目錄執行。已經用 `py-cuff upgrade --apply --default` 設定 GPU 環境的話，新專案就能直接用那份 PyTorch。第一次使用且沒有共用環境時，py-cuff 會離線建立空白的共用環境，不會自動下載 PyTorch 或 CUDA。

```powershell
py-cuff
py-cuff run -c "import torch; print(torch.__file__, torch.cuda.is_available())"
py-cuff run train.py
```

Windows 編輯器選 `.venv\Scripts\python.exe`，Linux 選 `.venv/bin/python`。請 AI 助手在專案根目錄先跑 `py-cuff`，再用 `py-cuff run` 執行程式。想知道這次選了哪個環境和哪些套件裝在專案裡，可用 `py-cuff --json`。

| 專案狀態 | py-cuff 會做什麼 |
| --- | --- |
| 新專案 | 用 uv 建立輕量的 `.venv`，讀取共用套件。專案自己的套件優先。 |
| 新增或改動依賴 | 重跑 `py-cuff` 或 `py-cuff sync`。依照 `requirements.txt`、`requirements.in` 和 `pyproject.toml` 的一般依賴補裝缺少的 wheel。 |
| 兩個專案要求不同版本 | 只有需要另一個版本的專案會裝自己的版本，不會升降級共用來源。 |
| 已有 `uv.lock` | 依鎖檔同步，不自行改寫。鎖檔過期時先檢查變更，再執行 `uv lock`。 |
| 原有的獨立環境或手動連結 | 保留原設定，回傳 Python 路徑，不自動接管或安裝。 |

### 為什麼 uv sync 可以省下空間？

專案透過 `.pth` 讀取共用套件。py-cuff 在專案內單獨登錄套件名稱、版本和依賴，讓 uv 看得見這些安裝紀錄。專案的 `RECORD` 只列本機登錄檔，沒有指向共用的程式檔。版本和來源吻合時，可以直接執行 `uv sync --locked`，不必再複製整份套件。

鎖檔若指定另一個版本、不同 CUDA 組建或特定來源，uv 仍可安裝專案專用版本。裸跑 `uv sync` 可能建立或更新鎖檔、移除未宣告的套件登錄。更新共用套件或改動需求後，重跑 `py-cuff` 核對即可。共用目錄要留在原位。

自動安裝只處理可用的 wheel。Python 版本不合、可編輯安裝、外部原始碼和複雜的相依性設定需要另行處理。要求嚴格隔離時，先用 `uv venv` 建獨立環境。只想檢查現況可用 `py-cuff doctor`。

| 指令 | 何時用 |
| --- | --- |
| `py-cuff doctor` | 檢查專案 Python、PATH 順序、pip、nvcc 和環境變數 |
| `py-cuff list --json` | 列出已知的 Python、venv、uv 和 Conda 環境 |
| `py-cuff --project "D:\work\caption"` | 從其他目錄指定專案 |
| `py-cuff run train.py --epochs 2` | 把參數交給選定的 Python，沿用它的結束碼 |
| `py-cuff gui` / `py-cuff tui` | 管理套件、查設定檔、比較快照及選擇 CUDA Toolkit |

## 需要重建共用環境時

在「共用超集合」選來源、Python 和 PyTorch 後端，先看預覽。uv 會從有相容 wheel 的版本中優先選最新版，並套用能解析的專案限制。名稱相同的私有套件、直接網址、Conda 原生元件和自訂 CUDA 擴充需要另外核對。遇到衝突，可用 `numpy==1.26.4` 指定版本，或用 `-numpy` 取消直接要求。其他套件仍可能把它裝回來。

建置會下載套件，短期內可能多用一份空間。環境和 uv 快取放在同一個磁碟，才有機會用硬連結。通過檢查的新版會成為新專案的預設環境，舊專案保留原連結。系統 Toolkit 和 PyTorch 使用的 CUDA 版本在「CUDA 管理」分開顯示。

## 從原始碼執行

開發者可使用 Python 3.9 以上執行 `python -E -s launcher.py gui` 或 `python -E -s launcher.py tui`。若要把原始碼版本註冊到 PATH，執行 `python -E -s install.py`。移動目錄前先執行 `py-cuff uninstall`。建置方式見 [Windows 打包說明](windows/README.md)。

## 本機資料與測試

Windows 安裝版的索引、連結和快照放在 `%LOCALAPPDATA%\py-cuff\state`。Windows 原始碼版另存在專案目錄的 `.py-cuff/`，早期安裝沿用 `.pydeck/`，兩者皆已排除於 Git。請記得備份，避免從不同介面同時修改同一個環境。

基本瀏覽使用 Python 標準函式庫。建置超集合需要 uv，回收需要 Send2Trash。需求檢查使用 packaging 和 tomllib 或 tomli，也可沿用 pip 內附的相容模組。Conda 和 NVIDIA 功能分別使用本機的 conda.exe 和 nvidia-smi。

在原始碼目錄跑 `python -E -s -m unittest -v`。測試用暫存目錄和模擬回收筒。有 uv 時還會用本機 wheel 驗證離線建置。更多細節見[設計筆記](RESEARCH.md)。
