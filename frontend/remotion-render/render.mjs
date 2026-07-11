#!/usr/bin/env node
/**
 * Renderiza o vídeo final de uma rodada já concluída.
 *
 * Busca o round completo no backend (GET /rounds/{id}), reconstrói a
 * sequência de eventos (recebendo/pensando/enviado por agente, na ordem da
 * trilha) a partir do histórico persistido, e usa o @remotion/renderer para
 * gerar um .mp4 com a mesma composição usada no Player ao vivo -- só que
 * com timing proporcional ao tamanho do texto (ver Root.tsx), já que aqui
 * não há mais ninguém "pausando" a timeline manualmente.
 *
 * Uso: node render.mjs <round_id> <output_path> [api_base_url]
 */
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function montarEventos(trilhaOrdenada) {
  const eventos = [];
  for (const item of trilhaOrdenada) {
    const { agente, mensagem } = item;
    if (!mensagem) continue;
    eventos.push({
      type: "agent_receiving",
      agent_id: agente.id,
      ordem: agente.ordem,
      frase_recebida: mensagem.frase_recebida,
    });
    eventos.push({ type: "agent_thinking", agent_id: agente.id, ordem: agente.ordem });
    if (mensagem.erro) {
      eventos.push({
        type: "agent_error",
        agent_id: agente.id,
        ordem: agente.ordem,
        erro: mensagem.erro,
      });
    }
    eventos.push({
      type: "agent_sent",
      agent_id: agente.id,
      ordem: agente.ordem,
      frase_enviada: mensagem.frase_enviada,
    });
  }
  return eventos;
}

async function main() {
  const [, , roundId, outputPath, apiBaseUrlArg] = process.argv;
  if (!roundId || !outputPath) {
    console.error("Uso: node render.mjs <round_id> <output_path> [api_base_url]");
    process.exit(1);
  }
  const apiBaseUrl = apiBaseUrlArg || process.env.API_BASE_URL || "http://localhost:8000";

  console.log(`Buscando round ${roundId} em ${apiBaseUrl}...`);
  const res = await fetch(`${apiBaseUrl}/rounds/${roundId}`);
  if (!res.ok) {
    throw new Error(`Falha ao buscar round ${roundId}: HTTP ${res.status}`);
  }
  const round = await res.json();

  if (round.status !== "concluida") {
    throw new Error(
      `Round ${roundId} ainda não foi concluído (status="${round.status}") -- só é possível exportar vídeo de uma rodada finalizada.`
    );
  }

  const trilhaOrdenada = [...round.trilha].sort((a, b) => a.agente.ordem - b.agente.ordem);
  const agentes = trilhaOrdenada.map((item) => ({
    id: item.agente.id,
    ordem: item.agente.ordem,
    nome: item.agente.nome,
    personalidade: item.agente.personalidade,
    avatar: item.agente.avatar,
  }));
  const events = montarEventos(trilhaOrdenada);

  const inputProps = {
    agentes,
    events,
    fraseOriginal: round.frase_original,
  };

  console.log("Empacotando a composição Remotion...");
  const bundleLocation = await bundle({
    entryPoint: path.join(__dirname, "index.ts"),
  });

  console.log("Selecionando composição e calculando duração...");
  const composition = await selectComposition({
    serveUrl: bundleLocation,
    id: "AgentChain",
    inputProps,
  });

  console.log(`Renderizando ${composition.durationInFrames} frames em ${outputPath}...`);
  await renderMedia({
    composition,
    serveUrl: bundleLocation,
    codec: "h264",
    outputLocation: outputPath,
    inputProps,
  });

  console.log(`Vídeo salvo em: ${outputPath}`);
}

main().catch((err) => {
  console.error("Falha ao renderizar vídeo:", err);
  process.exit(1);
});
