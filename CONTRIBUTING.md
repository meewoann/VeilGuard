# Quy tắc đóng góp (git)

> Trong repo này nhánh chính tên là `master`. Mọi chỗ ghi `main` dưới đây đều là `master`.

## Nhánh
- `main` luôn chạy và demo được. **Không commit thẳng lên main.**
- Mỗi việc một nhánh tách từ main:
  - `feat/…` tính năng
  - `fix/…` sửa lỗi
  - `perf/…` tối ưu hiệu năng
  - `exp/…` thử nghiệm, có thể bỏ
  - `chore/…` việc vặt, cấu hình
- Chỉ merge vào main khi **test pass và eval không tụt** (`make test`, `.venv/bin/python backend/scripts/eval_layers.py`). Merge bằng `git merge --no-ff`.

## Commit
- Theo Conventional Commits: `<type>(<scope>): <mô tả ≤72 ký tự>`. Thân commit ghi lý do, và số đo nếu có.
  - type: `feat` | `fix` | `perf` | `refactor` | `test` | `docs` | `chore` | `exp`
  - Ví dụ: `perf(llm): tắt thinking mode, 17.2s → 9.8s, recall giữ nguyên`
- Mỗi commit chỉ chứa một thay đổi logic. `git add` từng file cụ thể (không `git add .` / `-A`).
- Không commit secret, model, dataset lớn, log (xem `.gitignore`).

## Cấm
- `git push` khi chưa được người dùng đồng ý. Remote `origin` = GitHub `meewoann/VeilGuard` (public), chỉ push `master`.
- Force push, `git reset --hard` hay rebase trên main.
- Xoá nhánh hoặc tag.
- `git clean -fd`.
