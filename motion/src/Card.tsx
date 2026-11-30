import React from "react";
import {
  AbsoluteFill, interpolate, OffthreadVideo, spring, staticFile, useCurrentFrame, useVideoConfig,
} from "remotion";
import { Palavra, tema } from "./tema";

export type CardProps = {
  video: string; // corte limpo usado de fundo (com o áudio do pregador)
  inicio: number; // segundos dentro do vídeo
  fim: number;
  palavras: Palavra[]; // tempos no relógio do vídeo (o template desloca pelo `inicio`)
  referencia?: string; // ex: "2 Coríntios 3.17"
  autor?: string; // ex: "Pr. Luciano Manga"
};

export const CAUDA = 1.2; // segundos de respiro no fim

// Card de frase: fundo desfocado do próprio culto, frase grande que acende palavra a palavra junto com a fala.
export const Card: React.FC<CardProps> = ({ video, inicio, fim, palavras, referencia, autor }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = frame / fps;
  const ws = palavras.filter((w) => w.s >= inicio - 0.05 && w.s < fim).map((w) => ({ ...w, s: w.s - inicio, e: w.e - inicio }));
  const n = ws.reduce((a, w) => a + w.w.length + 1, 0);
  const tamanho = n > 160 ? 58 : n > 110 ? 66 : n > 70 ? 76 : 88;

  const abre = spring({ frame, fps, config: { damping: 18 } });
  const fecha = interpolate(frame, [durationInFrames - fps * 0.6, durationInFrames - 1], [1, 0], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  const rodape = spring({ frame: frame - Math.round(0.6 * fps), fps, config: { damping: 16 } });

  return (
    <AbsoluteFill style={{ backgroundColor: "black", opacity: fecha }}>
      <OffthreadVideo
        src={staticFile(video)}
        startFrom={Math.round(inicio * fps)}
        endAt={Math.round(fim * fps) + Math.round(CAUDA * fps)}
        style={{ filter: "blur(22px) brightness(0.55)", transform: "scale(1.15)" }}
      />
      <AbsoluteFill style={{ background: `linear-gradient(160deg, ${tema.azul}cc 0%, rgba(0,0,0,0.35) 55%, rgba(0,0,0,0.75) 100%)` }} />

      <AbsoluteFill style={{ padding: "0 90px", justifyContent: "center" }}>
        <div style={{ opacity: abre, transform: `translateY(${interpolate(abre, [0, 1], [50, 0])}px)` }}>
          <div style={{ fontFamily: tema.fonteCitacao, fontSize: 220, lineHeight: 0.6, color: tema.destaque, height: 110 }}>“</div>
          <div style={{ fontFamily: tema.fonteCitacao, fontStyle: "italic", fontWeight: 700, fontSize: tamanho, lineHeight: 1.25 }}>
            {ws.map((w, i) => {
              const dito = t >= w.s;
              return (
                <span key={i} style={{ color: dito ? tema.branco : "rgba(255,255,255,0.32)", transition: "none" }}>
                  {w.w}{" "}
                </span>
              );
            })}
          </div>
          <div
            style={{
              marginTop: 60, opacity: rodape, transform: `translateX(${interpolate(rodape, [0, 1], [-40, 0])}px)`,
              fontFamily: tema.fonteTexto, color: tema.branco,
            }}
          >
            <div style={{ width: 90, height: 8, background: tema.destaque, borderRadius: 4, marginBottom: 26 }} />
            {autor ? <div style={{ fontWeight: 800, fontSize: 46 }}>{autor}</div> : null}
            {referencia ? <div style={{ fontWeight: 600, fontSize: 38, opacity: 0.85, marginTop: 8 }}>{referencia}</div> : null}
          </div>
        </div>
      </AbsoluteFill>

      <AbsoluteFill style={{ justifyContent: "flex-start", alignItems: "center", paddingTop: 140 }}>
        <div style={{ fontFamily: tema.fonteTexto, fontWeight: 800, fontSize: 34, letterSpacing: 8, color: tema.branco, opacity: 0.9 * abre }}>
          {tema.marca.toUpperCase()}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
