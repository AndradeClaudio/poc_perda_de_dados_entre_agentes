import React, { useState } from "react";
import { createRound, type CreateRoundResponse, type NivelDistorcao } from "../lib/api";

export interface SetupPageProps {
  onStarted: (
    response: CreateRoundResponse,
    frase: string,
    nivel: NivelDistorcao
  ) => void;
}

const NIVEL_OPTIONS: { value: NivelDistorcao; label: string; hint: string }[] = [
  { value: "fiel", label: "Fiel", hint: "a demanda chega intacta até a execução" },
  { value: "neutro", label: "Neutro", hint: "pequenos ruídos de comunicação pelo caminho" },
  { value: "criativo", label: "Criativo", hint: "cada um interpreta (e distorce) do seu jeito" },
];

export const SetupPage: React.FC<SetupPageProps> = ({ onStarted }) => {
  const [frase, setFrase] = useState("");
  const [numAgentes, setNumAgentes] = useState(4);
  const [nivel, setNivel] = useState<NivelDistorcao>("neutro");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!frase.trim()) {
      setError("Digite a demanda que você quer passar adiante.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await createRound({
        frase: frase.trim(),
        num_agentes: numAgentes,
        nivel_distorcao: nivel,
      });
      onStarted(res, frase.trim(), nivel);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível iniciar a rodada. Verifique se o backend está rodando."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="setup-page">
      <div className="setup-card">
        <h1>📋 Passa a Demanda entre Agentes de IA</h1>
        <p className="subtitle">
          A demanda nasce no CIO e vai passando por uma cadeia de profissionais de IA,
          cada um com sua própria personalidade, até chegar em quem vai executá-la.
        </p>

        <form onSubmit={handleSubmit}>
          <label className="field-label" htmlFor="frase">
            Demanda do CIO
          </label>
          <textarea
            id="frase"
            className="frase-input"
            value={frase}
            onChange={(e) => setFrase(e.target.value)}
            placeholder="Ex: O CIO quer o relatório do faturamento dos últimos 12 meses!"
            rows={3}
            maxLength={300}
          />

          <label className="field-label" htmlFor="numAgentes">
            Número de agentes: <strong>{numAgentes}</strong>
          </label>
          <input
            id="numAgentes"
            type="range"
            min={2}
            max={8}
            step={1}
            value={numAgentes}
            onChange={(e) => setNumAgentes(Number(e.target.value))}
          />
          <div className="range-scale">
            {Array.from({ length: 7 }, (_, i) => i + 2).map((n) => (
              <span key={n} className={n === numAgentes ? "active" : ""}>
                {n}
              </span>
            ))}
          </div>

          <label className="field-label">Nível de distorção</label>
          <div className="nivel-options">
            {NIVEL_OPTIONS.map((opt) => (
              <button
                type="button"
                key={opt.value}
                className={`nivel-option ${nivel === opt.value ? "selected" : ""}`}
                onClick={() => setNivel(opt.value)}
              >
                <span className="nivel-label">{opt.label}</span>
                <span className="nivel-hint">{opt.hint}</span>
              </button>
            ))}
          </div>

          {error && <div className="error-banner">{error}</div>}

          <button type="submit" className="start-button" disabled={loading}>
            {loading ? "Iniciando..." : "🚀 Passar a demanda adiante"}
          </button>
        </form>
      </div>
    </div>
  );
};
