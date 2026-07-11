"""Orquestrador da cadeia de agentes: uma demanda de trabalho passando por
uma cadeia de profissionais até chegar em quem vai executá-la (o último
agente da cadeia), no espírito do jogo do telefone sem fio.

Este módulo é o único lugar que enxerga a frase original e o histórico
completo da rodada. Ele decide, a cada passo, exatamente o que repassar
para `llm.chamar_llm` -- e SEMPRE repassa apenas a frase recebida do agente
anterior + a personalidade/instrução do agente atual. Nenhum agente jamais
recebe a frase original, o histórico de outros agentes, sua posição na
cadeia ou o nome/personalidade de quem veio antes.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

from sqlalchemy.orm import Session

from . import db, llm

logger = logging.getLogger(__name__)

EmitFn = Callable[[dict], Awaitable[None]]

# Pequenas pausas entre etapas para dar ritmo visual à animação no frontend.
PAUSA_CURTA = 0.4
PAUSA_MEDIA = 0.6
PAUSA_LONGA = 0.8

INSTRUCOES_DISTORCAO = {
    "fiel": (
        "Repasse a demanda adiante fazendo o MÁXIMO possível para não "
        "distorcer nada: preserve literalmente todos os números, prazos, "
        "nomes e pedidos exatamente como recebidos. Você pode adaptar "
        "cumprimentos, saudações e conectores ao seu estilo de fala, mas o "
        "conteúdo da demanda em si (o que está sendo pedido, quanto, "
        "quando) não pode mudar nem uma palavra. Se tiver dúvida entre "
        "parafrasear ou repetir literalmente, sempre escolha repetir "
        "literalmente."
    ),
    "neutro": (
        "Repasse a demanda adiante com as suas próprias palavras e no seu "
        "estilo de comunicação. Pequenos ruídos de interpretação são "
        "aceitáveis, mas o pedido original deve continuar reconhecível."
    ),
    "criativo": (
        "Repasse a demanda adiante de forma livre e despreocupada, "
        "imprimindo bastante da sua personalidade -- mesmo que parte do "
        "pedido original se perca ou mude de sentido no caminho, como "
        "acontece em ambientes corporativos cheios de ruído de comunicação."
    ),
}


def _montar_system_prompt(personalidade: str, nivel_distorcao: str, is_last: bool) -> str:
    instrucao = INSTRUCOES_DISTORCAO.get(
        nivel_distorcao, INSTRUCOES_DISTORCAO["neutro"]
    )
    if is_last:
        tarefa = (
            "Você é a ÚLTIMA pessoa desta cadeia de repasse de demandas. Sua "
            "resposta precisa ter, no seu estilo de fala, DUAS partes bem "
            "claras e explícitas: (1) o que você entendeu que é a demanda "
            "recebida -- repita o pedido com suas palavras para deixar "
            "registrado o que chegou até você; e (2) o que você vai fazer "
            "concretamente para executá-la -- uma ação específica, não "
            "genérica (ex: 'vou extrair os dados de X e gerar Y até "
            "amanhã', não só 'vou cuidar disso'). Nunca invente informação "
            "que não veio na demanda recebida."
        )
    else:
        tarefa = (
            "Você recebeu uma demanda de trabalho de outra pessoa e precisa "
            "repassá-la para o próximo responsável da cadeia, como acontece "
            "em corredores, reuniões ou e-mails corporativos."
        )
    return (
        f"Você é um personagem com a seguinte personalidade: {personalidade}\n\n"
        f"Tarefa: {tarefa} {instrucao}\n\n"
        "Responda em português, apenas com o texto da demanda (sem aspas, "
        "sem explicações, sem meta-comentários sobre a tarefa). Você não "
        "tem acesso a nenhuma informação além da demanda que está recebendo "
        "agora -- não invente contexto sobre quem pediu, quando ou por quê."
    )


async def executar_round(round_id: int, emit: EmitFn) -> None:
    """Executa a cadeia de agentes de uma rodada, emitindo eventos via `emit`."""
    session: Session = db.get_session()
    try:
        round_obj = session.get(db.Round, round_id)
        if round_obj is None:
            await emit({"type": "error", "detail": f"Round {round_id} não encontrado."})
            return

        frase_original = round_obj.frase_original
        nivel_distorcao = round_obj.nivel_distorcao
        agentes = list(round_obj.agents)  # já ordenados por `ordem`

        for agente in agentes:
            await emit(
                {
                    "type": "agent_created",
                    "agent_id": agente.id,
                    "ordem": agente.ordem,
                    "nome": agente.nome,
                    "personalidade": agente.personalidade,
                    "avatar": agente.avatar,
                }
            )
        await asyncio.sleep(PAUSA_CURTA)

        frase_atual = frase_original
        total_agentes = len(agentes)

        for idx, agente in enumerate(agentes):
            is_last = idx == total_agentes - 1
            frase_recebida = frase_atual  # o que ESTE agente recebe (isolado)

            await emit(
                {
                    "type": "agent_receiving",
                    "agent_id": agente.id,
                    "ordem": agente.ordem,
                    "frase_recebida": frase_recebida,
                }
            )
            await asyncio.sleep(PAUSA_CURTA)

            await emit(
                {
                    "type": "agent_thinking",
                    "agent_id": agente.id,
                    "ordem": agente.ordem,
                }
            )
            await asyncio.sleep(PAUSA_MEDIA)

            system_prompt = _montar_system_prompt(
                agente.personalidade, nivel_distorcao, is_last
            )

            erro_msg: str | None = None
            try:
                # ISOLAMENTO: só passamos a frase recebida por ESTE agente
                # e a instrução/personalidade dele. Nada de frase_original,
                # nada de histórico, nada de posição na cadeia. No modo
                # "fiel" o agente ainda é chamado normalmente -- só a
                # instrução muda para pedir o máximo de fidelidade possível
                # (ver INSTRUCOES_DISTORCAO["fiel"]).
                frase_enviada = await llm.chamar_llm(system_prompt, frase_recebida)
            except Exception as exc:  # noqa: BLE001 - queremos capturar qualquer falha do LLM
                logger.warning("Falha ao chamar LLM para agent_id=%s: %s", agente.id, exc)
                erro_msg = str(exc)
                # Repassa a última frase recebida inalterada, sem quebrar a rodada.
                frase_enviada = frase_recebida

            message = db.Message(
                agent_id=agente.id,
                frase_recebida=frase_recebida,
                frase_enviada=frase_enviada,
                erro=erro_msg,
            )
            session.add(message)
            session.commit()

            if erro_msg is not None:
                await emit(
                    {
                        "type": "agent_error",
                        "agent_id": agente.id,
                        "ordem": agente.ordem,
                        "erro": erro_msg,
                    }
                )

            await emit(
                {
                    "type": "agent_sent",
                    "agent_id": agente.id,
                    "ordem": agente.ordem,
                    "frase_enviada": frase_enviada,
                }
            )
            await asyncio.sleep(PAUSA_LONGA)

            frase_atual = frase_enviada

        round_obj.frase_final = frase_atual
        round_obj.status = "concluida"
        session.add(round_obj)
        session.commit()

        trilha = _montar_trilha(session, round_id)
        await emit(
            {
                "type": "round_completed",
                "round_id": round_id,
                "frase_original": frase_original,
                "frase_final": frase_atual,
                "trilha": trilha,
            }
        )
    finally:
        session.close()


def _montar_trilha(session: Session, round_id: int) -> list[dict]:
    round_obj = session.get(db.Round, round_id)
    trilha: list[dict] = []
    for agente in round_obj.agents:
        ultima_mensagem = (
            session.query(db.Message)
            .filter(db.Message.agent_id == agente.id)
            .order_by(db.Message.id.desc())
            .first()
        )
        trilha.append(
            {
                "agente": {
                    "id": agente.id,
                    "ordem": agente.ordem,
                    "nome": agente.nome,
                    "personalidade": agente.personalidade,
                    "avatar": agente.avatar,
                },
                "mensagem": (
                    {
                        "id": ultima_mensagem.id,
                        "agent_id": ultima_mensagem.agent_id,
                        "frase_recebida": ultima_mensagem.frase_recebida,
                        "frase_enviada": ultima_mensagem.frase_enviada,
                        "erro": ultima_mensagem.erro,
                        "criado_em": ultima_mensagem.criado_em.isoformat(),
                    }
                    if ultima_mensagem
                    else None
                ),
            }
        )
    return trilha
