import React from "react";
import { AbsoluteFill, OffthreadVideo, staticFile } from "remotion";
import { Faixa } from "./Faixa";
import { Legenda } from "./Legenda";
import { Palavra } from "./tema";

export type CorteProps = {
  video: string; // arquivo (sem legenda gravada) dentro da --public-dir
  duracao: number; // segundos
  palavras: Palavra[]; // tempos já no relógio do corte
  pregador?: string;
  referencia?: string;
};

// Corte vertical: vídeo limpo + faixa com nome/versículo no início + legenda animada.
export const Corte: React.FC<CorteProps> = ({ video, palavras, pregador, referencia }) => (
  <AbsoluteFill style={{ backgroundColor: "black" }}>
    <OffthreadVideo src={staticFile(video)} />
    {/* degradê embaixo pra legenda ler bem em qualquer fundo */}
    <AbsoluteFill style={{ background: "linear-gradient(to top, rgba(0,0,0,0.55) 0%, rgba(0,0,0,0) 38%)" }} />
    {pregador ? <Faixa nome={pregador} referencia={referencia} /> : null}
    <Legenda palavras={palavras} />
  </AbsoluteFill>
);
