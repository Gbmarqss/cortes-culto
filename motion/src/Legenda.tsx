import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { blocos, Palavra, tema } from "./tema";

// Legenda estilo shorts: bloco de até 4 palavras, a palavra falada cresce e fica amarela.
export const Legenda: React.FC<{ palavras: Palavra[]; altura?: number }> = ({ palavras, altura = 420 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const grupos = React.useMemo(() => blocos(palavras), [palavras]);

  const idx = grupos.findIndex((g, i) => {
    const fim = grupos[i + 1] ? grupos[i + 1][0].s : g[g.length - 1].e + 0.3;
    return t >= g[0].s && t < fim;
  });
  if (idx < 0) return null;
  const grupo = grupos[idx];
  const entrada = spring({ frame: frame - Math.round(grupo[0].s * fps), fps, config: { damping: 14, mass: 0.6 } });

  return (
    <AbsoluteFill style={{ justifyContent: "flex-end", alignItems: "center", paddingBottom: altura }}>
      <div
        style={{
          display: "flex", flexWrap: "wrap", justifyContent: "center", gap: "4px 0", maxWidth: 940,
          transform: `translateY(${interpolate(entrada, [0, 1], [40, 0])}px) scale(${interpolate(entrada, [0, 1], [0.85, 1])})`,
          opacity: entrada,
        }}
      >
        {grupo.map((w, i) => {
          const falando = t >= w.s && t < (grupo[i + 1]?.s ?? w.e + 0.3);
          const pop = spring({ frame: frame - Math.round(w.s * fps), fps, config: { damping: 10, mass: 0.4 } });
          return (
            <span
              key={i}
              style={{
                fontFamily: tema.fonteTexto, fontWeight: 800, fontSize: 78, lineHeight: 1.15,
                color: falando ? tema.destaque : tema.branco,
                transform: `scale(${falando ? interpolate(pop, [0, 1], [1, 1.12]) : 1})`,
                display: "inline-block", margin: "0 16px", transformOrigin: "center bottom",
                WebkitTextStroke: "3px rgba(0,0,0,0.85)", paintOrder: "stroke fill",
                textShadow: "0 6px 18px rgba(0,0,0,0.6)",
              }}
            >
              {w.w}
            </span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
