-- Kho tĩnh: runtime CHỈ ĐỌC (bảo vệ thêm bằng CI test)
GRANT SELECT ON topics, concepts, knowledge_units, misconceptions,
                knowledge_cards, quiz_items TO app_runtime;

-- Dữ liệu phiên (KHÔNG cấp DELETE ON users cho app_runtime để tránh bug xóa nhầm tài khoản)
GRANT SELECT, INSERT, UPDATE ON users, families, classes, class_members, consents, ai_students,
  student_memory_items, sessions, turns, challenges, quiz_attempts,
  safety_events, reports TO app_runtime;
GRANT DELETE ON classes, class_members TO app_runtime; -- xóa lớp, rời lớp; buổi học và tiến độ của bé vẫn còn
GRANT SELECT, INSERT ON deletion_requests TO app_runtime; -- chỉ tạo yêu cầu 'pending'; worker app_owner xử lý UPDATE và DELETE users
GRANT INSERT, SELECT ON llm_usage TO app_runtime;
-- Bản nháp: runtime soạn và nhận quyết định của giáo viên, nhưng không ghi được vào kho tĩnh ở trên. Đưa bài vào kho là
-- việc của tiến trình phát hành (scripts/publish_lessons.py, role app_owner), sau khi kiểm toán lại.
GRANT SELECT, INSERT, UPDATE, DELETE ON source_documents, content_drafts TO app_runtime;
GRANT SELECT, INSERT, UPDATE ON bo_chats, chat_messages, app_settings TO app_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON bo_knowledge TO app_runtime;   -- bé cho Bơ quên một điều đã kể
GRANT SELECT, INSERT ON draft_reports TO app_runtime;
GRANT SELECT, INSERT ON bo_stars TO app_runtime;
GRANT SELECT, INSERT, UPDATE ON bo_items TO app_runtime;
