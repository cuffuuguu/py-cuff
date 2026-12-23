# py-cuff 研究環境整合設計

目標是讓多個 AI 專案在不破壞既有實驗的前提下，減少環境重建與套件儲存成本。下列比較來自對上游原始碼和測試的閱讀，未執行上游測試或複製上游實作。上游連結指向各自的預設分支，可能隨更新改變。

## 三個參考專案

| 專案與依據 | 值得保留的設計 | py-cuff 如何使用 | 沒有採用的部分 |
|---|---|---|---|
| VenvStudio [專案判別](https://github.com/bayramkotan/VenvStudio/blob/main/src/core/projects.py) · [測試](https://github.com/bayramkotan/VenvStudio/blob/main/tests/test_b19_cli_projects_tools_learn.py) · [LGPL v3](https://github.com/bayramkotan/VenvStudio/blob/main/LICENSE) | 專案位置、工具、宣告依賴與實際環境可分開判斷。鎖定檔時間可用來提醒使用者。 | 來源選擇器列出 Python、PyTorch 後端、目錄和鎖定檔。合併時計入尚未安裝的直接依賴，並檢查 .python-version。 | 不以檔案時間證明鎖定檔內容相容。uv 專案同步交給 uv sync --locked，不引入 Qt。 |
| killpy [清理](https://github.com/Tlaloc-Es/killpy/blob/master/killpy/cleaner.py) · [大小計算](https://github.com/Tlaloc-Es/killpy/blob/master/killpy/files/__init__.py) · [測試](https://github.com/Tlaloc-Es/killpy/blob/master/tests/unit/test_cleaner.py) · [MIT](https://github.com/Tlaloc-Es/killpy/blob/master/LICENSE) | 預演、使用中保護、按環境類型分流，以及避免沿連結走出環境。 | 先報告阻擋原因，真正回收前再次驗證。先比檔案識別碼，再由使用者選擇讀取內容。 | 不按整個資料夾的邏輯大小承諾節省量，不自動永久移除，不提供略過保護的強制選項。 |
| venv-manager [快照與差異](https://github.com/jacopobonomi/venv_manager/blob/main/internal/manager/snapshot.go) · [測試](https://github.com/jacopobonomi/venv_manager/blob/main/internal/manager/snapshot_test.go) · [MIT](https://github.com/jacopobonomi/venv_manager/blob/main/LICENSE) | 可比較快照與現況，區分新增、缺少及變更。測試涵蓋還原安裝失敗時不應接著解除安裝。 | 沿用現有快照，新增 Python 與 PyTorch 後端資訊，可比較任一環境，先顯示 AI 相關差異。建置只會更改新專案的預設環境，既有連結需逐一切換。 | 不在原地重裝或移除研究環境的依賴。還原只切換專案連結，不假設模型、私有 wheel 或驅動可從快照恢復。 |

## 怎麼減少重複安裝

1. **先尋找可沿用環境。** 對 venv 比對 Python 主次版本、PyTorch 後端和套件版本覆蓋。忽略 pip、setuptools、wheel，並檢查原專案已支援的需求格式。略過直接來源環境。候選可多出其他套件，按額外套件數排序。這是試用名單，仍要跑實際訓練或推論。
2. **再考慮共用建置。** 選擇全部或指定來源，交給 [uv pip](https://docs.astral.sh/uv/reference/cli/) 解析、同步和檢查。保留使用者的版本規則。專案已能沿用現有 venv 時，可跳過建置。切換後先執行專案測試，確認結果再回收舊環境。
3. **用 uv 的快取節省實體容量。** 讓 [uv 的快取和目標在同一檔案系統](https://docs.astral.sh/uv/concepts/cache/)，安裝時指定 hardlink。不要直接改寫 site-packages 內共用的檔案，更新時應使用套件管理器。不同磁碟、檔案系統或權限仍可能造成複製。
4. **量測再清理。** 同名、同版本只用來找候選。清單內重覆出現的相同檔案 ID 計入已共用。同組中相對路徑及長度相同、只有一個硬連結的獨立檔案才讀取 SHA-256。每個相同內容群只累計第一份以外的邏輯大小。已與外部快取硬連結但只出現在一份清單的檔案不列為可去重。略過越界、連結、缺失和讀取期間變更的檔案。數值不含壓縮、磁碟配置單位和其他環境的外部依賴。

## AI 研究的相容性界線

- 驅動回報的 CUDA、系統 nvcc、PyTorch wheel 的 CPU 或 cu 標記、Conda 環境內的 CUDA runtime 各有不同用途。在 GUI 選擇 PyTorch 後端會交給 [uv 的 PyTorch 整合](https://docs.astral.sh/uv/guides/integration/pytorch/)，不修改系統 Toolkit。auto 使用 uv 的驅動偵測，指定 cu 值時實際可用版本視 Python、平台及上游套件來源而定。
- py-cuff 只讀 torch/version.py 的靜態欄位和套件中繼資料。Python 主次版本或既有 PyTorch 後端不同時，不允許回收舊環境。舊快照缺少後端時只採用當時版本字串能提供的證據。
- 通過 uv pip check 只能證明所宣告的相依性通過檢查。切換前後仍需用同一個資料樣本、模型權重與執行參數，比較實際裝置、輸出、顯存占用及吞吐量。自訂 CUDA 算子、xformers、Triton、編譯器和驅動的二進位相容性不由靜態比對保證。
- 比對和預演不會把套件清單送到網路。使用者確認建置後 uv 才會查詢來源。私人套件名稱及 Conda 與 PyPI 同名異義的項目應在預覽時排除。
