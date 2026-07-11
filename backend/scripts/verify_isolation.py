"""Script de verificação de isolamento entre agentes.

Este é o requisito mais importante do projeto: cada agente da cadeia deve
receber SOMENTE (1) a frase que veio do agente anterior e (2) sua própria
personalidade/instrução -- nunca a frase original da rodada, nunca menção a
outros agentes, nunca sua posição na cadeia.

Este script "espiona" (monkeypatch) a função `app.llm.chamar_llm`, que é o
único ponto de entrada para o LLM, e inspeciona os argumentos recebidos em
cada chamada durante uma execução completa de `orchestrator.executar_round`
usando um double (fake) que não bate na rede.

Verificações feitas para cada chamada:
  - A frase original da rodada NÃO aparece em `system_prompt` nem em
    `user_message`, exceto na primeira chamada (onde a frase original É o
    `user_message` esperado, pois é o primeiro elo da cadeia).
  - `user_message` é exatamente a frase enviada pelo agente anterior (nunca
    a frase original re-injetada, nunca uma concatenação de histórico).
  - `system_prompt` contém apenas a personalidade do PRÓPRIO agente, nunca
    o nome/personalidade de outro agente da rodada.
  - Nenhum argumento além de (system_prompt, user_message) é aceito pela
    assinatura da função (checado via `inspect.signature`).

Uso:
    cd backend
    python scripts/verify_isolation.py
"""
from __future__ import annotations

import asyncio
import inspect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import db, llm, orchestrator, personas  # noqa: E402


class IsolationViolation(AssertionError):
    pass


def checar_assinatura() -> None:
    sig = inspect.signature(llm.chamar_llm)
    params = list(sig.parameters.keys())
    esperado = ["system_prompt", "user_message"]
    if params != esperado:
        raise IsolationViolation(
            f"Assinatura de chamar_llm mudou: esperado {esperado}, obtido {params}. "
            "Isso pode indicar que contexto extra (ex: frase_original, historico) "
            "foi adicionado à função que fala com o LLM."
        )
    print(f"[OK] Assinatura de chamar_llm restrita a {esperado}.")


async def rodar_verificacao() -> None:
    checar_assinatura()

    frase_original = "O gato do vizinho fugiu de casa durante a tempestade de ontem à noite."
    num_agentes = 5
    nivel_distorcao = "neutro"

    db.init_db()
    session = db.get_session()
    round_obj = db.Round(
        frase_original=frase_original,
        num_agentes=num_agentes,
        nivel_distorcao=nivel_distorcao,
        status="criada",
    )
    session.add(round_obj)
    session.flush()

    sorteadas = personas.sortear_personas(num_agentes)
    agentes = []
    for i, persona in enumerate(sorteadas, start=1):
        agente = db.Agent(
            round_id=round_obj.id,
            ordem=i,
            nome=persona.nome,
            personalidade=persona.personalidade,
            avatar=persona.avatar,
        )
        session.add(agente)
        agentes.append(agente)
    session.commit()
    for a in agentes:
        session.refresh(a)
    round_id = round_obj.id
    session.close()

    chamadas: list[dict] = []

    async def fake_chamar_llm(system_prompt: str, user_message: str) -> str:
        chamadas.append({"system_prompt": system_prompt, "user_message": user_message})
        # Double determinístico: não bate na rede, apenas "reformula" de
        # forma trivial e identificável para rastrear a cadeia no teste.
        return f"[reformulado #{len(chamadas)}] {user_message}"

    original = llm.chamar_llm
    llm.chamar_llm = fake_chamar_llm  # type: ignore[assignment]
    try:
        eventos: list[dict] = []

        async def emit(evento: dict) -> None:
            eventos.append(evento)

        # Acelera o teste: remove as pausas de ritmo visual.
        orchestrator.PAUSA_CURTA = 0
        orchestrator.PAUSA_MEDIA = 0
        orchestrator.PAUSA_LONGA = 0

        await orchestrator.executar_round(round_id, emit)
    finally:
        llm.chamar_llm = original  # type: ignore[assignment]

    if len(chamadas) != num_agentes:
        raise IsolationViolation(
            f"Esperava {num_agentes} chamadas ao LLM, obtive {len(chamadas)}."
        )

    nomes_dos_agentes = [a.nome for a in agentes]
    personalidades_dos_agentes = [a.personalidade for a in agentes]

    frase_anterior_esperada = frase_original
    for idx, (chamada, agente) in enumerate(zip(chamadas, agentes)):
        system_prompt = chamada["system_prompt"]
        user_message = chamada["user_message"]

        # 1) user_message deve ser EXATAMENTE o que o agente anterior enviou
        #    (ou a frase original, no caso do primeiro agente) -- nunca a
        #    frase original re-injetada em elos posteriores.
        if user_message != frase_anterior_esperada:
            raise IsolationViolation(
                f"Agente #{idx + 1} ({agente.nome}) recebeu user_message "
                f"diferente do esperado.\nEsperado: {frase_anterior_esperada!r}\n"
                f"Obtido:   {user_message!r}"
            )

        # Observação: a checagem de igualdade acima (user_message ==
        # frase_anterior_esperada) já é, por si só, a prova de que o
        # orquestrador não concatenou/injetou a frase original (nem
        # nenhum outro dado) além do que o elo anterior efetivamente
        # enviou -- qualquer vazamento quebraria essa igualdade exata.

        # 2) O system_prompt (instrução fixa do agente) nunca deve conter a
        #    frase original da rodada -- ele é construído só a partir da
        #    personalidade e do nível de distorção, nunca do conteúdo da
        #    conversa.
        if frase_original in system_prompt:
            raise IsolationViolation(
                f"Agente #{idx + 1} ({agente.nome}) recebeu a frase original "
                "vazada dentro do seu system_prompt."
            )

        # 3) O system_prompt deve conter a personalidade do PRÓPRIO agente...
        if agente.personalidade not in system_prompt:
            raise IsolationViolation(
                f"Agente #{idx + 1} ({agente.nome}) não recebeu sua própria "
                "personalidade no system_prompt."
            )

        # 4) ...e NUNCA nome ou personalidade de outros agentes da rodada.
        for outro_idx, (outro_nome, outra_personalidade) in enumerate(
            zip(nomes_dos_agentes, personalidades_dos_agentes)
        ):
            if outro_idx == idx:
                continue
            if outro_nome in system_prompt or outro_nome in user_message:
                raise IsolationViolation(
                    f"Agente #{idx + 1} ({agente.nome}) recebeu o NOME de "
                    f"outro agente da cadeia ({outro_nome}) em seu contexto."
                )
            if outra_personalidade in system_prompt or outra_personalidade in user_message:
                raise IsolationViolation(
                    f"Agente #{idx + 1} ({agente.nome}) recebeu a PERSONALIDADE "
                    f"de outro agente da cadeia ({outro_nome}) em seu contexto."
                )

        print(
            f"[OK] Agente #{idx + 1} ({agente.nome}): recebeu apenas a frase "
            "do elo anterior + sua própria personalidade."
        )

        frase_anterior_esperada = f"[reformulado #{idx + 1}] {user_message}"

    print(
        f"\nIsolamento verificado com sucesso em {num_agentes} agentes "
        f"({len(chamadas)} chamadas ao LLM inspecionadas)."
    )


def main() -> None:
    try:
        asyncio.run(rodar_verificacao())
    except IsolationViolation as exc:
        print(f"\n[FALHA DE ISOLAMENTO] {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
