import React from "react";
import { Composition } from "remotion";
import { AgentChainComposition } from "../src/remotion/AgentChainComposition";
import { computeStepStarts, exportStepDurationFrames, FPS } from "../src/lib/frameTiming";
import type { AgentChainEvent } from "../src/hooks/useAgentChainSocket";
import type { Agente } from "../src/lib/api";

// Tempo parado no frame final (depois da última mensagem) antes do vídeo
// acabar, pra dar tempo de ler a última resposta sem cortar de repente.
const TAIL_HOLD_FRAMES = 90; // 3s

export interface AgentChainRenderProps {
  agentes: Agente[];
  events: AgentChainEvent[];
  fraseOriginal: string;
}

function calcularDuracao(events: AgentChainEvent[]): number {
  const meaningful = events.filter((e) => e.type !== "round_completed");
  if (meaningful.length === 0) return TAIL_HOLD_FRAMES;
  const starts = computeStepStarts(meaningful, exportStepDurationFrames);
  const last = meaningful[meaningful.length - 1];
  return starts[starts.length - 1] + exportStepDurationFrames(last) + TAIL_HOLD_FRAMES;
}

// Wrapper que fixa o timing de EXPORTAÇÃO (proporcional ao tamanho do
// texto) em vez do timing "ao vivo" usado pelo Player interativo.
const AgentChainExport: React.FC<AgentChainRenderProps> = (props) => (
  <AgentChainComposition {...props} mode="export" />
);

const DEFAULT_PROPS: AgentChainRenderProps = {
  agentes: [],
  events: [],
  fraseOriginal: "",
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="AgentChain"
      component={AgentChainExport}
      fps={FPS}
      width={960}
      height={460}
      durationInFrames={TAIL_HOLD_FRAMES}
      defaultProps={DEFAULT_PROPS}
      calculateMetadata={async ({ props }) => ({
        durationInFrames: calcularDuracao(props.events),
      })}
    />
  );
};
