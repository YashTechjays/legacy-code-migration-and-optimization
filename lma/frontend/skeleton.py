# ruff: noqa: E501
"""The F1 output repo skeleton: React 18 + TypeScript (strict) built by Vite, plus a small
FastAPI app that serves the built pages at their legacy routes and the page data API.

The agent writes only src/, server/routes/ and index.html (and copies static assets into
public/ through a tool). The toolchain files below are ours and stay fixed, so the strict
type check cannot be switched off from inside the port.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from lma.migrate.workspace import git

FIXED = {
    "package.json": """{
  "name": "f1-react-port",
  "private": true,
  "type": "module",
  "scripts": {"typecheck": "tsc --noEmit -p tsconfig.json", "build": "vite build"},
  "dependencies": {"react": "18.3.1", "react-dom": "18.3.1"},
  "devDependencies": {
    "@types/react": "18.3.12", "@types/react-dom": "18.3.1",
    "@vitejs/plugin-react": "4.3.4", "typescript": "5.6.3", "vite": "5.4.11"
  }
}
""",
    "tsconfig.json": """{
  "compilerOptions": {
    "target": "ES2020",
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "Bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noEmit": true,
    "isolatedModules": true,
    "skipLibCheck": true,
    "noFallthroughCasesInSwitch": true,
    "types": []
  },
  "include": ["src"]
}
""",
    "vite.config.ts": """import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Built assets go under /_f1/ so they never collide with legacy asset paths.
export default defineConfig({ plugins: [react()], build: { assetsDir: "_f1" } });
""",
    "src/main.tsx": """// Fixed entry: renders the page registered for the current legacy route (src/pages).
import { createRoot } from "react-dom/client";
import { pages } from "./pages";

const path = window.location.pathname;
const Page = pages[path] ?? pages[path.replace(/\\/+$/, "") || "/"];
const el = document.getElementById("root");
if (el) {
  createRoot(el).render(Page ? <Page /> : <p>Not migrated: {path}</p>);
}
""",
    "server/__init__.py": "",
    "server/main.py": '''"""Serves the built React app (dist/) at every legacy page route, static assets, and the
page data API (server/routes/*.py, each exporting `router`, paths under /api/f1/)."""

import importlib
import os
import pkgutil
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response

from server import routes

DIST = Path(os.environ.get("F1_DIST", Path(__file__).resolve().parents[1] / "dist")).resolve()
app = FastAPI(title="F1 pages + page data API")
for _m in pkgutil.iter_modules(routes.__path__):
    _mod = importlib.import_module(f"server.routes.{_m.name}")
    if hasattr(_mod, "router"):
        app.include_router(_mod.router)


@app.api_route("/{path:path}", methods=["GET", "HEAD"])
def static_or_page(path: str) -> Response:
    f = (DIST / path).resolve()
    if path and DIST in f.parents and f.is_file():
        return FileResponse(f)
    if path.startswith("api/"):
        return Response(status_code=404)
    return FileResponse(DIST / "index.html", media_type="text/html")
''',
    "server/db.py": '''"""Database engine: the same database the legacy app uses (DATABASE_URL). Read-only use."""

import os

from sqlalchemy import create_engine

engine = create_engine(os.environ.get("DATABASE_URL", "sqlite://"), pool_pre_ping=True)
''',
    "server/requirements.txt": "fastapi==0.115.6\nuvicorn==0.34.0\nsqlalchemy==2.0.36\n"
    "pymysql==1.1.1\n",
    ".gitignore": "node_modules/\ndist/\n__pycache__/\n*.pyc\n",
}

EDITABLE_START = {
    "index.html": """<!doctype html>
<html>
  <head>
    <meta charset="utf-8" />
    <title></title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/src/main.tsx"></script>
  </body>
</html>
""",
    "src/pages/index.ts": """// Page registry: legacy route -> page component. One entry per migrated page.
import type { ComponentType } from "react";

export const pages: Record<string, ComponentType> = {};
""",
    "server/routes/__init__.py": '"""Page data API: one module per page, exporting `router`."""\n',
}


def fixed_hashes(root: Path) -> dict[str, str]:
    return {
        rel: hashlib.sha256((root / rel).read_bytes()).hexdigest()
        if (root / rel).is_file()
        else "missing"
        for rel in FIXED
    }


def changed_fixed(root: Path) -> list[str]:
    """Toolchain files that no longer match the skeleton (the agent cannot write them; this
    catches anything else that did)."""
    want = {rel: hashlib.sha256(t.encode()).hexdigest() for rel, t in FIXED.items()}
    have = fixed_hashes(root)
    return sorted(rel for rel in FIXED if want[rel] != have[rel])


def init_output_repo(root: Path, title: str) -> Path:
    root = root.resolve()
    if (root / ".git").exists():
        return root
    root.mkdir(parents=True, exist_ok=True)
    for rel, text in {**FIXED, **EDITABLE_START}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    (root / "public").mkdir(exist_ok=True)
    (root / "public" / ".gitkeep").write_text("")
    git(["init", "-q", "-b", "main"], root)
    git(["config", "user.name", "lma migration agent"], root)
    git(["config", "user.email", "lma@localhost"], root)
    git(["add", "-A"], root)
    git(["commit", "-q", "-m", f"skeleton: React + TypeScript target for {title} (F1)"], root)
    return root
