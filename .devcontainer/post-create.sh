#!/usr/bin/env bash
set -euo pipefail

echo "==> Installing uv"
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

echo "==> Installing lefthook and just"
curl -1sLf 'https://dl.cloudsmith.io/public/evilmartians/lefthook/setup.deb.sh' | sudo -E bash
sudo apt-get install -y lefthook just

echo "==> Setting up API"
cd api
uv sync --group dev
cd ..

echo "==> Setting up UI"
cd ui
# Node 25 no longer bundles corepack; --force for the reason ui/Dockerfile gives.
npm install -g --force corepack@latest
corepack enable
pnpm install
npx playwright install --with-deps chromium
cd ..

echo "==> Installing git hooks"
lefthook install

echo "==> Ready!"
