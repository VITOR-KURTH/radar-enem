#!/bin/sh
# Ativa os hooks versionados em .githooks/ (pre-commit com gitleaks).
# Rodar uma vez em cada clone:  sh scripts/instalar-hooks.sh
git config core.hooksPath .githooks
chmod +x .githooks/pre-commit
echo "Hooks ativos: $(git config core.hooksPath)"
