import React, { useState } from "react";
import { SetupPage } from "./pages/SetupPage";
import { RoundPage } from "./pages/RoundPage";
import type { Agente, CreateRoundResponse, NivelDistorcao } from "./lib/api";
import "./App.css";

interface RoundData {
  roundId: string;
  agentes: Agente[];
  fraseOriginal: string;
  nivelDistorcao: NivelDistorcao;
}

// A tela é controlada aqui via useState simples ("setup" vs "rodada em andamento") —
// não há necessidade de um router para uma PoC com apenas duas telas.
const App: React.FC = () => {
  const [roundData, setRoundData] = useState<RoundData | null>(null);

  const handleStarted = (
    response: CreateRoundResponse,
    frase: string,
    nivel: NivelDistorcao
  ) => {
    setRoundData({
      roundId: response.round_id,
      agentes: response.agentes,
      fraseOriginal: frase,
      nivelDistorcao: nivel,
    });
  };

  return (
    <div className="app-shell">
      {roundData ? (
        <RoundPage
          roundId={roundData.roundId}
          agentes={roundData.agentes}
          fraseOriginal={roundData.fraseOriginal}
          nivelDistorcao={roundData.nivelDistorcao}
          onRestart={() => setRoundData(null)}
        />
      ) : (
        <SetupPage onStarted={handleStarted} />
      )}
    </div>
  );
};

export default App;
