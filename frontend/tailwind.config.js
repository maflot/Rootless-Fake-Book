/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        stand: {
          bg: "#0c0f16",
          surface: "#141923",
          elevated: "#1b2230",
          border: "#283244",
          amber: "#e5a944",
          amberDim: "#b8822a",
          ivory: "#f4f1ea",
          muted: "#95a0b3",
          paper: "#fffdf8",
        },
      },
    },
  },
  plugins: [],
};
