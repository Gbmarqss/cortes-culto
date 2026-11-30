import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { tema } from "./tema";

// Faixa com nome do pregador e referência bíblica: entra pela esquerda e sai após `duracao` segundos.
export const Faixa: React.FC<{ nome: string; referencia?: string; inicio?: number; duracao?: number }> = ({
  nome, referencia, inicio = 0.4, duracao = 4.5,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const f0 = Math.round(inicio * fps);
  const f1 = Math.round((inicio + duracao) * fps);
  const entra = spring({ frame: frame - f0, fps, config: { damping: 16 } });
  const sai = spring({ frame: frame - f1, fps, config: { damping: 16 } });
  const p = entra - sai;
  if (p <= 0.001) return null;

  return (
    <AbsoluteFill style={{ justifyContent: "flex-start", paddingTop: 230, paddingLeft: 60 }}>
      <div style={{ transform: `translateX(${interpolate(p, [0, 1], [-700, 0])}px)`, opacity: p, display: "flex", flexDirection: "column", alignItems: "flex-start" }}>
        <div
          style={{
            background: tema.azul, color: tema.branco, fontFamily: tema.fonteTexto, fontWeight: 800,
            fontSize: 48, padding: "18px 30px", borderRadius: "14px 14px 14px 0", display: "inline-block",
            boxShadow: "0 10px 30px rgba(0,0,0,0.35)",
          }}
        >
          {nome}
        </div>
        {referencia ? (
          <div
            style={{
              background: tema.branco, color: tema.azul, fontFamily: tema.fonteTexto, fontWeight: 600,
              fontSize: 36, padding: "10px 26px", borderRadius: "0 0 14px 14px", display: "inline-block",
            }}
          >
            {referencia}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
