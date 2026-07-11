// Timing da animação, compartilhado entre RoundPage (que conduz o Player) e
// AgentChainComposition (que desenha cada frame). Cada tipo de evento tem uma
// duração diferente porque o backend não emite eventos em intervalos
// uniformes: "recebendo" é rápido (pausa curta), "enviado" tem uma pausa um
// pouco maior, e "pensando" é o tempo real da chamada ao LLM -- variável e
// potencialmente longo. Por isso "agent_thinking" não tem uma duração fixa:
// ele continua "vivo" (pulsando) até o próximo evento chegar, em vez de
// pausar e parecer travado.
import type { AgentChainEvent } from "../hooks/useAgentChainSocket";

export const FPS = 30;

export const STEP_FRAMES: Partial<Record<AgentChainEvent["type"], number>> = {
  agent_receiving: 14, // ~0.45s -- combina com a pausa curta do backend
  agent_sent: 24, // ~0.8s -- combina com a pausa longa antes do próximo agente
  agent_error: 22,
};

// Duração "nominal" usada apenas para reservar espaço na timeline antes do
// próximo evento chegar; se o LLM demorar mais que isso, a animação de
// "pensando" continua tocando normalmente (ver nota no RoundPage).
export const THINKING_NOMINAL_FRAMES = 180; // 6s

export function stepDurationFrames(type: AgentChainEvent["type"]): number {
  return STEP_FRAMES[type] ?? THINKING_NOMINAL_FRAMES;
}

// Tempo mínimo (em ms, tempo real) que cada passo fica visível antes de
// avançar para o próximo, dando tempo de LER o balão de fala -- independente
// de quão rápido o backend manda os eventos seguintes. Sem isso, uma rodada
// onde o LLM responde rápido faz a frase pular quase instantaneamente.
export const HOLD_MS: Partial<Record<AgentChainEvent["type"], number>> = {
  agent_receiving: 2400,
  agent_thinking: 900,
  agent_sent: 2400,
  agent_error: 1800,
};

export function holdMsFor(type: AgentChainEvent["type"]): number {
  return HOLD_MS[type] ?? 1500;
}

/**
 * Duração de cada passo para o VÍDEO EXPORTADO (renderização estática, sem
 * player interativo nem WebSocket ditando o ritmo). Diferente do timing "ao
 * vivo" (curto, feito pra ser cortado por eventos reais chegando), aqui cada
 * passo precisa durar o suficiente pra dar tempo de LER o texto -- então a
 * duração escala com o tamanho da frase, não com a pausa artificial do
 * backend.
 */
const EXPORT_CHARS_PER_SECOND = 26;
const EXPORT_MIN_FRAMES: Partial<Record<AgentChainEvent["type"], number>> = {
  agent_receiving: 45,
  agent_thinking: 36,
  agent_sent: 54,
  agent_error: 45,
};
// Teto por balão -- sem isso, uma resposta muito longa (ex: a explicação em
// duas partes do último agente) faria aquele passo sozinho durar dezenas de
// segundos. O vídeo é exportável/pausável, então um teto razoável (~7s)
// mantém o total assistível mesmo em rodadas com muitos agentes.
const EXPORT_MAX_FRAMES = 210; // 7s

function textoDoEvento(ev: AgentChainEvent): string {
  if (ev.type === "agent_receiving") return ev.frase_recebida;
  if (ev.type === "agent_sent") return ev.frase_enviada;
  return "";
}

export function exportStepDurationFrames(ev: AgentChainEvent): number {
  const minFrames = EXPORT_MIN_FRAMES[ev.type] ?? 45;
  const texto = textoDoEvento(ev);
  const framesPeloTexto = Math.ceil((texto.length / EXPORT_CHARS_PER_SECOND) * FPS);
  return Math.min(EXPORT_MAX_FRAMES, Math.max(minFrames, framesPeloTexto));
}

/** Frame inicial de cada evento "significativo" (exclui round_completed), cumulativo. */
export function computeStepStarts(
  events: AgentChainEvent[],
  duracaoPorEvento: (ev: AgentChainEvent) => number = (ev) => stepDurationFrames(ev.type)
): number[] {
  const starts: number[] = [];
  let acc = 0;
  for (const ev of events) {
    starts.push(acc);
    acc += duracaoPorEvento(ev);
  }
  return starts;
}

/** Encontra o índice do último passo cujo frame inicial já foi alcançado. */
export function findStepAtFrame(frame: number, starts: number[]): number {
  if (starts.length === 0) return -1;
  let step = 0;
  for (let i = 0; i < starts.length; i++) {
    if (starts[i] <= frame) step = i;
    else break;
  }
  return step;
}
