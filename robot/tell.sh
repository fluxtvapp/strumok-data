#!/usr/bin/env bash
# Одно обращение на все беды: открыть, дополнить, когда слова изменились, закрыть, когда всё наладилось.
# Ждёт GH_TOKEN, RUN (адрес запуска) и OUTCOME (success — запуск дошёл до конца).
set -euo pipefail

title="Робот просит внимания"
number=$(gh issue list --state open --search "in:title \"$title\" author:app/github-actions" --json number,title \
    --jq "[.[] | select(.title == \"$title\")][0].number // empty")

problems=""
if [ -f report.md ]; then problems=$(sed -n '/^Требуют внимания:$/,/^Файл /p' report.md | grep '^- ' || true); fi
if [ "$OUTCOME" != success ] && [ -z "$problems" ]; then problems="- Запуск оборвался, файл прежний. Подробности — в журнале запуска."; fi

if [ -z "$problems" ]; then
    if [ -n "$number" ]; then gh issue close "$number" --comment "Всё наладилось: $RUN"; fi
    exit 0
fi
if [ -z "$number" ]; then
    gh issue create --title "$title" --body "$problems

Запуск: $RUN"
    exit 0
fi
before=$(gh issue view "$number" --json body,comments --jq '[.body, (.comments[].body)] | last' | grep '^- ' || true)
if [ "$before" != "$problems" ]; then gh issue comment "$number" --body "$problems

Запуск: $RUN"; fi
