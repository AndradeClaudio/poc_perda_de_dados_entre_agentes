"""FastAPI app: rotas HTTP + WebSocket da PoC "telefone sem fio entre agentes"."""
from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import db, orchestrator, personas, render, schemas

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Telefone sem Fio entre Agentes de IA")

# Serve os vídeos exportados (ver POST /rounds/{id}/render) como arquivos estáticos.
app.mount("/renders", StaticFiles(directory=render.RENDERS_DIR), name="renders")

# CORS liberado para o frontend em dev (Vite costuma usar 5173, mas
# deixamos algumas portas comuns adicionais liberadas também).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    db.init_db()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/rounds", response_model=schemas.CriarRoundResponse)
async def criar_round(payload: schemas.CriarRoundRequest) -> schemas.CriarRoundResponse:
    """Cria uma rodada e escolhe os personagens dos agentes (sem executar a cadeia ainda).

    Os personagens são escolhidos com base na demanda (`personas.selecionar_personas`,
    que analisa o texto e escala quem faria sentido participar) -- essa
    análise acontece uma única vez aqui, fora do fluxo isolado de repasse
    entre agentes. A execução da cadeia em si acontece quando o cliente
    conecta no WebSocket /ws/rounds/{round_id}.
    """
    session = db.get_session()
    try:
        round_obj = db.Round(
            frase_original=payload.frase,
            num_agentes=payload.num_agentes,
            nivel_distorcao=payload.nivel_distorcao,
            status="criada",
        )
        session.add(round_obj)
        session.flush()  # obtém round_obj.id sem commitar ainda

        sorteadas = await personas.selecionar_personas(payload.frase, payload.num_agentes)
        agentes_criados = []
        for i, persona in enumerate(sorteadas, start=1):
            agente = db.Agent(
                round_id=round_obj.id,
                ordem=i,
                nome=persona.nome,
                personalidade=persona.personalidade,
                avatar=persona.avatar,
            )
            session.add(agente)
            agentes_criados.append(agente)

        session.commit()
        for agente in agentes_criados:
            session.refresh(agente)

        return schemas.CriarRoundResponse(
            round_id=round_obj.id,
            frase_original=round_obj.frase_original,
            num_agentes=round_obj.num_agentes,
            nivel_distorcao=round_obj.nivel_distorcao,
            agentes=[schemas.AgentOut.model_validate(a) for a in agentes_criados],
        )
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        session.close()


@app.get("/rounds", response_model=schemas.RoundListResponse)
def listar_rounds(skip: int = 0, limit: int = 20) -> schemas.RoundListResponse:
    session = db.get_session()
    try:
        total = session.query(db.Round).count()
        rounds = (
            session.query(db.Round)
            .order_by(db.Round.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        return schemas.RoundListResponse(
            total=total,
            items=[schemas.RoundSummaryOut.model_validate(r) for r in rounds],
        )
    finally:
        session.close()


@app.get("/rounds/{round_id}", response_model=schemas.RoundOut)
def obter_round(round_id: int) -> schemas.RoundOut:
    session = db.get_session()
    try:
        round_obj = session.get(db.Round, round_id)
        if round_obj is None:
            raise HTTPException(status_code=404, detail="Round não encontrado.")

        trilha = []
        for agente in round_obj.agents:
            ultima_mensagem = (
                session.query(db.Message)
                .filter(db.Message.agent_id == agente.id)
                .order_by(db.Message.id.desc())
                .first()
            )
            trilha.append(
                schemas.TrilhaItem(
                    agente=schemas.AgentOut.model_validate(agente),
                    mensagem=(
                        schemas.MessageOut.model_validate(ultima_mensagem)
                        if ultima_mensagem
                        else None
                    ),
                )
            )

        return schemas.RoundOut(
            id=round_obj.id,
            frase_original=round_obj.frase_original,
            frase_final=round_obj.frase_final,
            num_agentes=round_obj.num_agentes,
            nivel_distorcao=round_obj.nivel_distorcao,
            status=round_obj.status,
            criado_em=round_obj.criado_em,
            trilha=trilha,
        )
    finally:
        session.close()


@app.post("/rounds/{round_id}/render", response_model=schemas.RenderResponse)
async def renderizar_round(round_id: int) -> schemas.RenderResponse:
    """Exporta o vídeo final (.mp4) de uma rodada já concluída.

    Dispara `frontend/remotion-render/render.mjs` como subprocesso (ver
    `render.py`), que reconstrói a trilha completa e renderiza a mesma
    composição usada no Player ao vivo, com timing ajustado para leitura
    (proporcional ao tamanho de cada mensagem). Reaproveita o vídeo se a
    rodada já tiver sido renderizada antes.
    """
    session = db.get_session()
    try:
        round_obj = session.get(db.Round, round_id)
        if round_obj is None:
            raise HTTPException(status_code=404, detail="Round não encontrado.")
        if round_obj.status != "concluida":
            raise HTTPException(
                status_code=409,
                detail="Só é possível exportar vídeo de uma rodada já concluída.",
            )
    finally:
        session.close()

    try:
        await render.renderizar_video(round_id)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return schemas.RenderResponse(video_url=f"/renders/{round_id}.mp4")


@app.websocket("/ws/rounds/{round_id}")
async def ws_round(websocket: WebSocket, round_id: int) -> None:
    await websocket.accept()

    # Confere que o round existe antes de iniciar a execução.
    session = db.get_session()
    try:
        round_obj = session.get(db.Round, round_id)
        if round_obj is None:
            await websocket.send_json(
                {"type": "error", "detail": f"Round {round_id} não encontrado."}
            )
            await websocket.close()
            return
    finally:
        session.close()

    async def emit(event: dict) -> None:
        await websocket.send_json(event)

    try:
        await orchestrator.executar_round(round_id, emit)
    except WebSocketDisconnect:
        logger.info("Cliente desconectou do WS da round %s antes do fim.", round_id)
        return
    except Exception as exc:  # noqa: BLE001
        logger.exception("Erro inesperado ao executar round %s", round_id)
        try:
            await websocket.send_json({"type": "error", "detail": str(exc)})
        except Exception:  # noqa: BLE001
            pass
    finally:
        try:
            await websocket.close()
        except Exception:  # noqa: BLE001
            pass
