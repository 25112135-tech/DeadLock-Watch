# DeadlockWatch — Hệ thống giám sát và phát hiện bế tắc bằng đồ thị chờ

**Bài tập lớn học phần Toán rời rạc (Đề tài 28)** — Nhóm `[Điền số nhóm]` – `[Điền lớp/khóa]`  
Trường Đại học Việt Nhật — ĐHQGHN · Giảng viên hướng dẫn: **Phạm Văn Khánh**

> **Liên kết nhanh:** [Chức năng chính](#1-giới-thiệu-chức-năng-chính) · [Dành cho giảng viên chấm thi](#2-dành-cho-giảng-viên-chấm-thi--kịch-bản-kiểm-chứng-nhanh) · [Thuật toán & Lean 4](#3-các-thuật-toán-chính-và-kiểm-chứng-hình-thức) · [Kết quả thực nghiệm](#4-kết-quả-kiểm-thử-và-thực-nghiệm) · [Hướng dẫn chạy](#5-hướng-dẫn-cài-đặt-và-chạy-trên-thiết-bị-cá-nhân) · [Tái lập & CI](#6-kiểm-thử-kiểm-chứng-lean-4-và-tái-lập-thực-nghiệm) · [Xử lý lỗi](#7-xử-lý-các-lỗi-thường-gặp) · [Cấu trúc kho mã](#8-cấu-trúc-kho-mã-nguồn)

---

## 1. Giới thiệu chức năng chính

**DeadlockWatch** là công cụ giám sát, phát hiện, phòng tránh và giải thích bế tắc (deadlock) cho chương trình đa luồng và hệ quản trị cơ sở dữ liệu dựa trên lý thuyết đồ thị chờ (*Wait-For Graph — WFG*):

- **Thu thập sự kiện khóa thời gian thực (F1):** Thư viện bọc khóa chuẩn Python (`TrackedLock`, `TrackedRWLock`) ghi nhận sự kiện xin, nhận, trả khóa với chi phí phụ trợ thấp (`+10,56%`), kèm bộ đọc bảng khóa `pg_locks` cho PostgreSQL (`monitor/pg_watcher.py`).
- **Đồ thị chờ trực quan theo thời gian thực (F2):** Cập nhật đồ thị chờ qua REST API & WebSocket (FastAPI), tự động tô sáng chu trình và thành phần liên thông mạnh (SCC) khi phát sinh bế tắc.
- **Báo cáo bế tắc và đề xuất nạn nhân (F3):** Hiển thị các tiến trình, tài nguyên liên quan, vết ngăn xếp nơi xin khóa và đề xuất tập nạn nhân cần hủy với chi phí nhỏ nhất.
- **Phân tích tĩnh thứ tự xin khóa (F4):** Quét mã nguồn Python bằng AST để xây dựng đồ thị thứ tự khóa (*Lock-Order Graph*) và cảnh báo nguy cơ bế tắc trước khi chạy.
- **Tránh bế tắc đa thể hiện (F5):** Mô phỏng và kiểm tra trạng thái an toàn theo **thuật toán Banker**, hoãn yêu cầu dẫn tới trạng thái không an toàn.
- **Phát hiện bế tắc phân tán (F6):** Mô phỏng hệ thống nhiều nút trao đổi thông điệp thăm dò (*probe*) theo **thuật toán Chandy–Misra–Haas** (mô hình AND).
- **Hướng mở rộng:** Hỗ trợ phát hiện bế tắc trong mô hình **OR** và mô hình tổng quát **$p$-trong-$q$** (phát hiện nút thắt *knot*).

---

## 2. Dành cho giảng viên chấm thi — Kịch bản kiểm chứng nhanh

| Phân hệ | Chức năng có thể thử |
| :--- | :--- |
| **Giám sát đa luồng (Demo Runner)** | Kích hoạt kịch bản 5 triết gia ăn tối, chuyển khoản hai chiều, chu trình 3+ khóa và khóa chia sẻ (`RWLock`). |
| **Đồ thị chờ & Nạn nhân** | Quan sát đồ thị WFG, chu trình bế tắc, SCC (Tarjan) và danh sách nạn nhân tối ưu theo trọng số. |
| **Phân tích tĩnh (Static AST)** | Dán đoạn mã Python có thứ tự xin khóa đảo ngược để nhận cảnh báo chu trình khóa tĩnh. |
| **Banker & Phân tán (CMH)** | Thử yêu cầu cấp phát tài nguyên đa thể hiện (trạng thái an toàn/không an toàn) và truyền probe CMH. |
| **Kiểm chứng toán học & CI** | Chạy `pytest` (37 test, coverage 93%), `mutmut` (93,18%) và biên dịch chứng minh `Lean 4` không `sorry`. |

### Luồng kiểm chứng nhanh sau khi khởi động API
1. **Kiểm tra sức khỏe dịch vụ:** Mở `http://127.0.0.1:8000/docs` (Swagger UI) để xem và gọi trực tiếp toàn bộ endpoint REST API.
2. **Kích hoạt ca bế tắc mẫu (N1):** Gọi endpoint demo (hoặc chạy `pytest tests/test_monitor_and_n1.py`) với 4 kịch bản: *5 triết gia ăn tối*, *chuyển khoản hai chiều*, *chu trình 3 khóa* và *khóa chia sẻ*. Hệ thống phải phát hiện 100% ca bế tắc và không báo động giả trên chương trình không bế tắc.
3. **Đối chiếu thuật toán gia tăng (T3):** Chạy `pytest tests/test_core_and_hypothesis.py` để kiểm tra `PearceKellyDAG` khớp 100% với `networkx` trên các đồ thị ngẫu nhiên sinh bởi **Hypothesis**.
4. **Kiểm chứng chứng minh hình thức (M6):** Biên dịch `formal/LockOrdering.lean` bằng Lean 4 để xác nhận định lý *Lock Ordering chống bế tắc* không chứa `sorry`, `admit` hay `axiom`.

---

## 3. Các thuật toán chính và kiểm chứng hình thức

| Bài toán / Yêu cầu | Thuật toán tự cài đặt (`core/`) | Phạm vi bảo đảm & Độ phức tạp |
| :--- | :--- | :--- |
| **Phát hiện chu trình & SCC (T1, T2)** | DFS 3 màu (`DirectedGraph`) và thuật toán **Tarjan** | Độ phức tạp tuyến tính $\mathcal{O}(\|V\| + \|E\|)$; đối chứng với `networkx` qua Hypothesis. |
| **Phát hiện chu trình gia tăng (T3)** | Duy trì thứ tự tô-pô động **Pearce–Kelly (2006)** | Bảo toàn bất biến thứ tự tô-pô trên DAG; cận tổng $\mathcal{O}(m^{3/2})$ cho $m$ phép thêm cung. |
| **Tránh bế tắc đa thể hiện (T5)** | Thuật toán **Banker** | Kiểm tra trạng thái an toàn trong $\mathcal{O}(mn^2)$ ($n$ tiến trình, $m$ loại tài nguyên). |
| **Chọn nạn nhân chi phí nhỏ nhất (T6)** | Cắt chu trình tuyến tính (khóa độc quyền) & nhánh cận / heuristic FVS (khóa chia sẻ) | Tuyến tính $\mathcal{O}(\|V\|+\|E\|)$ khi bậc ra $\le 1$; bài toán tổng quát là Weighted FVS (NP-khó). |
| **Phát hiện bế tắc phân tán (T7)** | **Chandy–Misra–Haas** (mô hình AND) | Phát hiện mọi bế tắc, không báo động giả trên kênh tin cậy; đối chứng với bộ phát hiện tập trung. |
| **Mô hình tổng quát (Mở rộng)** | Phát hiện nút thắt (*knot*) cho mô hình **OR** và **$p$-trong-$q$** | Xử lý chính xác bế tắc khi tiến trình chỉ cần một phần tài nguyên được đáp ứng. |

**Kiểm chứng hình thức Lean 4 (M6 — T4):** Tệp `formal/LockOrdering.lean` hình thức hóa và chứng minh hoàn chỉnh (không `sorry`, không `admit`, không `axiom`) định lý: *Nếu mọi tiến trình xin khóa theo một thứ tự toàn phần cố định trên tập tài nguyên thì đồ thị chờ không thể tồn tại chu trình (không xảy ra bế tắc).*

---

## 4. Kết quả kiểm thử và thực nghiệm

Toàn bộ kết quả dưới đây được tái lập trực tiếp từ mã nguồn trên nhánh `main` và tự động xác minh qua **GitHub Actions** (2/2 job xanh: `Verify Lean 4 Proofs` và `Lint, Typecheck & Test`):

- **Kiểm thử đơn vị, đối chứng & thuộc tính (R3):** `37/37` test đạt (100%), độ phủ nhánh đạt **93%** trên `core/` và `monitor/` (vượt ngưỡng khóa CI `--cov-fail-under=85`).
- **Kiểm thử đột biến (Mutation Testing — `mutmut` trên `core/pearce_kelly.py`):** Tiêu diệt **82/88** mutant (**93,18%** tổng thể). Sau khi phân loại 5 mutant tương đương toán học (*equivalent mutants*), điểm đột biến hiệu dụng đạt **82/83 (98,80%)**.
- **Đánh giá hiệu năng & Tối ưu hóa (Benchmark N2 — R8, lặp 5 lần, thống kê Median & IQR):**

| Hạng mục đo | Trước tối ưu (Baseline) | Sau tối ưu | Mức cải thiện |
| :--- | :--- | :--- | :--- |
| **`TrackedLock` (100 luồng × 500 ops) — Median (IQR)** | `0.0598s` (`0.0125s`) | `0.0329s` (`0.0092s`) | Giảm **45,0%** thời gian |
| **`TrackedLock` — Overhead so với `threading.Lock`** | `+109,20%` | **`+10,56%`** | Giảm gần **10 lần** |
| **`TrackedLock` — Thông lượng** | `836.285` sự kiện/giây | **`1.518.807`** sự kiện/giây | Tăng **1,82×** (+81,6%) |
| **`PearceKellyDAG` (10k đỉnh, 50k cung) — Median (IQR)** | `12.6338s` (`0.1488s`) | `11.5760s` (`0.2718s`) | Giảm **8,4%** thời gian |
| **`PearceKellyDAG` — Thông lượng** | `3.958` cạnh/giây | **`4.319`** cạnh/giây | Tăng **9,1%** |

---

## 5. Hướng dẫn cài đặt và chạy trên thiết bị cá nhân

### Yêu cầu trước khi cài đặt
1. **Python 3.12 trở lên** — Tải tại [https://www.python.org/downloads/](https://www.python.org/downloads/) *(trên Windows nhớ tick chọn **Add python.exe to PATH**)*.
2. **Visual Studio Code (VS Code)** — Tải tại [https://code.visualstudio.com/](https://code.visualstudio.com/).
3. *(Tùy chọn)* **Git** để clone mã nguồn và **Elan (Lean 4)** nếu muốn tự biên dịch tệp chứng minh hình thức.

### Tải mã nguồn về máy
```bash
git clone <duong-dan-repo-github-cua-ban>
cd DeadLock-Watch
```
*(Hoặc tải tệp `.zip`, giải nén rồi mở thư mục bằng VS Code: `File → Open Folder…`.)*

### Hướng dẫn chạy trên Windows (Windows 10 / 11)
Mở Terminal trong VS Code (`Ctrl + \``) và chạy tuần tự:

```powershell
# Bước 1: Kiểm tra Python
python --version

# Bước 2: Tạo và kích hoạt môi trường ảo
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Bước 3: Cài đặt thư viện
python -m pip install --upgrade pip
pip install -r requirements.txt

# Bước 4: Khởi động máy chủ API & WebSocket
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

> **Mẹo trên Windows:** Nếu PowerShell báo lỗi đỏ `"running scripts is disabled on this system"`, chuyển Terminal sang **Command Prompt (CMD)** rồi kích hoạt bằng `.\.venv\Scripts\activate.bat`, hoặc chạy trực tiếp bằng `.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`.

### Hướng dẫn chạy trên macOS / Linux
Mở Terminal trong VS Code (`Control + \``) và chạy tuần tự:

```bash
# Bước 1: Kiểm tra Python
python3 --version

# Bước 2: Tạo và kích hoạt môi trường ảo
python3 -m venv .venv
source .venv/bin/activate

# Bước 3: Cài đặt thư viện
python -m pip install --upgrade pip
pip install -r requirements.txt

# Bước 4: Khởi động máy chủ API & WebSocket
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

### Truy cập ứng dụng
- Mở trình duyệt và truy cập: **`http://127.0.0.1:8000`** (hoặc tài liệu API tương tác tại **`http://127.0.0.1:8000/docs`**).
- Không đóng cửa sổ Terminal khi đang sử dụng. Nhấn **`Ctrl + C`** để dừng máy chủ.

---

## 6. Kiểm thử, Kiểm chứng Lean 4 và Tái lập thực nghiệm

Từ thư mục gốc dự án (trong môi trường ảo `.venv` đã kích hoạt):

### 1. Chạy Lint, Typecheck và Pytest (khớp 100% pipeline CI)
```bash
pip install pytest pytest-cov hypothesis networkx ruff mypy

# Kiểm tra định dạng & lỗi tĩnh (Ruff)
ruff check core monitor tests benchmarks

# Kiểm tra kiểu tĩnh (Mypy)
mypy core monitor

# Chạy toàn bộ 37 test và đo độ phủ nhánh (khóa chuẩn >= 85%)
PYTHONPATH=. pytest tests --cov=core --cov=monitor --cov-branch --cov-report=term-missing --cov-fail-under=85
```
*(Trên Windows CMD/PowerShell: thay `PYTHONPATH=. pytest ...` bằng `set PYTHONPATH=. && pytest ...` hoặc `$env:PYTHONPATH="."; pytest ...`.)*

### 2. Chạy Kiểm thử đột biến (Mutation Testing)
```bash
pip install mutmut
mutmut run
mutmut results
# Dọn thư mục tạm sau khi chạy xong để tránh trùng module khi chạy pytest
rm -rf mutants
```

### 3. Chạy lại Benchmark N2 (Đo hiệu năng & Profiling)
```bash
PYTHONPATH=. python benchmarks/bench_n2.py
```

### 4. Kiểm chứng tệp Lean 4 (M6)
Cài đặt [Elan](https://github.com/leanprover/elan) (toolchain `stable`), sau đó chạy:
```bash
# Đảm bảo không có sorry / admit / axiom
grep -En "sorry|admit|\baxiom\b" formal/LockOrdering.lean && exit 1 || echo "Sach sorry/admit/axiom!"

# Biên dịch kiểm chứng định lý
lean formal/LockOrdering.lean
```

---

## 7. Xử lý các lỗi thường gặp

| Tình huống / Lỗi | Nguyên nhân | Cách khắc phục |
| :--- | :--- | :--- |
| `'python' is not recognized` / `command not found` | Chưa cài Python hoặc chưa thêm vào PATH. | Cài Python 3.12+, tick **Add to PATH**, rồi thoát hẳn VS Code và mở lại. |
| `running scripts is disabled on this system` (Windows) | Chính sách mặc định của PowerShell chặn file `.ps1`. | Đổi Terminal sang **Command Prompt**, hoặc chạy `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| `ModuleNotFoundError: No module named 'core'` | Thiếu đường dẫn gốc dự án trong `PYTHONPATH`. | Chạy kèm `PYTHONPATH=.` (Linux/macOS) hoặc `$env:PYTHONPATH="."` (PowerShell). |
| `import file mismatch` ở `mutants/tests/...` khi chạy `pytest` | Thư mục tạm `mutants/` sinh ra sau khi chạy `mutmut` chưa được xóa. | Xóa thư mục tạm bằng `rm -rf mutants` rồi chạy `pytest tests`. |
| `mypy` báo thiếu module `psycopg` | Môi trường chưa cài `psycopg` (phụ thuộc tùy chọn cho PostgreSQL). | Đảm bảo giữ nguyên mục `[[tool.mypy.overrides]]` cho `psycopg` trong `pyproject.toml`. |
| `Address already in use` (cổng 8000) | Phiên `uvicorn` cũ vẫn đang chạy nền. | Tắt Terminal cũ hoặc đổi cổng: `--port 8001`. |

---

## 8. Cấu trúc kho mã nguồn

| Thư mục / Tệp | Nội dung |
| :--- | :--- |
| `core/` | Lõi thuật toán tự cài đặt: `graph.py` (DFS 3 màu, Tarjan SCC), `pearce_kelly.py` (DAG động), `banker.py` (Banker), `cmh.py` (Chandy–Misra–Haas), `victim.py` (chọn nạn nhân), `generalized_deadlock.py` (OR / $p$-trong-$q$). |
| `monitor/` | Thư viện thu thập sự kiện khóa: `tracked_locks.py` (`TrackedLock`, `TrackedRWLock`), `static_analyzer.py` (phân tích tĩnh AST), `pg_watcher.py` (giám sát PostgreSQL `pg_locks`). |
| `backend/` | Máy chủ FastAPI (`main.py`), WebSocket cập nhật đồ thị chờ và bộ chạy kịch bản demo (`demo_runner.py`). |
| `formal/` | Chứng minh hình thức bằng **Lean 4** (`LockOrdering.lean`) cho định lý chống bế tắc bằng thứ tự khóa toàn phần. |
| `tests/` | Bộ 37 ca kiểm thử đơn vị, đối chứng (`networkx`), kiểm thử thuộc tính (**Hypothesis**), kiểm thử N1/N4 và API. |
| `benchmarks/` | Kịch bản đo hiệu năng N2 (`bench_n2.py`) với thống kê Median/IQR và `cProfile`. |
| `docs/` | Tài liệu thiết kế, chứng minh toán học và báo cáo thực nghiệm. |
| `.github/workflows/ci.yml` | Quy trình CI/CD tự động kiểm tra Lean 4, `ruff`, `mypy` và `pytest` ($\ge 85\%$ branch coverage). |
| `pyproject.toml` | Cấu hình gói, `mutmut` và `mypy` overrides. |
