from __future__ import annotations


class Banker:
    def __init__(
        self,
        available: list[int],
        max_need: list[list[int]],
        allocation: list[list[int]],
    ) -> None:
        self.m = len(available)
        self.n = len(max_need)
        if len(allocation) != self.n:
            raise ValueError("Số dòng allocation phải bằng số dòng max_need")

        self.available = list(available)
        self.max_need = [list(row) for row in max_need]
        self.allocation = [list(row) for row in allocation]
        self.need: list[list[int]] = []

        for i in range(self.n):
            if len(self.max_need[i]) != self.m or len(self.allocation[i]) != self.m:
                raise ValueError("Kích thước cột không khớp số loại tài nguyên")
            row_need = [self.max_need[i][j] - self.allocation[i][j] for j in range(self.m)]
            if any(x < 0 for x in row_need):
                raise ValueError(f"Tiến trình {i} có allocation lớn hơn max_need")
            self.need.append(row_need)

    def is_safe(self) -> tuple[bool, list[int]]:
        """Kiểm tra trạng thái an toàn trong O(m * n^2)."""
        work = list(self.available)
        finish = [False] * self.n
        safe_seq: list[int] = []

        while len(safe_seq) < self.n:
            progressed = False
            for i in range(self.n):
                if not finish[i] and all(self.need[i][j] <= work[j] for j in range(self.m)):
                    for j in range(self.m):
                        work[j] += self.allocation[i][j]
                    finish[i] = True
                    safe_seq.append(i)
                    progressed = True
            if not progressed:
                return False, []
        return True, safe_seq

    def request(self, pid: int, req: list[int]) -> tuple[bool, str, list[int]]:
        """Xử lý yêu cầu tài nguyên; tự hoãn nếu dẫn tới trạng thái không an toàn."""
        if not (0 <= pid < self.n) or len(req) != self.m:
            raise ValueError("pid hoặc kích thước req không hợp lệ")
        if any(x < 0 for x in req):
            raise ValueError("Yêu cầu tài nguyên không được âm")
        if any(req[j] > self.need[pid][j] for j in range(self.m)):
            return False, "exceeds_max_need", []
        if any(req[j] > self.available[j] for j in range(self.m)):
            return False, "insufficient_available", []

        for j in range(self.m):
            self.available[j] -= req[j]
            self.allocation[pid][j] += req[j]
            self.need[pid][j] -= req[j]

        safe, seq = self.is_safe()
        if safe:
            return True, "granted", seq

        for j in range(self.m):
            self.available[j] += req[j]
            self.allocation[pid][j] -= req[j]
            self.need[pid][j] += req[j]
        return False, "unsafe_postponed", []