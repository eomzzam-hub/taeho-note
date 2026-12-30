#!/usr/bin/env bash
# 태호의 생각노트 — GitHub Pages 저장소로 push 도우미
# 사용법:  bash deploy.sh https://github.com/eomzzam-hub/taeho-note.git
#   · GitHub에서 저장소(taeho-note)를 먼저 만든 뒤 이 스크립트를 실행하세요.
#   · push 후 GitHub 저장소 → Settings → Pages → Branch: main / (root) 로 켜면
#     https://<아이디>.github.io/taeho-note/ 에서 열립니다.
set -euo pipefail
REPO="${1:-}"
if [ -z "$REPO" ]; then
  echo "사용법: bash deploy.sh https://github.com/eomzzam-hub/taeho-note.git"
  exit 1
fi
cd "$(dirname "$0")"
if [ ! -d .git ]; then
  git init -b main
fi
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$REPO"
else
  git remote add origin "$REPO"
fi
git add -A
git commit -m "태호의 생각노트 PWA v1.0" || echo "(커밋할 변경 없음)"
git push -u origin main
echo "완료! GitHub 저장소 Settings → Pages → Branch: main / (root) 를 켜 주세요."
