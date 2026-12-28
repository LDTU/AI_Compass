#!/usr/bin/env bash
# Thử cả đường đi của một tài liệu trên hệ thống đang chạy: tải PDF, soạn (LLM giả lập), duyệt, phát hành, ghi YAML.
#   TEACHER_INVITE_CODE=... bash scripts/smoke_lessons.sh http://localhost:3000/v1
set -euo pipefail
cd "$(dirname "$0")/.."
api=$1; code=${TEACHER_INVITE_CODE:-THU}
json() { curl -fsS -H "Content-Type: application/json" -H "Authorization: Bearer ${token:-}" "$@"; }
token=$(json "$api/auth/register" -d "{\"role\":\"teacher\",\"login_id\":\"thu-$RANDOM$RANDOM@example.com\",\"password\":\"mat-khau-1\",\"nickname\":\"Thử\",\"teacher_invite_code\":\"$code\"}" | jq -r .access_token)
doc=$(curl -fsS -H "Authorization: Bearer $token" "$api/documents" -F file=@api/tests/fixtures/giao-trinh-mau.pdf \
  -F grade=3 -F textbook_series=khac -F rights_confirmed=true | jq -r .document_id)
draft=$(json "$api/documents/$doc/drafts" -d '{"page_from":3,"page_to":4}' | jq -r .draft_id)
until_status() {
  for _ in $(seq 60); do
    state=$(json "$api/drafts/$draft"); now=$(jq -r .status <<<"$state")
    [ "$now" = "$1" ] && return
    sleep 1
  done
  echo "Chờ '$1' nhưng bản nháp đang ở '$now'"; exit 1
}
until_status pending_review
json "$api/drafts/$draft/approve" -d "$(jq '{updated_at, parts_checked: [range(1; (.draft.parts | length) + 1)]}' <<<"$state")" > /dev/null
until_status published
grep -l "teacher_approved: true" content/tai-len/*/concepts.yaml
json "$api/topics" | jq -e '[.topics[] | select(.from_teacher)] | length == 1' > /dev/null
echo "Được: PDF → bài học đã phát hành"
