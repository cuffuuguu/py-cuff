# PyDeck

Windows 上的 Python 工作區。從同一個入口找環境、查看設定檔、比較重複套件，為專案選擇 Python 和 CUDA Toolkit。

| 介面 | 開啟方式 | 切換語言 |
| --- | --- | --- |
| GUI | 雙擊 **PyDeck.cmd** 或執行 `python -E -s pydeck.py` | 右上角 **EN / 繁中** |
| TUI | 雙擊 **PyDeck-TUI.cmd** 或執行 `python -E -s tui.py` | 主選單 **L** |

Use **EN** in the GUI or **L** in the terminal. Both interfaces share local preferences, snapshots and project links. The GUI runs on a random loopback port. The TUI runs without a web server.

## 執行環境

- Windows 10 或 11，PATH 中的 Python 3.9 以上。GUI 使用本機瀏覽器，關閉分頁並閒置約 150 秒後自動結束。需要長時間獨立執行時可加 `--no-browser`，按 Ctrl+C 停止。
- 掃描與瀏覽只需 Python 標準函式庫。視操作使用本來安裝的 uv、conda、pip、venv、Tk、nvidia-smi。共用環境使用 uv。相依性檢查使用 packaging 及 tomllib 或 tomli，亦可使用 pip 內附的相容套件。資源回收筒功能使用 Send2Trash。
- 無需 Node、前端建置或雲端帳號。建議用固定的 Python 啟動。請勿同時從兩個執行中的介面修改同一環境或本機索引。

## 日常使用

1. GUI 首次啟動會掃描本機固定磁碟，優先搜尋 E 槽。TUI 按 **9** 開始。也可以指定資料夾。掃描會略過目錄連結、套件目錄、部分系統與快取資料夾，以及無權讀取的路徑。掃描結果不保證涵蓋所有內嵌或非標準安裝。
2. 在「專案與環境」按 **/** 搜尋名稱、版本或路徑。TUI 的清單可輸入 **/關鍵字**，以 **N/P** 換頁，Enter 返回。設定檔只索引名稱、路徑與修改時間，編輯時開啟記事本。
3. 「路徑管理」顯示啟動時的 PATH 順序。可設定 PyDeck 專用的 uv.exe 和 conda.exe 路徑。Windows 環境變數變更後請重開程式。
4. 「連結專案」配對專案資料夾、解譯器與選用的 CUDA。從連結啟動 CMD 只修改該視窗的搜尋路徑與環境變數，不執行 activate 腳本。請用 **python -m pip** 避免誤用 PATH 中其他 pip。IDE 要另外指定對應的 python.exe。uv run 或 uv sync 仍可依專案規則自行建立 .venv。
5. CUDA 頁分別呈現驅動回報、找到的 Toolkit、nvcc 和環境套件中繼資料。實際 GPU 能力需要另外執行專案測試。套件管理以選取的執行檔或 prefix 為目標。uv 專案依賴操作會改動專案檔案，請先檢視指令。

## 共用超集合

在「共用超集合」或 TUI 主選單 **7** 選擇基底 Python，預覽清單。確認後才會查詢套件來源並下載，請先核對套件來源、私有名稱和可用磁碟空間。

- 依已安裝的 Python 發行套件名稱合併，略過管理工具、沒有 Python 中繼資料的 Conda 原生套件和僅從本機或直接網址安裝的套件。沒有相容 wheel 的項目需要個別處理。
- 對已辨識的 venv 專案及手動連結專案，讀取根目錄的 requirements.txt、requirements.in、constraints.txt 和 pyproject.toml 的一般依賴與 Python 限制。特殊來源、動態內容、巢狀需求或其他格式可能需要保留個別環境。此工具不保證完整重現開發群組、選用依賴、鎖定檔、CUDA ABI 或任意安裝腳本。
- uv 以最高相容版本解析，建立獨立候選環境，再同步並檢查依賴。衝突時檢視輸出，輸入一行一條的 `numpy==1.26.4` 或 `-numpy` 等規則再預覽。TUI 用逗號分隔。排除只取消直接需求，其他套件仍可能需要它。無法同時滿足的限制不能強制共存。
- 共用環境放在使用者目錄下的 .pydeck/shared-識別碼/env。更新不覆寫上一版。通過檢查後才會改用新版，既有共用連結會再比對專案需求。原本的獨立專案可逐一點「切換至超集合」。只有從 PyDeck 開啟的專案終端機會套用該連結。
- 第一次建置、更新及失敗的嘗試可能增加磁碟用量。uv 可重用快取，實際硬連結取決於磁碟與檔案系統。重複套件量測使用 RECORD 和 Conda 清單的邏輯大小，不能當作實際可釋放空間。

## 快照和清理

快照儲存路徑、Python 版本、套件清單和已選 Toolkit。切回舊連結需要原環境仍存在。**快照不包含套件檔案、模型或專案資料，無法單靠快照還原已移除的環境。**

先另外備份，在共用環境實測專案與 GPU，再確認其他 IDE、排程和程式均未使用舊環境。「清理舊環境」只支援符合檢查的專案 .venv 或 venv，會將整個目錄交給 Windows 資源回收筒。未清空前可能仍占用空間。PyDeck 不會自動清空或逐檔移除共用函式庫。系統 Python、Conda、含直接來源的環境與仍有其他連結的環境不支援此操作。

## 資料與測試

專案下的 .pydeck/ 存放本機索引、快照和偏好，已排除於 Git。操作輸出只保留在目前工作階段。請勿把包含本機路徑、私有套件來源或認證資訊的匯出檔提交至公開儲存庫。

執行 `python -m unittest -v`。有 uv 時會用暫存目錄與本機測試 wheel 離線驗證最新版本解析和專案版本上限。
