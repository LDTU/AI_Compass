# Bài soạn từ tài liệu giáo viên tải lên

`scripts/publish_lessons.py` ghi vào đây bốn file YAML cho mỗi bài giáo viên đã duyệt, cùng khuôn với các chủ đề khác
trong `content/`. Các thư mục bài học không đưa lên git: chúng là của từng giáo viên và chỉ lớp của giáo viên đó thấy.

Muốn đưa một bài vào thư viện chung: chép thư mục ra `content/<tên-chủ-đề>/`, đổi `teacher_approved` về `false`, đổi các
mã có `gv…`, rồi làm theo quy trình duyệt nội dung trong plan §11.9. Soạn thẳng cho thư viện chung thì dùng
`scripts/import_pdf.py`.
