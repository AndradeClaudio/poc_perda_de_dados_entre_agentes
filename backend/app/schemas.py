"""Schemas Pydantic para requests/responses HTTP e eventos do WebSocket."""
from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

NivelDistorcao = Literal["fiel", "neutro", "criativo"]


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------
class CriarRoundRequest(BaseModel):
    frase: str = Field(..., min_length=1, max_length=500)
    num_agentes: int = Field(..., ge=2, le=8)
    nivel_distorcao: NivelDistorcao = "neutro"


# ---------------------------------------------------------------------------
# Responses HTTP
# ---------------------------------------------------------------------------
class AgentOut(BaseModel):
    id: int
    ordem: int
    nome: str
    personalidade: str
    avatar: str | None = None

    model_config = {"from_attributes": True}


class CriarRoundResponse(BaseModel):
    round_id: int
    frase_original: str
    num_agentes: int
    nivel_distorcao: NivelDistorcao
    agentes: list[AgentOut]


class MessageOut(BaseModel):
    id: int
    agent_id: int
    frase_recebida: str
    frase_enviada: str | None = None
    erro: str | None = None
    criado_em: dt.datetime

    model_config = {"from_attributes": True}


class TrilhaItem(BaseModel):
    agente: AgentOut
    mensagem: MessageOut | None = None


class RoundOut(BaseModel):
    id: int
    frase_original: str
    frase_final: str | None = None
    num_agentes: int
    nivel_distorcao: NivelDistorcao
    status: str
    criado_em: dt.datetime
    trilha: list[TrilhaItem]


class RoundSummaryOut(BaseModel):
    id: int
    frase_original: str
    frase_final: str | None = None
    num_agentes: int
    nivel_distorcao: NivelDistorcao
    status: str
    criado_em: dt.datetime

    model_config = {"from_attributes": True}


class RoundListResponse(BaseModel):
    total: int
    items: list[RoundSummaryOut]


class RenderResponse(BaseModel):
    video_url: str


# ---------------------------------------------------------------------------
# Eventos do WebSocket (documentação/tipagem; enviados como dicts JSON)
# ---------------------------------------------------------------------------
class EventoAgentCreated(BaseModel):
    type: Literal["agent_created"] = "agent_created"
    agent_id: int
    ordem: int
    nome: str
    personalidade: str
    avatar: str | None = None


class EventoAgentReceiving(BaseModel):
    type: Literal["agent_receiving"] = "agent_receiving"
    agent_id: int
    ordem: int
    frase_recebida: str


class EventoAgentThinking(BaseModel):
    type: Literal["agent_thinking"] = "agent_thinking"
    agent_id: int
    ordem: int


class EventoAgentSent(BaseModel):
    type: Literal["agent_sent"] = "agent_sent"
    agent_id: int
    ordem: int
    frase_enviada: str


class EventoAgentError(BaseModel):
    type: Literal["agent_error"] = "agent_error"
    agent_id: int
    ordem: int
    erro: str


class EventoRoundCompleted(BaseModel):
    type: Literal["round_completed"] = "round_completed"
    round_id: int
    frase_original: str
    frase_final: str
    trilha: list[TrilhaItem]
