#!/usr/bin/env bash
# Опубликовать собранное: catalog.bin и held.json — одним коммитом.
set -euo pipefail

# Имя нужно и pull --rebase: на сервере GitHub у git своего нет.
export GIT_AUTHOR_NAME='github-actions[bot]' GIT_AUTHOR_EMAIL='41898282+github-actions[bot]@users.noreply.github.com'
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"

git add catalog.bin held.json
git commit -m 'Свежие данные каталога' -m "$(cat report.md)"
# Пока робот работал, в main могли поправить подборки.
git pull --rebase origin main
git push origin HEAD:main
