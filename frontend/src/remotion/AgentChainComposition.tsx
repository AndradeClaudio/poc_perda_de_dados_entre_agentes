import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { AgentNode, type AgentStatus } from "./AgentNode";
import type { Agente } from "../lib/api";
import type { AgentChainEvent } from "../hooks/useAgentChainSocket";
import {
  computeStepStarts,
  exportStepDurationFrames,
  findStepAtFrame,
  stepDurationFrames,
} from "../lib/frameTiming";

export interface AgentChainCompositionProps {
  agentes: Agente[];
  events: AgentChainEvent[];
  fraseOriginal: string;
  /**
   * "live" (padrão): timing curto, pensado pra ser conduzido pelo Player
   * conforme eventos reais do WebSocket chegam. "export": timing de leitura
   * proporcional ao tamanho do texto, usado pelo render de vídeo final
   * (`remotion-render/`), já que lá não há mais ninguém "pausando" a
   * timeline manualmente.
   */
  mode?: "live" | "export";
}

const TRACK_HEIGHT = 220;
const BUBBLE_ZONE_HEIGHT = 190;
const CANVAS_PADDING = 40;
const MIN_NODE_WIDTH = 64;
const MAX_NODE_WIDTH = 150;
const MIN_BUBBLE_WIDTH = 200;
const MAX_BUBBLE_LINES = 8;

function statusFromEventType(type: AgentChainEvent["type"]): AgentStatus {
  switch (type) {
    case "agent_receiving":
      return "receiving";
    case "agent_thinking":
      return "thinking";
    case "agent_sent":
      return "sent";
    case "agent_error":
      return "error";
    default:
      return "idle";
  }
}

export const AgentChainComposition: React.FC<AgentChainCompositionProps> = ({
  agentes,
  events,
  fraseOriginal,
  mode = "live",
}) => {
  const getStepDurationFrames =
    mode === "export" ? exportStepDurationFrames : (ev: AgentChainEvent) => stepDurationFrames(ev.type);
  const frame = useCurrentFrame();
  const { width: canvasWidth } = useVideoConfig();
  const ordered = [...agentes].sort((a, b) => a.ordem - b.ordem);
  const n = ordered.length;
  // A demanda nasce no CIO -- um nó de origem fixo, só visual (o backend/os
  // agentes nunca recebem essa informação, o isolamento continua intacto),
  // que ocupa o primeiro slot da cadeia antes do agente #1.
  const totalSlots = n + 1;

  // A tela tem largura fixa (definida pelo Player) independente de quantos
  // agentes existem -- em vez de fazer a composição crescer e "vazar" para
  // fora da área visível quando há muitos agentes, os nós encolhem para
  // sempre caberem todos lado a lado.
  const usableWidth = Math.max(canvasWidth - CANVAS_PADDING * 2, MIN_NODE_WIDTH);
  const nodeWidth = Math.min(
    MAX_NODE_WIDTH,
    Math.max(MIN_NODE_WIDTH, usableWidth / totalSlots - 16)
  );

  const meaningfulEvents = events.filter((e) => e.type !== "round_completed");
  const totalSteps = meaningfulEvents.length;

  // Cada tipo de evento tem sua própria duração (ver lib/frameTiming) --
  // "pensando" não tem um fim fixo, então o passo atual continua sendo o
  // último enquanto nenhum evento novo chega, e o localFrame só cresce
  // (a pulsação em AgentNode é periódica, então isso não "trava" visualmente).
  const stepStarts = computeStepStarts(meaningfulEvents, getStepDurationFrames);
  const step = findStepAtFrame(frame, stepStarts);
  const currentEvent = step >= 0 ? meaningfulEvents[step] : null;
  const localFrame = step >= 0 ? frame - stepStarts[step] : 0;
  const stepDuration = currentEvent ? getStepDurationFrames(currentEvent) : 1;
  const progress = interpolate(localFrame, [0, stepDuration], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // status "final" de cada agente considerando todos os eventos até o passo atual
  const statusByAgent = new Map<string, AgentStatus>();
  for (let i = 0; i <= step; i++) {
    const ev = meaningfulEvents[i];
    if (!ev) continue;
    statusByAgent.set(ev.agent_id, statusFromEventType(ev.type));
  }
  // o agente ativo neste exato passo deve refletir o localFrame (para o "pop" de entrada)
  const activeAgentId = currentEvent?.agent_id ?? null;
  // o último elo da cadeia é quem "executa" a demanda, em vez de repassá-la adiante
  const lastAgentId = ordered.length > 0 ? ordered[ordered.length - 1].id : null;

  // slot 0 é reservado para o CIO (origem); os agentes ocupam os slots 1..n
  const CIO_SLOT = 0;
  const indexById = new Map(ordered.map((a, idx) => [a.id, idx + 1]));

  const totalWidth = Math.min(
    usableWidth,
    totalSlots * (nodeWidth + 24) - 24
  );

  const positionX = (slot: number) => {
    if (totalSlots <= 1) return totalWidth / 2;
    const usable = Math.max(totalSlots - 1, 1);
    return (slot / usable) * (totalWidth - nodeWidth) + nodeWidth / 2;
  };

  // dados do balão de fala -- antes do primeiro evento, a demanda aparece
  // saindo do CIO (slot 0), deixando claro que foi ele quem a originou.
  let bubbleText = fraseOriginal;
  let bubbleX = positionX(CIO_SLOT);
  let bubbleVisible = true;
  let bubbleTone: AgentStatus = "idle";

  if (currentEvent) {
    const idx = indexById.get(currentEvent.agent_id) ?? 1;
    if (currentEvent.type === "agent_receiving") {
      bubbleText = currentEvent.frase_recebida;
      const prevX = positionX(Math.max(idx - 1, CIO_SLOT));
      const thisX = positionX(idx);
      bubbleX = interpolate(progress, [0, 1], [prevX, thisX]);
      bubbleTone = "receiving";
    } else if (currentEvent.type === "agent_thinking") {
      bubbleText = "💭 ...";
      bubbleX = positionX(idx);
      bubbleTone = "thinking";
    } else if (currentEvent.type === "agent_sent") {
      const isLastAgent = currentEvent.agent_id === lastAgentId;
      bubbleText = isLastAgent
        ? `✅ Executando: ${currentEvent.frase_enviada}`
        : currentEvent.frase_enviada;
      const nextX = isLastAgent ? positionX(idx) : positionX(Math.min(idx + 1, totalSlots - 1));
      const thisX = positionX(idx);
      bubbleX = isLastAgent ? thisX : interpolate(progress, [0, 1], [thisX, nextX]);
      bubbleTone = "sent";
    } else if (currentEvent.type === "agent_error") {
      bubbleText = "⚠️ este agente falhou em responder";
      bubbleX = positionX(idx);
      bubbleTone = "error";
    }
  } else if (totalSteps === 0) {
    bubbleVisible = n > 0;
    bubbleTone = "idle";
  }

  // A largura do balão se adapta ao tamanho do texto (dentro de limites),
  // em vez de ficar sempre restrita ao espaço de um nó -- demandas mais
  // longas (comuns no contexto corporativo) precisam de mais espaço
  // horizontal para não virar uma coluna estreita de várias linhas.
  const maxBubbleWidth = Math.min(usableWidth, 560);
  const bubbleWidth = Math.max(
    MIN_BUBBLE_WIDTH,
    Math.min(maxBubbleWidth, Math.max(nodeWidth * 2.4, bubbleText.length * 4.2))
  );
  // Fonte menor para textos mais longos, para caber em menos linhas -- a
  // resposta do último agente (que explica a demanda entendida + a ação
  // que vai tomar) costuma ser bem mais longa que um simples repasse.
  const bubbleFontSize =
    bubbleText.length > 300
      ? 11
      : bubbleText.length > 140
        ? 12
        : bubbleText.length > 80
          ? 13
          : 15;

  // Paleta neutra: balão branco com borda fina colorida por status (sem
  // fundo colorido nem sombra difusa), consistente com o resto do layout.
  const bubbleBorder: Record<AgentStatus, string> = {
    idle: "#b7b7b0",
    receiving: "#3d6f93",
    thinking: "#93590f",
    sent: "#2b6b45",
    error: "#a3241f",
  };

  return (
    <AbsoluteFill style={{ background: "#fafaf8" }}>
      <AbsoluteFill
        style={{
          alignItems: "center",
          justifyContent: "flex-end",
          paddingBottom: 40,
        }}
      >
        {/* zona reservada para o balão de fala -- ele nasce ancorado na base
            desta zona e cresce para CIMA conforme o texto precisa de mais
            linhas, então nunca invade a área dos avatares logo abaixo. */}
        <div
          style={{
            position: "relative",
            width: totalWidth,
            height: BUBBLE_ZONE_HEIGHT,
          }}
        >
          {bubbleVisible && (
            <div
              style={{
                position: "absolute",
                left: Math.min(
                  Math.max(bubbleX - bubbleWidth / 2, -CANVAS_PADDING + 4),
                  totalWidth - bubbleWidth + CANVAS_PADDING - 4
                ),
                bottom: 14,
                width: bubbleWidth,
                maxHeight: BUBBLE_ZONE_HEIGHT - 14,
                overflow: "hidden",
                display: "-webkit-box",
                WebkitLineClamp: MAX_BUBBLE_LINES,
                WebkitBoxOrient: "vertical",
                background: "#ffffff",
                border: `1px solid ${bubbleBorder[bubbleTone]}`,
                borderLeft: `3px solid ${bubbleBorder[bubbleTone]}`,
                borderRadius: 3,
                padding: "10px 16px",
                fontSize: bubbleFontSize,
                lineHeight: 1.35,
                fontWeight: 500,
                color: "#1c1c1a",
                textAlign: "left",
                wordBreak: "break-word",
              }}
            >
              {bubbleText}
            </div>
          )}
        </div>

        <div
          style={{
            position: "relative",
            width: totalWidth,
            height: TRACK_HEIGHT,
          }}
        >
          {/* linha conectando os agentes */}
          <div
            style={{
              position: "absolute",
              top: 46,
              left: nodeWidth / 2,
              right: nodeWidth / 2,
              height: 1,
              background: "#d7d7d2",
            }}
          />

          {/* nó de origem: a demanda nasce no CIO */}
          <div
            style={{
              position: "absolute",
              left: positionX(CIO_SLOT) - nodeWidth / 2,
              top: 0,
            }}
          >
            <AgentNode
              nome="CIO"
              personalidade="Emitiu a demanda original"
              avatar="👔"
              status="idle"
              localFrame={0}
              width={nodeWidth}
              isOrigin
            />
          </div>

          {ordered.map((agente, idx) => (
            <div
              key={agente.id}
              style={{
                position: "absolute",
                left: positionX(idx + 1) - nodeWidth / 2,
                top: 0,
              }}
            >
              <AgentNode
                nome={agente.nome}
                personalidade={agente.personalidade}
                avatar={agente.avatar}
                status={statusByAgent.get(agente.id) ?? "idle"}
                localFrame={agente.id === activeAgentId ? localFrame : 0}
                width={nodeWidth}
                isLast={agente.id === lastAgentId}
              />
            </div>
          ))}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
