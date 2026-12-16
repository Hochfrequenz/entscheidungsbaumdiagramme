/** @type {import("tailwindcss").Config} */
export default {
  content: ["./src/**/*.{html,js,svelte,ts}"],
  theme: {
    extend: {
      screens: {
        // Width from which the header has room for the word "MCP" (measured in Chromium with Roboto loaded).
        mcpword: "1880px",
        // Width from which Export SVG, Export PUML and Ausloggen show their words.
        hdrwords: "1680px",
      },
      colors: {
        primary: "#8ba2d7",
        secondary: "#c2cee9",
        off_white: "#e7e6e5",
        ahb_primary: "#ff569c",
        ahb_secondary: "#F4E0E1",
        ahb_tone: "#ebbec1",
        bedingungsbaum_primary: "#e5bd5c",
        bedingungsbaum_secondary: "#F4E2B9",
        ebd_primary: "#8BA2D7",
        ebd_secondary: "#C2CEE9",
        fristenkalender_primary: "#abdcd3",
        fristenkalender_secondary: "#D4EDE8",
        fristenkalender_tone: "#73B2A5",
        mako_primary: "#aca3e1",
        weichesschwarz: "#25241D",
      },
    },
    fontFamily: {
      sans: ["Roboto", "Helvetica", "Arial", "sans-serif"],
      mono: ["Roboto Mono", "monospace"],
    },
    fontWeight: {
      normal: 400,
      medium: 500,
      bold: 700,
    },
  },
  plugins: [],
};
