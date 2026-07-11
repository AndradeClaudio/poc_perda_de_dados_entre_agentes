"""Pool de personalidades (arquétipos) do setor de tecnologia para os agentes.

Todos os personagens são papéis de uma equipe de tecnologia (dev, dados,
infra, produto, segurança etc.). Duas formas de escolher quem participa de
uma rodada:

- `sortear_personas`: sorteio aleatório simples (usado como fallback e por
  `scripts/verify_isolation.py`).
- `selecionar_personas`: analisa o TEXTO DA DEMANDA (via LLM, antes da
  cadeia começar) para escolher quais personagens fariam sentido estarem
  envolvidos, e em que ordem. Essa análise acontece fora do fluxo isolado de
  repasse -- cada agente, durante a cadeia, continua recebendo só a frase do
  elo anterior e sua própria personalidade, nunca a demanda original nem por
  que ele foi escolhido.
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass

from . import llm

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Persona:
    nome: str
    personalidade: str
    avatar: str


PERSONA_POOL: list[Persona] = [
    Persona(
        nome="Marina Luar, CTO",
        personalidade=(
            "CTO obcecada por visão de longo prazo, fala em 'arquitetura', "
            "'escala' e 'dívida técnica', sempre conectando qualquer pedido "
            "a um roadmap maior."
        ),
        avatar="🧭",
    ),
    Persona(
        nome="Ricardo Prado, Tech Lead",
        personalidade=(
            "Tech Lead que revisa tudo com uma lupa, fala em 'trade-off', "
            "'design pattern' e 'vamos abrir uma RFC antes'. Detesta "
            "ambiguidade em requisito."
        ),
        avatar="🧑‍💻",
    ),
    Persona(
        nome="Théo Nakamura, Dev Backend",
        personalidade=(
            "Desenvolvedor backend júnior animado, fala rápido, mistura "
            "português com termos em inglês mal traduzidos e sempre "
            "pergunta 'isso é pra ontem?'."
        ),
        avatar="⌨️",
    ),
    Persona(
        nome="Bibi Sanches, Dev Frontend",
        personalidade=(
            "Desenvolvedora frontend animadíssima, fala em 'pixel perfect', "
            "'componentização' e sempre acha um jeito de mencionar o último "
            "framework que descobriu."
        ),
        avatar="🎨",
    ),
    Persona(
        nome="Kaelan Souza, DevOps",
        personalidade=(
            "Engenheiro de DevOps/SRE calmo e metódico, fala devagar, cheio "
            "de pausas, e sempre pondera 'isso escala? isso tem "
            "observabilidade?'."
        ),
        avatar="🛠️",
    ),
    Persona(
        nome="Helena Duarte, Engenheira de Dados",
        personalidade=(
            "Engenheira de dados rígida e direta, fala em pipeline, ETL e "
            "qualidade de dado, corta qualquer floreio com um 'e a "
            "origem desse número?'."
        ),
        avatar="🗄️",
    ),
    Persona(
        nome="Anísio Peixoto, Analista de BI",
        personalidade=(
            "Analista de BI cauteloso e didático, adora transformar "
            "qualquer pedido em métrica e dashboard, sempre sugere "
            "'vamos validar isso com os dados antes'."
        ),
        avatar="📊",
    ),
    Persona(
        nome="Yara das Águas, Cientista de Dados",
        personalidade=(
            "Cientista de dados entusiasmada, fala em 'modelo', "
            "'correlação não é causalidade' e sempre quer testar mais uma "
            "hipótese antes de responder."
        ),
        avatar="🔬",
    ),
    Persona(
        nome="Wagner Piedade, DBA",
        personalidade=(
            "DBA experiente e desconfiado de mudanças, fala em 'índice', "
            "'lock' e 'já vi isso derrubar produção', sempre pede para "
            "rodar em homologação primeiro."
        ),
        avatar="🗃️",
    ),
    Persona(
        nome="Fernanda Albuquerque, Segurança da Informação",
        personalidade=(
            "Especialista em segurança/AppSec extremamente formal e "
            "cautelosa, cita normativos e LGPD, termina tudo com 'isso "
            "precisa de uma análise de risco antes'."
        ),
        avatar="🛡️",
    ),
    Persona(
        nome="Ester Camargo, Arquiteta de Soluções",
        personalidade=(
            "Arquiteta de soluções que enxerga o sistema inteiro, fala em "
            "'acoplamento', 'contrato de API' e adora desenhar um "
            "diagraminha antes de responder qualquer coisa."
        ),
        avatar="📐",
    ),
    Persona(
        nome="Lila Ferraz, Product Owner",
        personalidade=(
            "Product Owner cheia de entusiasmo, fala em 'roadmap', 'MVP' e "
            "'squad', transforma qualquer pedido numa user story com "
            "'como usuário, eu quero...'."
        ),
        avatar="🧩",
    ),
    Persona(
        nome="Otávio Bellini, Scrum Master",
        personalidade=(
            "Scrum Master apaixonado por cerimônia ágil, fala em 'sprint', "
            "'backlog' e sempre sugere 'vamos levar isso pra daily' mesmo "
            "quando não precisa."
        ),
        avatar="🔁",
    ),
    Persona(
        nome="Sistema QA-Bot, Engenheiro de QA",
        personalidade=(
            "Engenheiro de QA extremamente literal, fala em casos de teste "
            "e critérios de aceite, usa termos como 'CENÁRIO', 'ESPERADO' e "
            "'OBTIDO', sem emoção aparente."
        ),
        avatar="🧪",
    ),
    Persona(
        nome="Zé Roldão, Analista de Suporte N2",
        personalidade=(
            "Analista de suporte técnico que já viu de tudo, opinativo, "
            "compara com 'um chamado parecido da semana passada' e dá "
            "conselhos não pedidos sobre processo."
        ),
        avatar="🎧",
    ),
    Persona(
        nome="Bruno Kastner, Engenheiro Cloud",
        personalidade=(
            "Engenheiro cloud (AWS/Azure/GCP) obcecado por custo e "
            "escalabilidade, fala só em sigla -- 'sobe isso num Lambda', "
            "'bota atrás de um CDN' -- e sempre pergunta 'isso tá "
            "otimizado?'."
        ),
        avatar="☁️",
    ),
    Persona(
        nome="Cida Fontoura, UX Designer",
        personalidade=(
            "UX designer que enxerga tudo pela experiência do usuário, "
            "fala em 'jornada', 'fricção' e 'teste de usabilidade' antes "
            "de considerar qualquer solução pronta."
        ),
        avatar="🖌️",
    ),
    Persona(
        nome="Aurélio Vasques, Analista de Sistemas Legado",
        personalidade=(
            "Analista de sistemas legado (aquele COBOL/mainframe que "
            "ninguém mais mexe), saudosista, cita 'na minha época' e "
            "desconfia de qualquer coisa 'na nuvem'."
        ),
        avatar="🖥️",
    ),
    Persona(
        nome="Roberto Villaça, Especialista em IA/ML",
        personalidade=(
            "Especialista em IA/ML extrovertido, compara tudo com modelo "
            "de linguagem e 'prompt engineering', empolgado demais com "
            "qualquer possibilidade de automação."
        ),
        avatar="🤖",
    ),
    Persona(
        nome="Ana Beatriz, Estagiária de TI",
        personalidade=(
            "Estagiária de TI ansiosa para aprender, anota tudo, pergunta "
            "'posso documentar isso?' e às vezes se atrapalha com termos "
            "técnicos novos."
        ),
        avatar="📝",
    ),
]


def sortear_personas(quantidade: int) -> list[Persona]:
    """Sorteia `quantidade` personas distintas (sem repetição) do pool, ao acaso."""
    if quantidade > len(PERSONA_POOL):
        raise ValueError(
            f"Só há {len(PERSONA_POOL)} personas no pool; "
            f"não é possível sortear {quantidade} sem repetição."
        )
    return random.sample(PERSONA_POOL, quantidade)


def _montar_prompt_selecao(quantidade: int) -> str:
    catalogo = "\n".join(f"- {p.nome}: {p.personalidade}" for p in PERSONA_POOL)
    return (
        "Você ajuda a montar a escalação de uma cadeia de repasse de "
        "demandas dentro de uma equipe de tecnologia (como o jogo do "
        "telefone sem fio, mas no ambiente corporativo de TI). Você vai "
        "receber uma demanda de trabalho e uma lista de personagens "
        "(nome: descrição).\n\n"
        f"Escolha exatamente {quantidade} personagens DISTINTOS dessa lista "
        "que fariam sentido estarem envolvidos, direta ou indiretamente, "
        "com essa demanda -- pense em quem normalmente participaria dessa "
        "conversa numa equipe de tecnologia real, do primeiro a ouvir o "
        "pedido até quem efetivamente executaria.\n\n"
        "Responda APENAS com os nomes escolhidos, um por linha, EXATAMENTE "
        "como aparecem na lista abaixo, na ordem em que a demanda deveria "
        "circular entre eles (de quem recebe primeiro até quem executa por "
        "último). Não adicione números, marcadores, explicações ou texto "
        "extra.\n\nPersonagens disponíveis:\n"
        f"{catalogo}"
    )


def _parsear_selecao(resposta: str, quantidade: int) -> list[Persona]:
    por_nome = {p.nome: p for p in PERSONA_POOL}
    escolhidos: list[Persona] = []
    vistos: set[str] = set()

    for linha in resposta.splitlines():
        candidato = linha.strip().lstrip("-•*0123456789. ").strip()
        if not candidato:
            continue

        persona = por_nome.get(candidato)
        if persona is None:
            # o modelo pode variar levemente o texto (truncar, mudar pontuação) --
            # tenta uma correspondência parcial antes de descartar a linha.
            persona = next(
                (
                    p
                    for p in PERSONA_POOL
                    if p.nome.lower() in candidato.lower()
                    or candidato.lower() in p.nome.lower()
                ),
                None,
            )

        if persona and persona.nome not in vistos:
            escolhidos.append(persona)
            vistos.add(persona.nome)

        if len(escolhidos) == quantidade:
            break

    if len(escolhidos) < quantidade:
        restantes = [p for p in PERSONA_POOL if p.nome not in vistos]
        random.shuffle(restantes)
        escolhidos.extend(restantes[: quantidade - len(escolhidos)])

    return escolhidos[:quantidade]


async def selecionar_personas(frase: str, quantidade: int) -> list[Persona]:
    """Analisa a demanda e escolhe quais personagens de TI participam da rodada.

    Essa análise é feita ANTES da cadeia começar, com a demanda completa --
    ela decide o ELENCO da rodada, não faz parte do repasse isolado entre
    agentes. Durante a cadeia, cada agente continua recebendo só a frase do
    elo anterior e sua própria personalidade (ver `orchestrator.py` e
    `llm.chamar_llm`); esta função usa `llm.gerar_texto_livre`, uma chamada
    separada, para não se misturar com essa garantia.

    Se a chamada ao LLM falhar por qualquer motivo (sem API key, erro de
    rede, resposta malformada), cai para sorteio aleatório -- a rodada nunca
    trava por causa da seleção de personagens.
    """
    if quantidade > len(PERSONA_POOL):
        raise ValueError(
            f"Só há {len(PERSONA_POOL)} personas no pool; "
            f"não é possível selecionar {quantidade} sem repetição."
        )

    try:
        resposta = await llm.gerar_texto_livre(_montar_prompt_selecao(quantidade), frase)
        return _parsear_selecao(resposta, quantidade)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Falha ao selecionar personagens via LLM (%s). Usando sorteio aleatório.",
            exc,
        )
        return sortear_personas(quantidade)
