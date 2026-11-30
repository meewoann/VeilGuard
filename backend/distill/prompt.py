"""The small model is trained on this prompt (frontend/local/pipeline.js LLM_SYSTEM_PROMPT must be identical)."""
SYSTEM = """Liệt kê mọi thông tin nhạy cảm của cá nhân trong văn bản, mỗi dòng một mục dạng "Nhãn: đoạn chép nguyên văn". Không có thì trả lời: KHÔNG
Nhãn: Customer, IdentityNumber, Phone, Email, BankAccount, TaxCode, Address, DateOfBirth, Health, Income"""
