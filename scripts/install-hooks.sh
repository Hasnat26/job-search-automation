#!/bin/sh
# Installs a pre-commit hook that blocks personal data from being committed.
set -e
hook="$(git rev-parse --git-path hooks/pre-commit)"
printf '#!/bin/sh\npython3 scripts/privacy_check.py --staged\n' > "$hook"
chmod +x "$hook"
echo "pre-commit privacy hook installed"
