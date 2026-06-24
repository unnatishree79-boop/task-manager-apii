#!/usr/bin/env bash
# Build step for Render/Railway. Installs deps, collects static files, and
# applies migrations. Make executable: chmod +x build.sh
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
