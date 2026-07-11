"""Cliente isolado para o Gemini/Gemma (Google AI Studio).

ATENÇÃO -- ISOLAMENTO É O REQUISITO CENTRAL DESTE PROJETO:
`chamar_llm` aceita ESTRITAMENTE dois parâmetros de texto: `system_prompt`
(a instrução/personalidade do agente atual) e `user_message` (a frase que
esse agente recebeu do agente anterior). Não adicione parâmetros extras
como "frase_original", "historico" ou "posicao_na_cadeia" -- isso violaria
o isolamento que a PoC existe para demonstrar. Qualquer contexto adicional
que "vazasse" para dentro desta função poderia ser repassado ao modelo e
quebraria a garantia de isolamento entre agentes.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
GOOGLE_MODEL = os.getenv("GOOGLE_MODEL", "gemma-3-27b-it")
# Fallback documentado: alguns modelos Gemma não suportam `system_instruction`
# via API. Se a chamada com GOOGLE_MODEL falhar, tentamos uma vez com este
# modelo antes de desistir. "gemini-2.5-flash" foi descontinuado para novos
# usuários da API (404 NOT_FOUND) -- usamos um modelo mais recente e
# disponível a novas contas como padrão.
GOOGLE_FALLBACK_MODEL = os.getenv("GOOGLE_FALLBACK_MODEL", "gemini-3.1-flash-lite")

_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        if not GOOGLE_API_KEY:
            raise RuntimeError(
                "GOOGLE_API_KEY não configurada. Defina no arquivo .env "
                "(veja .env.example)."
            )
        _client = genai.Client(api_key=GOOGLE_API_KEY)
    return _client


async def _generate(model: str, system_prompt: str, user_message: str) -> str:
    client = _get_client()
    response = await client.aio.models.generate_content(
        model=model,
        contents=user_message,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.9,
            max_output_tokens=300,
        ),
    )
    texto = (response.text or "").strip()
    if not texto:
        raise RuntimeError(f"Resposta vazia do modelo '{model}'.")
    return texto


async def _chamar_com_fallback(system_prompt: str, user_message: str) -> str:
    try:
        return await _generate(GOOGLE_MODEL, system_prompt, user_message)
    except Exception as exc_primario:
        if GOOGLE_FALLBACK_MODEL == GOOGLE_MODEL:
            raise
        try:
            return await _generate(GOOGLE_FALLBACK_MODEL, system_prompt, user_message)
        except Exception as exc_fallback:
            raise RuntimeError(
                f"Falha no modelo primário '{GOOGLE_MODEL}' ({exc_primario}) "
                f"e no fallback '{GOOGLE_FALLBACK_MODEL}' ({exc_fallback})."
            ) from exc_fallback


async def chamar_llm(system_prompt: str, user_message: str) -> str:
    """Chama o modelo configurado, com uma única tentativa de fallback.

    Recebe SOMENTE `system_prompt` (personalidade/instrução do agente atual)
    e `user_message` (a frase recebida do agente anterior). Nunca deve
    receber a frase original da rodada nem qualquer histórico de outros
    agentes -- essa responsabilidade é do orquestrador, que decide o que
    passar para cá a cada chamada isolada.

    Esta é a ÚNICA função usada pelo orquestrador para as chamadas da
    cadeia de repasse (uma por agente) -- é nela que `scripts/verify_isolation.py`
    se baseia para contar e inspecionar as chamadas. Outras necessidades de
    LLM que não fazem parte do repasse isolado (ex: escolher quais
    personagens participam da rodada) devem usar `gerar_texto_livre`, para
    não se misturar com essa garantia.
    """
    return await _chamar_com_fallback(system_prompt, user_message)


async def gerar_texto_livre(system_prompt: str, user_message: str) -> str:
    """Chamada de propósito geral ao modelo, fora do fluxo isolado da cadeia.

    Usada por tarefas de apoio da própria rodada (ex: `personas.selecionar_personas`,
    que analisa a demanda ANTES da cadeia começar para escolher quais
    personagens participam) -- não é uma das chamadas isoladas por agente e
    portanto não é contabilizada por `scripts/verify_isolation.py`.
    """
    return await _chamar_com_fallback(system_prompt, user_message)
