# DeadlockWatch — Hệ thống phát hiện và phân tích bế tắc bằng đồ thị chờ

> **Đề tài 28** · Học phần Toán rời rạc (Discrete Mathematics) — Trường Đại học Việt Nhật, ĐHQGHN  
> [Dành cho giảng viên kiểm chứng](#trường-hợp-thử-nghiệm) · [Cách chạy](#cách-chạy-trên-thiết-bị-cá-nhân) · [Các thuật toán chính](#các-thuật-toán-chính) · [Kết quả thực nghiệm](#kết-quả-thực-nghiệm) · [Kiểm thử và tái lập](#kiểm-thử-và-tái-lập)

| Phân hệ | Chức năng có thể thử |
| :--- | :--- |
| **Giám sát thời gian thực** | Bọc khóa chuẩn (`TrackedLock`, `TrackedRWLock`) hoặc đọc bảng khóa PostgreSQL, dựng đồ thị chờ (Wait-For Graph) và phát trực tiếp qua WebSocket. |
| **Phát hiện & Giải thích** | Tô sáng chu trình bế tắc, hiển thị tiến trình, tài nguyên, vết ngăn xếp (stack trace) tại điểm xin khóa và đề xuất nạn nhân hủy có chi phí nhỏ nhất. |
| **Phân tích tĩnh (Static)** | Quét mã nguồn Python để phát hiện thứ tự xin khóa đảo ngược có nguy cơ gây bế tắc trước khi chạy. |
| **Tránh & Phân tán** | Kiểm tra trạng thái an toàn theo thuật toán Banker (nhiều thể hiện) và phát hiện bế tắc phân tán Chandy–Misra–Haas (mô hình AND). |
| **Mở rộng & Kiểm chứng** | Phát hiện nút thắt trên mô hình OR / $p$-trong-$q$ (Bracha–Toueg) và kiểm chứng hình thức định lý khóa theo thứ tự toàn phần bằng Lean 4. |

---

## Trường hợp thử nghiệm

Khởi động máy chủ API (xem mục [Cách chạy](#cách-chạy-trên-thiết-bị-cá-nhân)) và mở giao diện web hoặc Swagger UI tại `http://127.0.0.1:8000/docs`. Các kịch bản kiểm chứng cài sẵn tương ứng với tiêu chí **N1–N4**:

1. **Phát hiện bế tắc tài nguyên đơn thể hiện (N1).** Chạy lần lượt các kịch bản cài sẵn: *Chuyển khoản hai chiều* (chu trình 2 luồng), *Năm triết gia ăn tối* (chu trình 5 luồng), *Chu trình từ 3 khóa trở lên* và *Khóa chia sẻ (`TrackedRWLock`)*. Đồ thị chờ phải tô sáng đúng chu trình, hiển thị vết ngăn xếp tại vị trí xin khóa và đề xuất đúng nạn nhân có chi phí nhỏ nhất. Chạy kịch bản *An toàn theo thứ tự toàn phần* để xác nhận không phát sinh báo động giả (0% false positive).
2. **Phân tích tĩnh thứ tự xin khóa (F4).** Nạp đoạn mã có hai hàm xin khóa theo thứ tự ngược nhau `(L1 → L2)` và `(L2 → L1)`. Hệ thống dựng đồ thị thứ tự khóa (Lock-Order Graph), phát hiện chu trình tiềm ẩn và cảnh báo dòng mã tương ứng trước khi thực thi.
3. **Tránh bế tắc với Banker (F5 / N4).** Nạp ma trận `Allocation`, `Max` và véc-tơ `Available` cho hệ nhiều thể hiện tài nguyên. Thử gửi yêu cầu hợp lệ để nhận chuỗi an toàn $P_{i_1}, \dots, P_{i_n}$, sau đó thử gửi yêu cầu đẩy hệ vào trạng thái không an toàn để kiểm tra hệ thống hoãn cấp phát và giải thích nguyên nhân.
4. **Phát hiện bế tắc phân tán Chandy–Misra–Haas (F6 / N4).** Chạy mô phỏng đa nút với hạt giống cố định (fixed seed) trong mô hình AND. Đối chiếu danh sách tiến trình bế tắc do thuật toán thăm dò phân tán (probe message) báo về với kết quả của bộ phát hiện tập trung (DFS / Tarjan) trên cùng đồ thị chờ toàn cục.
5. **Mô hình tổng quát OR và $p$-trong-$q$ (Hướng mở rộng).** Thử kịch bản tiến trình chỉ cần 1 trong 2 tài nguyên (mô hình OR) có chu trình nhưng vẫn tồn tại đường thoát (không bế tắc), sau đó chặn đường thoát để tạo nút thắt (knot) và kiểm tra thuật toán Bracha–Toueg báo đúng bế tắc.

Bộ kiểm thử tự động trong `tests/` tái lập toàn bộ các ca kiểm chứng trên, bao gồm kiểm thử đối chứng ngẫu nhiên với `networkx` bằng Hypothesis.

---

## Cách chạy trên thiết bị cá nhân

Yêu cầu **Python 3.12** trở lên (tương thích `typing.Self`). Chạy từ thư mục gốc của kho mã nguồn.

### Khởi động Backend API và Giao diện giám sát

**Windows (PowerShell / Command Prompt):**

```bash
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

Sau khi máy chủ khởi động, truy cập:

* Giao diện giám sát đồ thị chờ thời gian thực: `http://127.0.0.1:8000`
* Tài liệu tương tác REST API (Swagger UI): `http://127.0.0.1:8000/docs`

### Giám sát PostgreSQL (tùy chọn, tiêu chí N3)

Để đọc bảng khóa `pg_locks` trực tiếp từ một phiên bản PostgreSQL đang chạy, cài thêm trình điều khiển tùy chọn `psycopg`:

```bash
pip install "psycopg[binary]"
```

Sau đó cung cấp chuỗi kết nối (`DSN`) qua giao diện hoặc tham số gọi `monitor/pg_watcher.py` để đối chiếu kết quả và độ trễ phát hiện với bộ phát hiện bế tắc tích hợp sẵn của PostgreSQL.

---

## Các chế độ hoạt động

* **Chế độ trình diễn (Demo Runner):** Sử dụng các kịch bản đa luồng và phân tán tích hợp sẵn trong `backend/demo_runner.py` để tái lập nhanh các mẫu bế tắc kinh điển, quan sát đồ thị chờ cập nhật theo thời gian thực qua WebSocket mà không cần cài đặt thêm cơ sở dữ liệu ngoài.
* **Chế độ thư viện nhúng (Library Mode):** Thay thế trực tiếp `threading.Lock` / `RLock` bằng `TrackedLock` và `TrackedRWLock` trong `monitor/tracked_locks.py` để thu thập sự kiện xin – nhận – trả khóa kèm vết ngăn xếp trong ứng dụng Python thực tế.
* **Chế độ giám sát CSDL (PostgreSQL Watcher):** Truy vấn định kỳ góc nhìn hệ thống `pg_locks` / `pg_stat_activity` thông qua `monitor/pg_watcher.py` để dựng đồ thị chờ giữa các giao dịch (transaction) và cảnh báo bế tắc.

---

## Các thuật toán chính

| Bài toán | Cách làm và phạm vi bảo đảm |
| :--- | :--- |
| **Phát hiện chu trình & SCC (T1, T2)** | DFS ba màu tìm chu trình và thuật toán Tarjan liệt kê thành phần liên thông mạnh trong thời gian tuyến tính $\mathcal{O}(\Vert{}V\Vert{} + \Vert{}E\Vert{})$. Với tài nguyên một thể hiện, bế tắc tương đương với tồn tại chu trình trong đồ thị chờ. |
| **Phát hiện chu trình gia tăng (T3)** | Thuật toán duy trì thứ tự tô-pô động **Pearce–Kelly (2006)** khi thêm từng cung: chỉ tái sắp xếp cục bộ vùng bị ảnh hưởng $\Delta$ thay vì duyệt lại toàn đồ thị; độ phức tạp tổng cận $\mathcal{O}(m^{3/2})$ theo Bender et al. (2016). |
| **Định lý khóa theo thứ tự toàn phần (T4 / M6)** | Hình thức hóa và chứng minh đầy đủ trong **Lean 4** (`formal/LockOrdering.lean`, không dùng `sorry`, `admit` hay `axiom`): nếu mọi tiến trình xin khóa tăng ngặt theo một thứ tự toàn phần cố định trên tập tài nguyên thì đồ thị chờ không thể chứa chu trình. |
| **Tránh bế tắc đa thể hiện (T5)** | Thuật toán **Banker** kiểm tra trạng thái an toàn trong $\mathcal{O}(m n^2)$ với $n$ tiến trình và $m$ loại tài nguyên; bảo đảm từ trạng thái an toàn luôn tồn tại thứ tự hoàn thành mọi tiến trình. |
| **Chọn nạn nhân chi phí nhỏ nhất (T6)** | Với khóa độc quyền (bậc ra $\le 1$), mỗi SCC không tầm thường là một chu trình đơn nên tìm nạn nhân chi phí nhỏ nhất trong $\mathcal{O}(\Vert{}V\Vert{})$. Với khóa chia sẻ (bậc ra tùy ý), bài toán quy về Tập đỉnh phản hồi có trọng số (Weighted FVS, NP-khó theo Karp 1972) và được giải bằng cắt nhánh / xấp xỉ có đánh giá. |
| **Bế tắc phân tán (T7)** | Thuật toán **Chandy–Misra–Haas** (mô hình AND) truyền thông điệp thăm dò `(initiator, sender, receiver)`; bảo đảm phát hiện mọi bế tắc và không báo giả trên kênh truyền tin cậy. |
| **Mô hình OR & $p$-trong-$q$ (Mở rộng)** | Thuật toán **Bracha–Toueg (1987)** (`core/generalized_deadlock.py`) phát hiện nút thắt (knot) cho yêu cầu giải phóng tổng quát. |

---

## Kết quả thực nghiệm

Mọi số liệu đo hiệu năng (**N2**) được lặp 5 lần, thống kê bằng **Trung vị (Median)** và **Khoảng tứ phân vị (IQR)**, kết hợp phân tích điểm nóng bằng `cProfile`:

| Hạng mục đánh giá | Trước tối ưu (Baseline) | Sau tối ưu | Cải thiện |
| :--- | :--- | :--- | :--- |
| **`TrackedLock` (100 luồng × 500 ops) — Median (IQR)** | `0.0598s` (`0.0125s`) | `0.0329s` (`0.0092s`) | Giảm **45,0%** thời gian |
| **`TrackedLock` — Overhead so với `threading.Lock`** | `+109,20%` | **`+10,56%`** *(miền găng rỗng)* | Giảm gần **10×** |
| **`TrackedLock` — Thông lượng sự kiện** | `836.285` sự kiện/giây | **`1.518.807`** sự kiện/giây | Tăng **1,82×** (+81,6%) |
| **`TrackedLock` — Tổng lời gọi hàm (`cProfile`)** | `559.703` | `259.703` | Giảm **53,6%** |
| **`PearceKellyDAG` (10k đỉnh, 50k cung) — Median (IQR)** | `12.6338s` (`0.1488s`) | `11.5760s` (`0.2718s`) | Giảm **8,4%** thời gian |
| **`PearceKellyDAG` — Thông lượng chèn cung** | `3.958` cạnh/giây | **`4.319`** cạnh/giây | Tăng **9,1%** |

> **Ghi chú phạm vi đo:** Mức `+10,56%` của `TrackedLock` đo trên miền găng rỗng (`with lock: pass`) — kịch bản khắt khe nhất vì toàn bộ thời gian CPU chỉ tiêu tốn cho thao tác khóa. Trong tác vụ thực tế có xử lý trong miền găng, chi phí giám sát giảm xuống dưới 5% và vượt xa yêu cầu thông lượng $10^5$ sự kiện/giây của tiêu chí N2.

### Chất lượng kiểm thử (R3 & R9)

* **Unit, Integration & Property-based Testing (Hypothesis + NetworkX):** **37/37** ca kiểm thử đạt, **độ phủ nhánh 93%** trên toàn bộ `core/` và `monitor/` (khóa cứng ngưỡng tối thiểu `--cov-fail-under=85` trên CI).
* **Kiểm thử đột biến (`mutmut` trên `core/pearce_kelly.py`):** tiêu diệt **82/88** đột biến (**93,18%** tổng thể); sau khi phân loại và loại trừ 5 đột biến tương đương toán học (*equivalent mutants*), điểm đột biến hiệu dụng đạt **82/83 (98,80%)**.
* **Tích hợp liên tục (GitHub Actions):** tự động chạy 2 job độc lập `Verify Lean 4 Proofs` và `Lint, Typecheck & Test` trên mọi push và Pull Request vào `main`.

---

## Kiểm thử và tái lập

### Python (Lint, Typecheck, Coverage và Mutation Testing)

Từ thư mục gốc với môi trường ảo đã cài đặt:

```bash
pip install pytest pytest-cov hypothesis networkx ruff mypy mutmut

# Kiểm tra lint và kiểu tĩnh (0 lỗi)
ruff check core monitor tests benchmarks
mypy core monitor

# Chạy toàn bộ 37 ca kiểm thử kèm đo độ phủ nhánh (>= 85%)
PYTHONPATH=. pytest tests --cov=core --cov=monitor --cov-branch --cov-report=term-missing --cov-fail-under=85
```

Chạy lại kiểm thử đột biến trên `core/pearce_kelly.py` (cấu hình sẵn trong `pyproject.toml`):

```bash
mutmut run
mutmut results
```

*(Lưu ý: xóa thư mục tạm `mutants/` sau khi chạy `mutmut` để tránh trùng tên module khi gọi `pytest`.)*

### Tái lập thực nghiệm hiệu năng (Benchmark N2)

```bash
PYTHONPATH=. python benchmarks/bench_n2.py
```

### Kiểm chứng hình thức bằng Lean 4 (M6)

Cài đặt `elan` (toolchain Lean 4 bản `stable`), kiểm tra không chứa `sorry` / `admit` / `axiom` và biên dịch tệp chứng minh:

```bash
if grep -En "sorry|admit|\baxiom\b" formal/LockOrdering.lean; then exit 1; fi
lean formal/LockOrdering.lean
```

---

## Cấu trúc kho mã

| Thư mục / Tệp | Nội dung |
| :--- | :--- |
| `core/` | Lõi thuật toán tự cài đặt: `DirectedGraph` (DFS 3 màu, Tarjan), `PearceKellyDAG`, `Banker`, `CMH`, `Victim` và mô hình tổng quát `OR / p-of-q` |
| `monitor/` | Thư viện thu thập sự kiện khóa (`TrackedLock`, `TrackedRWLock`), phân tích tĩnh thứ tự khóa và bộ theo dõi PostgreSQL (`pg_watcher.py`) |
| `backend/` | Máy chủ FastAPI, luồng WebSocket đẩy trạng thái đồ thị chờ thời gian thực và trình chạy kịch bản mẫu (`demo_runner.py`) |
| `formal/` | Mô hình hóa và chứng minh hình thức Lean 4 (`LockOrdering.lean`) cho định lý khóa theo thứ tự toàn phần |
| `benchmarks/` | Tập lệnh đo hiệu năng lặp nhiều lần có Median/IQR và `cProfile` (`bench_n2.py`) |
| `tests/` | Bộ 37 ca kiểm thử đơn vị, kiểm thử thuộc tính Hypothesis (đối chứng `networkx`), kiểm thử tích hợp N1–N4 và API |
| `docs/` | Tài liệu kỹ thuật, chứng minh toán học và báo cáo thực nghiệm |
| `.github/workflows/ci.yml` | Quy trình CI/CD tự động kiểm chứng Lean 4, `ruff`, `mypy` và `pytest` khóa độ phủ nhánh $\ge 85\%$ |
| `pyproject.toml` | Cấu hình dự án, `mutmut` và `[[tool.mypy.overrides]]` cho phụ thuộc tùy chọn `psycopg` |
