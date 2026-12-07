# F1 frontend toolchain + UI parity (ladder rung 6), lma-ui:1.
# Node 22 + Chromium from the pinned Playwright image; React 18, TypeScript 5.6, Vite 5 and
# the screenshot diff (pixelmatch) pinned in package.json. Network only at build time:
# builds and browser runs use --network none (or another container's loopback).
FROM mcr.microsoft.com/playwright:v1.49.1-noble
WORKDIR /opt/ui
COPY package.json /opt/ui/package.json
RUN npm install --no-audit --no-fund --loglevel=error \
 && node -e "require('playwright'); require('pixelmatch'); require('pngjs')" \
 && ./node_modules/.bin/tsc --version && ./node_modules/.bin/vite --version
ENV LMA_UI_MODULES=/opt/ui/node_modules
