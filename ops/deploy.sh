#!/usr/bin/env bash
set -euo pipefail
cd /opt/campus
exec 9>/opt/campus/.deploy.lock
flock -n 9 || { echo "Another deployment is running"; exit 1; }
revision=$1
[[ $revision =~ ^[0-9a-f]{40}$ ]]
git fetch origin main
git merge-base --is-ancestor "$revision" origin/main
previous=$(git rev-parse HEAD)
git checkout --detach "$revision"
if docker compose up -d --build --wait --wait-timeout 180 && curl -fsS http://127.0.0.1:3000/ready; then
  echo "Verified revision $revision"
else
  git checkout --detach "$previous"
  docker compose up -d --build --wait --wait-timeout 180
  exit 1
fi
