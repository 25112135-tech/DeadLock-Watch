# Chương 4. Thuật toán, Chứng minh & Kiểm chứng hình thức

## T1. Điều kiện cần và đủ của bế tắc (tài nguyên 1 thể hiện)
- **Giả thiết:** Mỗi loại tài nguyên có đúng 1 thể hiện, giữ không thu hồi cho tới khi hoàn tất.
- **($\Leftarrow$)** Chu trình $P_{i_1} \to P_{i_2} \to \dots \to P_{i_k} \to P_{i_1}$ gây chờ vô hạn.
- **($\Rightarrow$)** Tập đỉnh bị chặn hữu hạn $S \ne \emptyset$ có bậc ra $\ge 1 \implies$ tồn tại chu trình (Dirichlet).
- **Độ phức tạp & nguồn:** $\mathcal{O}(|P|+|R|+|E|)$; Coffman, Elphick & Shoshani (1971).

## T2. DFS 3 màu và Tarjan SCC
- **Bất biến DFS:** Có chu trình $\iff$ gặp cung ngược $(u, v)$ với $v$ màu `GRAY`.
- **Bất biến Tarjan:** `lowlink[u] == disc[u]` $\iff$ $u$ là gốc một SCC.
- **Độ phức tạp & nguồn:** $\mathcal{O}(|V|+|E|)$; Tarjan (1972).

## T3. Phát hiện chu trình gia tăng Pearce–Kelly (2006)
- **Bất biến thứ tự tô-pô:** $\forall (u, v) \in E: \text{ord}[u] < \text{ord}[v]$.
- **Chứng minh nhánh nhanh & tái sắp xếp $\delta_B, \delta_F$ trên $\Delta = [\text{ord}[y], \text{ord}[x]]$.**
- **Độ phức tạp & nguồn:** $\mathcal{O}(m^{3/2})$ cho $m$ lần chèn; Bender et al. (2016).

## T4. Giao thức Lock Ordering (Havender) & Liên hệ Lean 4
- **Hàm hạng:** $\text{threadRank}(t) = \max\{\text{rank}(l) : t \text{ giữ } l\}$.
- **Mâu thuẫn nếu có chu trình:** $\text{threadRank}(u) < \text{threadRank}(u)$.
- **Định lý đã kiểm chứng trong `formal/LockOrdering.lean`:** (liệt kê tên định lý + kết quả `#print axioms`).

## T5. Thuật toán Banker
- **Bất biến bảo toàn:** `Alloc + Need = Max`, `Avail + Sum(Alloc) = Total`.
- **Tính đúng của chọn tham lam:** dựa trên tính đơn điệu `Work' = Work + Alloc[j] >= Work`.
- **Độ phức tạp:** $\mathcal{O}(mn^2)$.

## T6. Chọn nạn nhân (khóa độc quyền vs. chia sẻ)
- **Khóa độc quyền (bậc ra $\le 1$):** các SCC không tầm thường là chu trình đơn rời nhau, giải $\mathcal{O}(|V|+|E|)$.
- **Khóa chia sẻ (NP-khó):** quy dẫn từ Weighted DFVS; Karp (1972).

## T7. Chandy–Misra–Haas (AND) & Mở rộng OR / p-trong-q
- **Chứng minh không bỏ sót & không báo giả** (kênh tin cậy, không hủy tự phát); tối đa $|E|$ thông điệp; Chandy, Misra & Haas (1983).
- **Mở rộng:** phát hiện nút thắt (*knot*) và giao thức 2 pha Bracha & Toueg (1987).
