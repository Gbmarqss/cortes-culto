import React from "react";
import { Composition } from "remotion";
import { Card, CardProps, CAUDA } from "./Card";

const FPS = 30;

// Os props reais vêm dos JSON gerados pelo script Python (python -m cortes motion ...).
export const Root: React.FC = () => (
    <Composition
      id="Card"
      component={Card}
      width={1080}
      height={1920}
      fps={FPS}
      durationInFrames={FPS * 10}
      defaultProps={{ video: "exemplo.mp4", inicio: 0, fim: 8, palavras: [], referencia: "Livro 1.1", autor: "Pr. Nome" } as CardProps}
      calculateMetadata={({ props }) => ({ durationInFrames: Math.ceil((props.fim - props.inicio + CAUDA) * FPS) })}
    />
);
