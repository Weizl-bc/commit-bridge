#!/bin/sh
set -eu
cd "$(dirname "$0")"
npm run build
python3 scripts/manage.py restart
