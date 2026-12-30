// Identidade visual dos templates. Ajuste aqui as cores e fontes da igreja.
import "@fontsource/montserrat/600.css";
import "@fontsource/montserrat/800.css";
import "@fontsource/playfair-display/700.css";
import "@fontsource/playfair-display/700-italic.css";

export const tema = {
  azul: "#1B2BD1", // azul da vinheta da PIB Madureira
  destaque: "#FFE066", // palavra falada no momento
  branco: "#FFFFFF",
  sombra: "rgba(0,0,0,0.55)",
  fonteTexto: "Montserrat, sans-serif",
  fonteCitacao: "'Playfair Display', serif",
  marca: "PIB Madureira",
};

export type Palavra = { w: string; s: number; e: number };
