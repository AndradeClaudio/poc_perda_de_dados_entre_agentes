// Cliente HTTP simples para o backend (FastAPI) da PoC "telefone sem fio entre agentes".

export const API_BASE_URL: string =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export type NivelDistorcao = "fiel" | "neutro" | "criativo";

export interface Agente {
  id: string;
  ordem: number;
  nome: string;
  personalidade: string;
  avatar: string;
}

export interface CreateRoundRequest {
  frase: string;
  num_agentes: number;
  nivel_distorcao?: NivelDistorcao;
}

export interface CreateRoundResponse {
  round_id: string;
  agentes: Agente[];
}

export interface TrilhaAgente {
  id: string;
  ordem: number;
  nome: string;
  personalidade: string;
  avatar: string;
}

export interface TrilhaMensagem {
  id: string;
  agent_id: string;
  frase_recebida: string;
  frase_enviada: string | null;
  erro: string | null;
  criado_em: string;
}

export interface TrilhaItem {
  agente: TrilhaAgente;
  mensagem: TrilhaMensagem | null;
}

export interface RoundState {
  round_id: string;
  frase_original: string;
  frase_final?: string;
  agentes: Agente[];
  trilha?: TrilhaItem[];
  status?: string;
}

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`Erro na API (${res.status}): ${text || res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export async function createRound(
  payload: CreateRoundRequest
): Promise<CreateRoundResponse> {
  const res = await fetch(`${API_BASE_URL}/rounds`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleJson<CreateRoundResponse>(res);
}

export async function getRound(roundId: string): Promise<RoundState> {
  const res = await fetch(`${API_BASE_URL}/rounds/${roundId}`);
  return handleJson<RoundState>(res);
}

export async function listRounds(): Promise<RoundState[]> {
  const res = await fetch(`${API_BASE_URL}/rounds`);
  return handleJson<RoundState[]>(res);
}

export function roundWsUrl(roundId: string): string {
  const wsBase = API_BASE_URL.replace(/^http/, "ws");
  return `${wsBase}/ws/rounds/${roundId}`;
}

export interface RenderResponse {
  video_url: string;
}

/**
 * Dispara a renderização do vídeo final da rodada (backend chama o Remotion
 * via subprocesso Node). Pode demorar dezenas de segundos -- o caller deve
 * mostrar um estado de carregamento.
 */
export async function renderRound(roundId: string): Promise<RenderResponse> {
  const res = await fetch(`${API_BASE_URL}/rounds/${roundId}/render`, {
    method: "POST",
  });
  return handleJson<RenderResponse>(res);
}

export function renderedVideoUrl(videoUrl: string): string {
  return videoUrl.startsWith("http") ? videoUrl : `${API_BASE_URL}${videoUrl}`;
}
