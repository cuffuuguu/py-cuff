# py-cuff

繁體中文 · [English](README.en.md)

py-cuff 是 Windows 上的 Python 環境管理工具。你可以集中管理 uv、venv 和 Conda，找出重複安裝的套件，比較各專案的 PyTorch 和 CUDA 版本，讓需求相同的專案共用環境。

**[下載 Windows x64 安裝程式](https://github.com/cuffuuguu/py-cuff/releases/latest/download/py-cuff-setup-x64.exe)** · [發行說明](https://github.com/cuffuuguu/py-cuff/releases/latest) · [SHA-256](https://github.com/cuffuuguu/py-cuff/releases/latest/download/SHA256SUMS.txt)

在 Windows 的專案目錄裡跑 `py-cuff`，就能知道這個專案會用哪一支 Python。用 `py-cuff run` 跑程式，換個終端機也不用再猜上次啟用了哪個環境。

```powershell
PS D:\work\caption> py-cuff
D:\work\caption\.venv\Scripts\python.exe

PS D:\work\caption> py-cuff run -m pytest
```

## 安裝

1. 在 Windows 10 或 11（x64）下載並雙擊 `py-cuff-setup-x64.exe`。安裝完成後會自動開啟圖形介面，之後可從開始功能表搜尋 **py-cuff**。
2. 另開 PowerShell 或 CMD，執行 `py-cuff --version`。若 IDE 的終端機找不到指令，請重開 IDE。

安裝程式只安裝給目前使用者，會把 `%LOCALAPPDATA%\Programs\py-cuff\bin` 加入使用者 PATH。已內附執行工具所需的 Python 和 uv，不必事先安裝 Python。系統的 `python`、`pip` 和 `CUDA_PATH` 維持原設定。PyTorch 和 CUDA 可另外選裝。

要移除程式，先關閉 py-cuff，再到 Windows「設定 → 應用程式」解除安裝。快照和環境會保留。若 starter 環境依賴內附的 Python，移除程式後需重新安裝或另選解譯器。

第一次用，執行 `py-cuff gui`。它會在本機瀏覽器開啟管理頁面，掃描固定磁碟，先找 E 槽。只想查某個目錄，在「掃描環境」指定路徑。文字介面則用 `py-cuff tui`，按 **9** 掃描。圖形介面右上角和文字介面的 **L** 都能切換語言。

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

在 Windows x64 上，先跑 `py-cuff upgrade` 核對版本和位置。只要看計畫就停在這一步。確認後執行下列指令。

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

版本表比較 py-cuff 管理的 GPU 環境與 Python.org、PyPI 和 PyTorch 官方索引。PyTorch 一般發行版和符合目前 Python、CUDA 的 Windows wheel 分兩列顯示，因為上架時間可能不同。查詢不會上傳專案路徑或套件清單，也不會安裝任何東西。`py-cuff upgrade --check` 是本機運算測試；要查新版請用 `updates`。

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

## 新專案用哪個環境？

新專案想直接用已裝好的 PyTorch，在空白專案目錄執行 `py-cuff run train.py` 就行。若還想單獨安裝這個專案的套件，先用以下指令建立專案環境。

```powershell
py-cuff venv
py-cuff run -c "import torch; print(torch.__file__, torch.cuda.is_available())"
py-cuff run -m pip install rich
```

`py-cuff venv` 會用 uv 離線建立 `.venv`。專案套件優先，找不到才會從共用 venv 的 `site-packages` 載入。編輯器可直接選 `.venv\Scripts\python.exe`。套件來源固定為建立當下的共用 venv，更新那份套件也會影響專案。別移走來源目錄。

原生 `uv venv` 會建立隔離環境。請在建立環境前選擇其中一個指令。py-cuff 不會覆寫現有的 `.venv`。有版本衝突或需要嚴格重現鎖檔時可用原生 uv。`uv sync`、`uv run` 和 `uv pip` 解析相依性時可能重新安裝共用套件。想沿用已滿足的依賴，請用 `py-cuff run -m pip install`。

`py-cuff` 先找手動連結，接著找唯一的本機虛擬環境，再檢查共用環境。找到多個候選或原連結失效時，請用 `py-cuff use` 指定。

第一次在空白目錄執行時，如果尚無共用環境，會離線建立一份 starter。之後的空白專案沿用這份環境，安裝或更新套件也會影響其他使用它的專案。只想檢查設定時，先用 `py-cuff doctor`。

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

安裝版的索引、連結和快照放在 `%LOCALAPPDATA%\py-cuff\state`。原始碼版另存在專案目錄的 `.py-cuff/`，早期安裝沿用 `.pydeck/`，兩者皆已排除於 Git。請記得備份，避免從不同介面同時修改同一個環境。

基本瀏覽使用 Python 標準函式庫。建置超集合需要 uv，回收需要 Send2Trash。需求檢查使用 packaging 和 tomllib 或 tomli，也可沿用 pip 內附的相容模組。Conda 和 NVIDIA 功能分別使用本機的 conda.exe 和 nvidia-smi。

在原始碼目錄跑 `python -E -s -m unittest -v`。測試用暫存目錄和模擬回收筒。有 uv 時還會用本機 wheel 驗證離線建置。更多細節見[設計筆記](RESEARCH.md)。
