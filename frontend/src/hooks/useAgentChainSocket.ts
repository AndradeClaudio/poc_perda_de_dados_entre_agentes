import { useEffect, useRef, useState } from "react";
import { roundWsUrl, type TrilhaItem } from "../lib/api";

export type AgentEventType =
  | "agent_receiving"
  | "agent_thinking"
  | "agent_sent"
  | "agent_error";

export interface AgentReceivingEvent {
  type: "agent_receiving";
  agent_id: string;
  ordem: number;
  frase_recebida: string;
}

export interface AgentThinkingEvent {
  type: "agent_thinking";
  agent_id: string;
  ordem: number;
}

export interface AgentSentEvent {
  type: "agent_sent";
  agent_id: string;
  ordem: number;
  frase_enviada: string;
}

export interface AgentErrorEvent {
  type: "agent_error";
  agent_id: string;
  ordem: number;
  erro: string;
}

export interface RoundCompletedEvent {
  type: "round_completed";
  frase_original: string;
  frase_final: string;
  trilha: TrilhaItem[];
}

export type AgentChainEvent =
  | AgentReceivingEvent
  | AgentThinkingEvent
  | AgentSentEvent
  | AgentErrorEvent
  | RoundCompletedEvent;

export interface UseAgentChainSocketResult {
  events: AgentChainEvent[];
  /** Índice do evento "atual" (o mais recente que chegou), usado para conduzir a animação. */
  currentStep: number;
  isConnected: boolean;
  isCompleted: boolean;
  result: RoundCompletedEvent | null;
  error: string | null;
}

/**
 * Abre um WebSocket para acompanhar a execução de uma rodada e acumula os eventos
 * recebidos do backend, expondo o estado necessário para conduzir a animação Remotion.
 */
export function useAgentChainSocket(
  roundId: string | null
): UseAgentChainSocketResult {
  const [events, setEvents] = useState<AgentChainEvent[]>([]);
  const [isConnected, setIsConnected] = useState(false);
  const [result, setResult] = useState<RoundCompletedEvent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!roundId) return;

    setEvents([]);
    setResult(null);
    setError(null);

    const ws = new WebSocket(roundWsUrl(roundId));
    socketRef.current = ws;

    // Em desenvolvimento (React.StrictMode), o efeito monta duas vezes: o
    // primeiro socket é aberto e fechado em seguida antes de conectar de
    // verdade. Sem essa checagem, os handlers desse socket "fantasma"
    // (que disparam de forma assíncrona) podem sobrescrever o estado do
    // socket real que veio depois -- é o que causava o banner de erro
    // ficar preso na tela mesmo com a rodada concluída com sucesso.
    const isStale = () => socketRef.current !== ws;

    ws.onopen = () => {
      if (isStale()) return;
      setIsConnected(true);
      setError(null);
    };

    ws.onmessage = (msg) => {
      if (isStale()) return;
      try {
        const data = JSON.parse(msg.data) as AgentChainEvent;
        if (data.type === "round_completed") {
          setResult(data);
        }
        setEvents((prev) => [...prev, data]);
      } catch (e) {
        console.error("Falha ao interpretar evento do WebSocket", e);
      }
    };

    ws.onerror = () => {
      if (isStale()) return;
      setError("Erro de conexão com o servidor. Verifique se o backend está rodando.");
    };

    ws.onclose = () => {
      if (isStale()) return;
      setIsConnected(false);
    };

    return () => {
      ws.close();
      if (socketRef.current === ws) {
        socketRef.current = null;
      }
    };
  }, [roundId]);

  return {
    events,
    currentStep: events.length - 1,
    isConnected,
    isCompleted: result !== null,
    result,
    error,
  };
}
