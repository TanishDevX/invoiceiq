#!/usr/bin/env bash
set -e

echo "=== Building InvoiceIQ Frontend ==="
cd frontend
npm ci
npm run build
echo "=== Frontend build completed successfully ==="
