"""Renderização do vídeo final de uma rodada (Remotion, via subprocesso Node).

A composição Remotion mora no projeto frontend (`frontend/remotion-render/`)
-- este módulo só dispara `render.mjs` como subprocesso e aguarda o .mp4 ser
gerado. Esse script Node busca os dados da rodada de volta no próprio
backend (GET /rounds/{id}), então o backend precisa estar acessível a partir
de si mesmo (`RENDER_API_BASE_URL`, default http://127.0.0.1:8000).
"""
from __future__ import annotations

import asyncio
import logging
import os

logger = logging.getLogger(__name__)

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)
FRONTEND_DIR = os.path.join(PROJECT_ROOT, "frontend")
RENDER_SCRIPT = os.path.join(FRONTEND_DIR, "remotion-render", "render.mjs")

RENDERS_DIR = os.path.join(BACKEND_DIR, "renders")
os.makedirs(RENDERS_DIR, exist_ok=True)

RENDER_API_BASE_URL = os.getenv("RENDER_API_BASE_URL", "http://127.0.0.1:8000")
RENDER_TIMEOUT_SECONDS = int(os.getenv("RENDER_TIMEOUT_SECONDS", "600"))

# Evita renderizar a mesma rodada duas vezes em paralelo se o usuário clicar
# "exportar" mais de uma vez antes da primeira renderização terminar.
_locks: dict[int, asyncio.Lock] = {}


def output_path(round_id: int) -> str:
    return os.path.join(RENDERS_DIR, f"{round_id}.mp4")


def _lock_for(round_id: int) -> asyncio.Lock:
    lock = _locks.get(round_id)
    if lock is None:
        lock = asyncio.Lock()
        _locks[round_id] = lock
    return lock


async def renderizar_video(round_id: int) -> str:
    """Renderiza (ou reaproveita, se já existir) o vídeo de uma rodada concluída.

    Retorna o caminho do .mp4 gerado. Lança RuntimeError se o subprocesso
    Node falhar ou não terminar dentro de `RENDER_TIMEOUT_SECONDS`.
    """
    caminho = output_path(round_id)

    async with _lock_for(round_id):
        if os.path.exists(caminho):
            logger.info("Vídeo da round %s já existe, reaproveitando.", round_id)
            return caminho

        if not os.path.isfile(RENDER_SCRIPT):
            raise RuntimeError(
                f"Script de render não encontrado em {RENDER_SCRIPT}. "
                "Rode `npm install` em frontend/ (ver README)."
            )

        comando = [
            "node",
            RENDER_SCRIPT,
            str(round_id),
            caminho,
            RENDER_API_BASE_URL,
        ]
        logger.info("Renderizando vídeo da round %s: %s", round_id, " ".join(comando))

        try:
            processo = await asyncio.create_subprocess_exec(
                *comando,
                cwd=FRONTEND_DIR,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except FileNotFoundError as exc:
            raise RuntimeError(
                "Node.js não encontrado no PATH do backend -- necessário para "
                "renderizar o vídeo (ver README)."
            ) from exc

        try:
            stdout, _ = await asyncio.wait_for(
                processo.communicate(), timeout=RENDER_TIMEOUT_SECONDS
            )
        except asyncio.TimeoutError as exc:
            processo.kill()
            await processo.wait()
            raise RuntimeError(
                f"Renderização da round {round_id} excedeu "
                f"{RENDER_TIMEOUT_SECONDS}s e foi cancelada."
            ) from exc

        log = stdout.decode("utf-8", errors="replace") if stdout else ""
        if processo.returncode != 0 or not os.path.exists(caminho):
            logger.error("Falha ao renderizar vídeo da round %s:\n%s", round_id, log)
            raise RuntimeError(
                "Falha ao renderizar o vídeo -- ver logs do backend para detalhes."
            )

        logger.info("Vídeo da round %s gerado com sucesso em %s.", round_id, caminho)
        return caminho
