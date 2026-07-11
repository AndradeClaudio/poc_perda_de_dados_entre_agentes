import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export type AgentStatus = "idle" | "receiving" | "thinking" | "sent" | "error";

export interface AgentNodeProps {
  nome: string;
  personalidade: string;
  avatar: string;
  status: AgentStatus;
  /** Frame local (0 no início do passo atual) usado para animações de entrada/pulso. */
  localFrame: number;
  /** Largura do nó em px -- encolhe conforme a quantidade de agentes aumenta. */
  width: number;
  /** É a última pessoa da cadeia -- quem efetivamente executa a demanda. */
  isLast?: boolean;
  /** É o nó de origem (CIO) -- quem emitiu a demanda original, antes de qualquer agente. */
  isOrigin?: boolean;
}

// Paleta neutra: bordas sólidas finas, sem gradiente/glow -- os estados se
// diferenciam por cor de borda e pela etiqueta, não por efeitos visuais.
const STATUS_STYLES: Record<AgentStatus, { border: string; label: string }> = {
  idle: { border: "#b7b7b0", label: "aguardando" },
  receiving: { border: "#3d6f93", label: "recebendo" },
  thinking: { border: "#93590f", label: "pensando" },
  sent: { border: "#2b6b45", label: "enviou" },
  error: { border: "#a3241f", label: "erro" },
};

const ACCENT = "#a8241f";
const TEXT = "#1c1c1a";
const TEXT_MUTED = "#63625c";

// Para o executor (última pessoa da cadeia), os rótulos mudam de tom:
// ele não "repassa", ele executa a demanda.
const LAST_AGENT_LABELS: Partial<Record<AgentStatus, string>> = {
  thinking: "executando",
  sent: "demanda executada",
};

export const AgentNode: React.FC<AgentNodeProps> = ({
  nome,
  personalidade,
  avatar,
  status,
  localFrame,
  width,
  isLast = false,
  isOrigin = false,
}) => {
  const { fps } = useVideoConfig();
  const style = STATUS_STYLES[status];
  const label = isOrigin
    ? "origem da demanda"
    : (isLast && LAST_AGENT_LABELS[status]) || style.label;
  const borderColor = isOrigin ? ACCENT : isLast ? TEXT : style.border;
  const avatarSize = Math.max(52, Math.min(92, width * 0.62));
  const fontScale = Math.max(0.65, Math.min(1, width / 150));

  const pulse =
    status === "thinking"
      ? interpolate(Math.sin((localFrame / fps) * 8), [-1, 1], [0.97, 1.03])
      : 1;

  const pop = spring({
    frame: localFrame,
    fps,
    config: { damping: 14, stiffness: 130 },
  });

  const shake =
    status === "error"
      ? Math.sin(localFrame * 3) * interpolate(localFrame, [0, 10, 20], [5, 5, 0], {
          extrapolateRight: "clamp",
        })
      : 0;

  const scale = status === "idle" ? 1 : 0.95 + 0.05 * pop * pulse;

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        width,
        transform: `translateX(${shake}px) scale(${scale})`,
      }}
    >
      <div
        style={{
          width: avatarSize,
          height: avatarSize,
          borderRadius: "50%",
          background: "#ffffff",
          border: `2px solid ${borderColor}`,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontSize: avatarSize * 0.46,
          position: "relative",
        }}
      >
        {avatar}
      </div>
      <div
        style={{
          marginTop: 10,
          fontWeight: 700,
          fontSize: 14 * fontScale,
          color: TEXT,
          textAlign: "center",
        }}
      >
        {nome}
      </div>
      {(isOrigin || isLast) && (
        <div
          style={{
            fontSize: 9 * fontScale,
            fontWeight: 700,
            color: isOrigin ? ACCENT : TEXT,
            letterSpacing: 0.05,
            textTransform: "uppercase",
          }}
        >
          {isOrigin ? "origem" : "executor(a)"}
        </div>
      )}
      <div
        style={{
          fontSize: 11 * fontScale,
          color: TEXT_MUTED,
          textAlign: "center",
          maxWidth: width - 10,
          minHeight: 28,
        }}
      >
        {personalidade}
      </div>
      <div
        style={{
          marginTop: 4,
          fontSize: 10 * fontScale,
          fontWeight: 700,
          padding: "2px 8px",
          borderRadius: 2,
          border: `1px solid ${borderColor}`,
          background: "#ffffff",
          color: borderColor,
          textTransform: "uppercase",
          letterSpacing: 0.03,
          opacity: isOrigin || status !== "idle" ? 1 : 0,
        }}
      >
        {label}
      </div>
    </div>
  );
};
