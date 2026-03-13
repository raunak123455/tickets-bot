#!/usr/bin/env bash
# Generate a combined CA bundle for corporate networks (macOS only).
# Merges system Keychain certs with certifi's bundle.
# Usage: bash scripts/generate_ca_bundle.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$SCRIPT_DIR/ca_bundle.pem"

echo "Exporting system certificates..."
security find-certificate -a -p /Library/Keychains/System.keychain > /tmp/_sys_certs.pem 2>/dev/null || true
security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain >> /tmp/_sys_certs.pem 2>/dev/null || true

python3 -c "
import certifi, pathlib
certifi_certs = pathlib.Path(certifi.where()).read_text()
system_certs = pathlib.Path('/tmp/_sys_certs.pem').read_text()
pathlib.Path('$OUT').write_text(certifi_certs + '\n' + system_certs)
print(f'CA bundle written to $OUT')
"

rm -f /tmp/_sys_certs.pem
echo "Done. Set CA_BUNDLE=ca_bundle.pem in your .env file."
