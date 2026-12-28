# DeadlockWatch — Hệ thống phát hiện và phân tích bế tắc bằng đồ thị chờ

> **Đề tài 28** · Học phần Toán rời rạc (Discrete Mathematics) — Trường Đại học Việt Nhật, ĐHQGHN  

| Phân hệ | Chức năng có thể thử |
| :--- | :--- |
| **Giám sát thời gian thực** | Bọc khóa chuẩn (`TrackedLock`, `TrackedRWLock`) hoặc đọc bảng khóa PostgreSQL, dựng đồ thị chờ (Wait-For Graph) và phát trực tiếp lên giao diện Cytoscape qua WebSocket `/ws/wfg`. |
| **Phát hiện & Giải thích** | Tô sáng chu trình bế tắc, hiển thị tiến trình, tài nguyên, vết ngăn xếp (stack trace) tại điểm xin khóa và đề xuất nạn nhân hủy có chi phí nhỏ nhất. |
| **Phân tích tĩnh (Static)** | Quét mã nguồn Python qua `POST /api/static-analyze` để phát hiện thứ tự xin khóa đảo ngược có nguy cơ gây bế tắc trước khi chạy. |
| **Tránh & Phân tán** | Kiểm tra trạng thái an toàn theo thuật toán Banker (`POST /api/banker/request`) và mô phỏng phát hiện bế tắc phân tán Chandy–Misra–Haas (`POST /api/cmh/simulate`). |
| **Mở rộng & Kiểm chứng** | Phát hiện nút thắt (knot) trên mô hình OR / $p$-trong-$q$ (`core/generalized_deadlock.py`) và kiểm chứng hình thức định lý khóa theo thứ tự toàn phần bằng Lean 4 (`formal/LockOrdering.lean`). |

---

## Trường hợp thử nghiệm

Khởi động cả API và giao diện (xem mục [Cách chạy](#cách-chạy-trên-thiết-bị-cá-nhân)), mở giao diện giám sát tại địa chỉ Vite in trong terminal (mặc định `http://localhost:5173`) hoặc Swagger UI tại `http://127.0.0.1:8000/docs`. Các kịch bản kiểm chứng tương ứng với tiêu chí **N1–N4**:

1. **Phát hiện bế tắc tài nguyên đơn thể hiện (F1–F3, N1).** Chạy lần lượt 4 kịch bản bế tắc cài sẵn trên giao diện hoặc qua `POST /api/demo/start/{scenario}`:
   * `two_way_transfer` (chuyển khoản hai chiều — chu trình 2 luồng)
   * `three_lock_cycle` (chu trình qua 3 khóa)
   * `dining_philosophers` (năm triết gia ăn tối — chu trình 5 luồng)
   * `rwlock_upgrade` (nâng cấp khóa chia sẻ `TrackedRWLock`)
   Quan sát đồ thị chờ qua giao diện Cytoscape (`/ws/wfg`) hoặc `GET /api/wfg/snapshot`: hệ thống phải tô sáng đúng chu trình, trả về vết ngăn xếp tại vị trí xin khóa và đề xuất nạn nhân có chi phí nhỏ nhất. Bấm đặt lại (`POST /api/demo/reset`), sau đó chạy kịch bản `safe_ordered` (xin khóa theo thứ tự toàn phần) để xác nhận 0% báo động giả.
2. **Phân tích tĩnh thứ tự xin khóa (F4).** Gửi mã nguồn Python chứa hai hàm xin khóa theo thứ tự đảo ngược `(L1 → L2)` và `(L2 → L1)` tới `POST /api/static-analyze`. Hệ thống dựng đồ thị thứ tự khóa (Lock-Order Graph) và trả về cảnh báo chu trình tiềm ẩn kèm vị trí dòng mã trước khi thực thi. Thử gửi mã sai cú pháp để xác nhận API trả lỗi hợp lệ (`422`), không dừng đột ngột (`500`).
3. **Tránh bế tắc với thuật toán Banker (F5, N4).** Gửi ma trận `Allocation`, `Max`, véc-tơ `Available` và yêu cầu tài nguyên tới `POST /api/banker/request`. Với yêu cầu hợp lệ, API trả về chuỗi an toàn $P_{i_1}, \dots, P_{i_n}$; với yêu cầu đẩy hệ vào trạng thái không an toàn, API hoãn/từ chối cấp phát.
4. **Phát hiện bế tắc phân tán Chandy–Misra–Haas (F6, N4).** Gọi `POST /api/cmh/simulate` trên đồ thị chờ phân tán (mô hình AND) với hạt giống cố định (fixed seed). Đối chiếu kết quả thăm dò phân tán (probe) với kết quả bộ phát hiện tập trung (DFS / Tarjan).
5. **Đối chiếu PostgreSQL (N3, tùy chọn).** Khi có phiên bản PostgreSQL đang chạy và đã cài `psycopg`, gửi chuỗi kết nối tới `POST /api/pg/inspect` để truy vấn góc nhìn `pg_locks` / `pg_stat_activity`, dựng đồ thị chờ giữa các giao dịch và đối chiếu với bộ phát hiện bế tắc tích hợp của PostgreSQL.
6. **Mô hình tổng quát OR và $p$-trong-$q$ (Hướng mở rộng).** Kiểm chứng qua `tests/test_generalized_deadlock.py` (6 ca kiểm thử): phân biệt chu trình có đường thoát trên mô hình OR (không bế tắc) với nút thắt (knot) thực sự theo thuật toán Bracha–Toueg, và kiểm tra điều kiện giải phóng 2-trong-3.

Toàn bộ dữ liệu kiểm thử và benchmark là dữ liệu tổng hợp sinh từ hạt giống cố định (fixed seed), không chứa dữ liệu cá nhân. Bộ kiểm thử tự động trong `tests/` tái lập đầy đủ các ca kiểm chứng trên cùng kiểm thử thuộc tính đối chứng ngẫu nhiên với `networkx` qua Hypothesis.

---

## Cách chạy trên thiết bị cá nhân

Cần **Python 3.11 trở lên** (đã kiểm chứng trên Python 3.12 qua GitHub Actions và Python 3.14.2 trên môi trường thực nghiệm) và **Node.js 20 LTS trở lên** kèm `npm`. Mở hai terminal từ thư mục gốc của dự án.

### Terminal 1 · API (FastAPI + WebSocket)

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

**macOS / Linux:**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Kiểm tra nhanh API tại `http://127.0.0.1:8000/api/health` và xem đầy đủ schema endpoint tại Swagger UI `http://127.0.0.1:8000/docs`.

### Terminal 2 · Giao diện giám sát (React + Vite + Cytoscape)

```bash
cd frontend
npm ci
npm run dev
```

Mở địa chỉ Vite in trong terminal, mặc định là `http://localhost:5173`. Tệp `frontend/vite.config.js` đã cấu hình sẵn proxy chuyển tiếp cả `/api` và WebSocket `/ws` tới `127.0.0.1:8000` (cho phép mở từ thiết bị khác trong cùng mạng LAN khi chạy `npm run dev -- --host 0.0.0.0`).

### Giám sát PostgreSQL (tùy chọn)

`psycopg` là phụ thuộc tùy chọn (được cấu hình bỏ qua stub khi chạy `mypy` trong `pyproject.toml`). Để kích hoạt endpoint `POST /api/pg/inspect` với PostgreSQL thật:

```bash
pip install "psycopg[binary]"
```

---

## Các chế độ hoạt động

* **Chế độ trình diễn (Live Demo):** Sử dụng `LiveDemoManager` (`backend/demo_runner.py`), điều khiển trực tiếp từ giao diện web hoặc qua `POST /api/demo/start/{scenario}` để quan sát đồ thị chờ cập nhật theo thời gian thực qua WebSocket `/ws/wfg`.
* **Chế độ thư viện nhúng (Library Mode):** Thay thế `threading.Lock` / khóa đọc-ghi bằng `TrackedLock` và `TrackedRWLock` trong `monitor/tracked_locks.py` để thu thập sự kiện xin – nhận – trả khóa kèm vết ngăn xếp trong ứng dụng Python.
* **Chế độ giám sát CSDL (PostgreSQL Watcher):** Đọc bảng khóa hệ thống `pg_locks` thông qua `monitor/pg_watcher.py` và `POST /api/pg/inspect` để phát hiện chu trình chờ giữa các phiên giao dịch.

---

## Các thuật toán chính

| Bài toán | Cách làm và phạm vi bảo đảm |
| :--- | :--- |
| **Phát hiện chu trình & SCC (T1, T2)** | DFS ba màu tìm chu trình và thuật toán Tarjan tìm thành phần liên thông mạnh trong $\mathcal{O}(\lvert V \rvert + \lvert E \rvert)$ (`core/graph.py`). Với tài nguyên đơn thể hiện, hệ bế tắc khi và chỉ khi đồ thị chờ có chu trình. |
| **Phát hiện chu trình gia tăng (T3)** | Duy trì thứ tự tô-pô động theo **Pearce–Kelly (2006)** (`core/pearce_kelly.py`, kèm bản mở rộng Cython `core/pearce_kelly_fast.pyx`): khi thêm cung chỉ tái sắp xếp cục bộ vùng bị ảnh hưởng $\Delta$; cận tổng $\mathcal{O}(m^{3/2})$ cho $m$ phép thêm cung theo Bender et al. (2016). |
| **Định lý khóa theo thứ tự toàn phần (T4 / M6)** | Chứng minh hình thức bằng **Lean 4** (`formal/LockOrdering.lean`, không dùng `sorry`, `admit`, `axiom`): nếu mọi tiến trình xin khóa theo một thứ tự toàn phần cố định trên tài nguyên thì đồ thị chờ không thể có chu trình. |
| **Tránh bế tắc đa thể hiện (T5)** | Thuật toán **Banker** (`core/banker.py`) kiểm tra tính an toàn trong $\mathcal{O}(m n^2)$ với $n$ tiến trình và $m$ loại tài nguyên; bảo đảm từ trạng thái an toàn luôn tồn tại thứ tự hoàn thành mọi tiến trình. |
| **Chọn nạn nhân chi phí nhỏ nhất (T6)** | `core/victim.py`: với khóa độc quyền (bậc ra $\le 1$), mỗi SCC không tầm thường là một chu trình đơn nên tìm nạn nhân chi phí nhỏ nhất trong $\mathcal{O}(\lvert V \rvert)$. Với khóa chia sẻ (bậc ra tùy ý), bài toán là Tập đỉnh phản hồi có trọng số (Weighted FVS, NP-khó theo Karp 1972). |
| **Bế tắc phân tán (T7)** | Thuật toán **Chandy–Misra–Haas** (`core/cmh.py`, mô hình AND) dùng thông điệp thăm dò `(initiator, sender, receiver)`, bảo đảm phát hiện mọi bế tắc và không báo giả trên kênh tin cậy. |
| **Mô hình OR & $p$-trong-$q$ (Mở rộng)** | Thuật toán **Bracha–Toueg (1987)** (`core/generalized_deadlock.py`) phát hiện nút thắt (knot) cho điều kiện giải phóng tổng quát. |

---

## Kết quả thực nghiệm

### Cấu hình máy đo hiệu năng (R8)

* **Hệ điều hành:** Linux `6.8.0-1073-azure-x86_64` (`glibc 2.39`, GitHub Codespaces)
* **CPU:** `x86_64` (2 logical cores)
* **Python:** `3.14.2` (CI kiểm chứng tự động trên `ubuntu-latest`, Python `3.12`)

### Benchmark hiệu năng và vòng tối ưu hóa (N2, R8)

Mỗi bài đo lặp 5 lần, thống kê bằng **Trung vị (Median)** và **Khoảng tứ phân vị (IQR)**, phân tích điểm nóng bằng `cProfile` (`benchmarks/bench_n2.py`):

| Hạng mục đo (5 lần chạy) | Trước tối ưu (Baseline) | Sau tối ưu | Cải thiện |
| :--- | :--- | :--- | :--- |
| **`TrackedLock` (100 luồng × 500 ops) — Median (IQR)** | `0.0598s` (`0.0125s`) | `0.0329s` (`0.0092s`) | Giảm **45,0%** thời gian |
| **`TrackedLock` — Overhead so với `threading.Lock`** | `+109,20%` | **`+10,56%`** *(miền găng rỗng)* | Giảm gần **10×** |
| **`TrackedLock` — Thông lượng sự kiện** | `836.285` sự kiện/giây | **`1.518.807`** sự kiện/giây | Tăng **1,82×** (+81,6%) |
| **`TrackedLock` — Tổng lời gọi hàm (`cProfile`)** | `559.703` | `259.703` | Giảm **53,6%** |
| **`PearceKellyDAG` (10k đỉnh, 50k cung) — Median (IQR)** | `12.6338s` (`0.1488s`) | `11.5760s` (`0.2718s`) | Giảm **8,4%** thời gian |
| **`PearceKellyDAG` — Thông lượng chèn cung** | `3.958` cạnh/giây | **`4.319`** cạnh/giây | Tăng **9,1%** |

> **Phạm vi diễn giải kết quả (M5):**
> * **Số liệu đã đo trên môi trường thử nghiệm 2 nhân:** Các số liệu trong bảng đo trên kịch bản miền găng rỗng (`with lock: pass`, 100 luồng × 500 ops) và đồ thị 10.000 đỉnh / 50.000 cung nhằm phù hợp giới hạn CPU 2 nhân của container đo.
> * **Nhận định cần kiểm chứng thêm trên hạ tầng lớn hơn:** Do miền găng rỗng dồn toàn bộ thời gian CPU vào thao tác đóng/mở khóa, chi phí phụ trợ kỳ vọng sẽ thấp hơn khi ứng dụng có tác vụ xử lý trong miền găng; việc mở rộng đo tới mốc 1.000 luồng và $10^5$ đỉnh / $10^6$ cung (N2) đòi hỏi máy nhiều nhân hơn và cần đối chiếu bổ sung trên phần cứng đích.

### Chất lượng kiểm thử và CI/CD (R3, R9)

* **Unit, Integration & Property-based Testing (Hypothesis + NetworkX):** **37/37** ca kiểm thử đạt (`5.29s`), tổng **độ phủ nhánh 93,34%** trên `core/` và `monitor/` (`929` câu lệnh, `332` nhánh; gồm `cmh.py` 100%, `pearce_kelly.py` 100%, `graph.py` 99%, `generalized_deadlock.py` 99%, `victim.py` 98%, `tracked_locks.py` 91%).
* **Kiểm thử đột biến (`mutmut` trên `core/pearce_kelly.py`):** tiêu diệt **82/88** đột biến (**93,18%** tổng thể); sau khi phân loại và loại trừ 5 đột biến tương đương toán học (*equivalent mutants*), điểm đột biến hiệu dụng đạt **82/83 (98,80%)**.
* **Tích hợp liên tục (GitHub Actions):** `.github/workflows/ci.yml` tự động chạy 2 job `Verify Lean 4 Proofs` và `Lint, Typecheck & Test` (khóa cứng `--cov-fail-under=85`) trên mọi push và Pull Request vào `main`.

---

## Kiểm thử và tái lập

### Python — Lint, Typecheck, Coverage và Mutation Testing

Từ thư mục gốc, trong môi trường ảo đã cài đặt `requirements.txt`:

```bash
pip install pytest pytest-cov hypothesis networkx ruff mypy mutmut

# Kiểm tra lint và kiểu tĩnh (0 lỗi)
ruff check core monitor tests benchmarks
mypy core monitor
```

**Chạy toàn bộ 37 ca kiểm thử kèm đo độ phủ nhánh ($\ge 85\%$):**

* Linux / macOS:
  ```bash
  PYTHONPATH=. pytest tests --cov=core --cov=monitor --cov-branch --cov-report=term-missing --cov-fail-under=85
  ```
* Windows (PowerShell):
  ```powershell
  $env:PYTHONPATH="."; pytest tests --cov=core --cov=monitor --cov-branch --cov-report=term-missing --cov-fail-under=85
  ```

**Chạy kiểm thử đột biến trên `core/pearce_kelly.py`** (cấu hình sẵn trong `pyproject.toml`):

```bash
mutmut run
mutmut results
```

Xóa thư mục tạm `mutants/` sau khi hoàn tất để tránh xung đột import khi chạy `pytest`.

### Frontend — Lint và Build

```bash
cd frontend
npm run lint
npm run build
```

### Tái lập thực nghiệm hiệu năng (Benchmark N2)

* Linux / macOS:
  ```bash
  PYTHONPATH=. python benchmarks/bench_n2.py
  ```
* Windows (PowerShell):
  ```powershell
  $env:PYTHONPATH="."; python benchmarks/bench_n2.py
  ```

### Kiểm chứng hình thức bằng Lean 4 (M6)

Cài đặt `elan` với toolchain Lean 4 bản `stable` (đúng như job `Verify Lean 4 Proofs` trên GitHub Actions):

```bash
# Kiểm tra cấm sorry / admit / axiom (GNU grep trên Linux / Codespaces)
if grep -En "sorry|admit|\baxiom\b" formal/LockOrdering.lean; then exit 1; fi
lean formal/LockOrdering.lean
```

---

## Cấu trúc kho mã

| Thư mục / Tệp | Nội dung |
| :--- | :--- |
| `core/` | Lõi thuật toán tự cài đặt: `graph.py` (DFS 3 màu, Tarjan), `pearce_kelly.py` (+ `pearce_kelly_fast.pyx`), `banker.py`, `cmh.py`, `victim.py`, `generalized_deadlock.py` |
| `monitor/` | Thu thập sự kiện khóa (`tracked_locks.py`), phân tích tĩnh thứ tự khóa (`static_analyzer.py`) và theo dõi PostgreSQL (`pg_watcher.py`) |
| `backend/` | Máy chủ FastAPI + WebSocket (`main.py`) và trình quản lý 5 kịch bản mẫu (`demo_runner.py`) |
| `frontend/` | Giao diện React 19 + Vite + Cytoscape vẽ đồ thị chờ theo thời gian thực |
| `formal/` | Mô hình hóa và chứng minh hình thức Lean 4 (`LockOrdering.lean`) |
| `benchmarks/` | Tập lệnh đo hiệu năng lặp nhiều lần có Median/IQR và `cProfile` (`bench_n2.py`) |
| `tests/` | 37 ca kiểm thử đơn vị, kiểm thử thuộc tính Hypothesis (đối chứng `networkx`), kiểm thử tích hợp N1–N4 và API |
| `docs/` | Tài liệu chứng minh toán học (`chuong4_chung_minh.md`) |
| `.github/workflows/ci.yml` | Quy trình CI/CD tự động kiểm chứng Lean 4, `ruff`, `mypy` và `pytest` khóa độ phủ nhánh $\ge 85\%$ |
| `pyproject.toml` | Cấu hình gói, `mutmut` và `[[tool.mypy.overrides]]` cho phụ thuộc tùy chọn `psycopg` |
