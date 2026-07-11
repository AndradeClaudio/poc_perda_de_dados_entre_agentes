# Passa a Demanda entre Agentes de IA

PoC que demonstra a perda/distorção de informação quando uma demanda de trabalho passa por uma cadeia de agentes de IA isolados — como o jogo do telefone sem fio, só que no ambiente corporativo de tecnologia. A demanda nasce no CIO, o usuário escolhe quantos profissionais de TI ela deve atravessar (escalados automaticamente com base no conteúdo da demanda) até chegar em quem vai executá-la, e acompanha em tempo real (via WebSocket + animação Remotion) como cada agente — com personalidade própria e sem conhecer a demanda original ou os agentes anteriores — recebe, reinterpreta e repassa a mensagem.

## Arquitetura

- `backend/` — FastAPI (Python). Escala os personagens com base na demanda, orquestra a cadeia de agentes, chama a LLM (Gemini/Gemma via Google AI Studio) isolando o contexto de cada agente, persiste tudo em SQLite, transmite eventos via WebSocket e dispara a exportação de vídeo (subprocesso Node/Remotion).
- `frontend/` — React + Vite + TypeScript. Tela de configuração, player Remotion ao vivo animando a jornada da demanda, e tela final com comparação original vs. executada + trilha completa + exportação de vídeo.
- `frontend/remotion-render/` — entry point Remotion usado apenas para a exportação de vídeo server-side (não faz parte do app React em si).

## Pré-requisitos

- Python 3.11+ (o backend foi validado com [`uv`](https://github.com/astral-sh/uv); `pip`/`venv` tradicional também funcionam)
- Node.js 18+
- Uma API key do [Google AI Studio](https://aistudio.google.com/apikey) (gratuita)

## Rodando o backend

```bash
cd backend
uv venv && source .venv/bin/activate && uv pip install -r requirements.txt
# ou, sem uv: python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

cp .env.example .env
# edite .env e preencha GOOGLE_API_KEY com sua chave do Google AI Studio

uvicorn app.main:app --reload --port 8000
```

O servidor sobe em `http://localhost:8000`. Sem `GOOGLE_API_KEY` configurada, a cadeia ainda roda (cada agente emite `agent_error` e repassa a frase inalterada), útil para testar a UI sem consumir a API.

### Sobre o modelo (Gemma vs. Gemini)

Por padrão o backend tenta um modelo **Gemma** (`GOOGLE_MODEL`, default `gemma-3-27b-it`). Se a chamada falhar (ex: a API de Gemma não aceitar algum parâmetro usado, ou o modelo não estar disponível na sua conta), há um fallback automático para um modelo **Gemini** (`GOOGLE_FALLBACK_MODEL`, default `gemini-3.1-flash-lite`) — ambos configuráveis via `.env`.

Modelos mudam com frequência: se ambos falharem com `404 NOT_FOUND` (mensagem tipo "no longer available to new users"), confira os modelos disponíveis para a sua conta em [ai.google.dev/gemini-api/docs/models](https://ai.google.dev/gemini-api/docs/models) e ajuste `GOOGLE_MODEL`/`GOOGLE_FALLBACK_MODEL` no `.env`.

### Verificando o isolamento dos agentes

O requisito central da PoC é que cada agente só recebe a frase do agente anterior + sua própria personalidade — nunca a frase original nem dados de outros agentes. Isso é verificado automaticamente por:

```bash
cd backend
python scripts/verify_isolation.py
```

## Rodando o frontend

```bash
cd frontend
npm install
cp .env.example .env   # ajuste VITE_API_BASE_URL se o backend não estiver em localhost:8000
npm run dev
```

Acesse `http://localhost:5173`. Digite a demanda do CIO, escolha o número de agentes (2–8) e o nível de distorção (fiel / neutro / criativo), e acompanhe a animação.

## Exportando o vídeo da simulação

Depois que a rodada termina, o botão **"🎬 Exportar vídeo da simulação"** na tela de resultado gera um `.mp4` da animação completa (a mesma composição do Player ao vivo, mas com timing de leitura proporcional ao tamanho de cada mensagem, já que não há mais ninguém "pausando" a timeline manualmente).

Como funciona: `POST /rounds/{id}/render` no backend dispara `frontend/remotion-render/render.mjs` como subprocesso Node, que busca a trilha completa da rodada (`GET /rounds/{id}`), reconstrói os eventos e renderiza via `@remotion/renderer`. O vídeo fica em `backend/renders/{id}.mp4` e é servido em `GET /renders/{id}.mp4` (reaproveitado se a rodada já tiver sido renderizada antes).

Requisitos:
- **Node.js precisa estar no PATH do processo que roda o backend** (mesmo Node usado no `frontend/`).
- Na primeira renderização, o Remotion baixa automaticamente um Chrome headless próprio (`node_modules/.remotion/`) — não precisa de `ffmpeg` nem de acesso root no sistema, só conexão à internet na primeira vez.
- Uma rodada com poucos agentes renderiza em ~30-60s; ajuste `RENDER_TIMEOUT_SECONDS` (padrão 600s) no `.env` do backend se precisar de mais tempo para rodadas maiores.
- Se o backend rodar em um host/porta diferente do padrão, ajuste `RENDER_API_BASE_URL` no `.env` do backend (o script Node busca os dados da rodada de volta no próprio backend).

## Limitações conhecidas desta PoC

- Sem autenticação/multiusuário — pensado para demonstração local.
- Sincronização do Player ao vivo com os eventos é por "steps" (não é vídeo pré-renderizado frame a frame), suficiente para o efeito visual pretendido; o vídeo exportado usa timing próprio (ver acima).
- A exportação de vídeo roda de forma síncrona (a requisição HTTP fica esperando o render terminar) — adequado para uma PoC, mas não para produção com múltiplas exportações simultâneas.

## Próximos passos sugeridos

- Tela de histórico (`GET /rounds`) no frontend para revisitar rodadas antigas sem gastar chamadas de LLM.
- Fila/job assíncrono para a exportação de vídeo, com polling de status, em vez de manter a requisição HTTP aberta durante o render.
- Ajustar prompts de personalidade/distorção com base em observação real de como Gemma se comporta (o comportamento de um LLM menor tende a ser mais literal; pode exigir prompts mais diretivos que um Gemini maior).
