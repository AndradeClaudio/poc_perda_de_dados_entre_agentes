import React, { useEffect, useMemo, useRef, useState } from "react";
import { Player, type PlayerRef } from "@remotion/player";
import { AgentChainComposition } from "../remotion/AgentChainComposition";
import { useAgentChainSocket } from "../hooks/useAgentChainSocket";
import {
  renderRound,
  renderedVideoUrl,
  type Agente,
  type NivelDistorcao,
} from "../lib/api";
import {
  FPS,
  THINKING_NOMINAL_FRAMES,
  computeStepStarts,
  holdMsFor,
  stepDurationFrames,
} from "../lib/frameTiming";

export interface RoundPageProps {
  roundId: string;
  agentes: Agente[];
  fraseOriginal: string;
  nivelDistorcao: NivelDistorcao;
  onRestart: () => void;
}

const MAX_EXPECTED_STEPS_PER_AGENT = 3; // receiving + thinking + sent (ou error)

export const RoundPage: React.FC<RoundPageProps> = ({
  roundId,
  agentes,
  fraseOriginal,
  nivelDistorcao,
  onRestart,
}) => {
  const { events, isConnected, isCompleted, result, error } =
    useAgentChainSocket(roundId);

  const playerRef = useRef<PlayerRef>(null);

  const meaningfulEvents = useMemo(
    () => events.filter((e) => e.type !== "round_completed"),
    [events]
  );
  const stepStarts = useMemo(
    () => computeStepStarts(meaningfulEvents),
    [meaningfulEvents]
  );

  // O WebSocket pode entregar eventos mais rápido do que dá para ler o
  // balão de fala (o LLM às vezes responde quase instantaneamente). Em vez
  // de pular direto para o evento mais recente assim que ele chega, os
  // eventos ficam numa fila (`meaningfulEvents`) e são "consumidos" um a um
  // no próprio ritmo de leitura -- `playbackIndex` é o passo realmente
  // exibido na tela, sempre <= ao que já chegou.
  const [playbackIndex, setPlaybackIndex] = useState(-1);
  const advanceTimer = useRef<number | null>(null);

  useEffect(() => {
    if (playbackIndex >= meaningfulEvents.length - 1) return;
    if (advanceTimer.current !== null) return;

    const isFirst = playbackIndex === -1;
    const delay = isFirst ? 0 : holdMsFor(meaningfulEvents[playbackIndex].type);

    advanceTimer.current = window.setTimeout(() => {
      advanceTimer.current = null;
      setPlaybackIndex((i) => i + 1);
    }, delay);

    return () => {
      if (advanceTimer.current !== null) {
        window.clearTimeout(advanceTimer.current);
        advanceTimer.current = null;
      }
    };
  }, [playbackIndex, meaningfulEvents]);

  const durationInFrames = Math.max(
    agentes.length * MAX_EXPECTED_STEPS_PER_AGENT * THINKING_NOMINAL_FRAMES,
    THINKING_NOMINAL_FRAMES * 2
  );

  useEffect(() => {
    const player = playerRef.current;
    const ev = meaningfulEvents[playbackIndex];
    if (!player || !ev) return;

    player.seekTo(stepStarts[playbackIndex]);
    player.play();

    // "agent_thinking" não tem duração fixa -- o tempo real é o da chamada
    // ao LLM no backend, que é variável. Em vez de pausar depois de uma
    // janela fixa (o que fazia a animação "congelar" esperando o próximo
    // evento em rodadas mais lentas), deixamos ela tocando/pulsando até o
    // próximo passo da fila ser exibido.
    if (ev.type === "agent_thinking") return;

    const durationFrames = stepDurationFrames(ev.type);
    const timeoutMs = (durationFrames / FPS) * 1000;
    const timer = setTimeout(() => {
      player.pause();
    }, timeoutMs);

    return () => clearTimeout(timer);
  }, [playbackIndex, meaningfulEvents, stepStarts]);

  const playbackCaughtUp = playbackIndex >= meaningfulEvents.length - 1;

  const [openAccordionId, setOpenAccordionId] = useState<string | null>(null);

  const [exportState, setExportState] = useState<"idle" | "loading" | "done" | "error">(
    "idle"
  );
  const [videoUrl, setVideoUrl] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const handleExport = async () => {
    setExportState("loading");
    setExportError(null);
    try {
      const res = await renderRound(roundId);
      setVideoUrl(renderedVideoUrl(res.video_url));
      setExportState("done");
    } catch (err) {
      setExportError(
        err instanceof Error ? err.message : "Não foi possível exportar o vídeo."
      );
      setExportState("error");
    }
  };

  return (
    <div className="round-page">
      <div className="round-header">
        <button className="link-button" onClick={onRestart}>
          ← nova rodada
        </button>
        <div className="round-header-badges">
          <span className={`nivel-badge nivel-${nivelDistorcao}`}>
            modo: {nivelDistorcao}
          </span>
          <div className={`conn-status ${isConnected ? "on" : "off"}`}>
            {isConnected ? "conectado" : isCompleted ? "finalizado" : "conectando..."}
          </div>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <div className="player-wrapper">
        <Player
          ref={playerRef}
          component={
            AgentChainComposition as unknown as React.ComponentType<Record<string, unknown>>
          }
          inputProps={{
            agentes,
            events,
            fraseOriginal,
          }}
          durationInFrames={durationInFrames}
          compositionWidth={960}
          compositionHeight={460}
          fps={FPS}
          style={{ width: "100%", borderRadius: 2 }}
          controls={false}
          loop={false}
          clickToPlay={false}
        />
      </div>

      {isCompleted && result && playbackCaughtUp && (
        <div className="result-section">
          <h2>✅ Demanda executada!</h2>

          {result.frase_original === result.frase_final ? (
            <div className="fidelity-badge success">
              ✅ A demanda chegou intacta até a execução.
            </div>
          ) : (
            <div className="fidelity-badge warn">
              ⚠️ A demanda mudou pelo caminho — compare abaixo o que foi pedido e o que
              chegou para execução.
            </div>
          )}

          <div className="frase-compare">
            <div className="frase-box original">
              <span className="frase-tag">Demanda original</span>
              <p>{result.frase_original}</p>
            </div>
            <div className="frase-arrow">➜</div>
            <div className="frase-box final">
              <span className="frase-tag">Demanda executada</span>
              <p>{result.frase_final}</p>
            </div>
          </div>

          <h3>Trilha completa</h3>
          <div className="accordion">
            {result.trilha
              .slice()
              .sort((a, b) => a.agente.ordem - b.agente.ordem)
              .map((item, idx, arr) => {
                const { agente, mensagem } = item;
                const isOpen = openAccordionId === agente.id;
                const isLast = idx === arr.length - 1;
                return (
                  <div className="accordion-item" key={agente.id}>
                    <button
                      className="accordion-trigger"
                      onClick={() => setOpenAccordionId(isOpen ? null : agente.id)}
                    >
                      <span className="avatar">{agente.avatar}</span>
                      <span className="accordion-title">
                        {agente.ordem}. {agente.nome}
                        {isLast && <span className="executor-tag">🎯 executor(a)</span>}
                      </span>
                      <span className="chevron">{isOpen ? "▲" : "▼"}</span>
                    </button>
                    {isOpen && (
                      <div className="accordion-body">
                        <p className="personalidade">{agente.personalidade}</p>
                        <div className="recebido-enviado">
                          <div>
                            <span className="mini-tag">Recebeu</span>
                            <p>{mensagem?.frase_recebida ?? "—"}</p>
                          </div>
                          <div>
                            <span className="mini-tag">{isLast ? "Executou" : "Repassou"}</span>
                            <p>{mensagem?.frase_enviada ?? "—"}</p>
                          </div>
                          {mensagem?.erro && (
                            <div className="erro-tag">⚠️ {mensagem.erro}</div>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
          </div>

          <div className="export-section">
            {exportState !== "done" && (
              <button
                className="export-button"
                onClick={handleExport}
                disabled={exportState === "loading"}
              >
                {exportState === "loading"
                  ? "Renderizando vídeo... isso pode levar um tempo"
                  : "🎬 Exportar vídeo da simulação"}
              </button>
            )}

            {exportState === "error" && exportError && (
              <div className="error-banner">{exportError}</div>
            )}

            {exportState === "done" && videoUrl && (
              <div className="export-done">
                <video controls src={videoUrl} className="export-video" />
                <a
                  className="export-download"
                  href={videoUrl}
                  download={`demanda-round-${roundId}.mp4`}
                >
                  ⬇️ Baixar vídeo (.mp4)
                </a>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
