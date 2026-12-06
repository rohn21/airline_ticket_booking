#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_ROOT"

if [ -f "/opt/PycharmProjects/PythonProjects/django_projects/env/bin/activate" ]; then
    source /opt/PycharmProjects/PythonProjects/django_projects/env/bin/activate
fi

echo "========================================================"
echo "🚀 Running Airline Booking System Comprehensive Test Suite"
echo "========================================================"

python manage.py test core accounts flights bookings notifications tickets tests --settings=config.settings.test "$@"
