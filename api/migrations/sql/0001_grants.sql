-- Kho tĩnh: runtime CHỈ ĐỌC (bảo vệ thêm bằng CI test)
GRANT SELECT ON topics, concepts, knowledge_units, misconceptions,
                knowledge_cards, quiz_items TO app_runtime;

-- Dữ liệu phiên (KHÔNG cấp DELETE ON users cho app_runtime để tránh bug xóa nhầm tài khoản)
GRANT SELECT, INSERT, UPDATE ON users, families, classes, class_members, consents, ai_students,
  student_memory_items, sessions, turns, challenges, quiz_attempts,
  safety_events, reports TO app_runtime;
GRANT SELECT, INSERT ON deletion_requests TO app_runtime; -- chỉ tạo yêu cầu 'pending'; worker app_owner xử lý UPDATE và DELETE users
GRANT INSERT, SELECT ON llm_usage TO app_runtime;
