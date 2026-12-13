/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { DEFAULT: "#24394B", 50: "#EEF2F5", 100: "#D9E1E8", 200: "#B3C3D1", 400: "#5B7389", 600: "#24394B", 700: "#1C2D3C", 800: "#15222E", 900: "#0E1720" },
        ivory: { DEFAULT: "#F7F5EF", 100: "#FBFAF6", 200: "#F7F5EF", 300: "#EFEBE0", 400: "#E4DED0" },
        gold: { DEFAULT: "#B39A6B", 50: "#F7F2E9", 100: "#EDE3D0", 300: "#CDB991", 500: "#B39A6B", 600: "#9A8152", 700: "#7A6640" },
        forest: { DEFAULT: "#506E62", 50: "#EDF2EF", 100: "#D6E2DC", 300: "#8FA99E", 500: "#506E62", 600: "#42594F", 700: "#33463E" },
        charcoal: { DEFAULT: "#292929", 400: "#6B6B6B", 300: "#8F8F8F", 200: "#BDBDBD" },
      },
      fontFamily: {
        sans: ["Pretendard Variable", "Pretendard", "Noto Sans KR", "system-ui", "sans-serif"],
        serif: ["Cormorant Garamond", "Noto Serif KR", "Georgia", "serif"],
      },
      boxShadow: { card: "0 1px 2px rgba(36,57,75,0.04), 0 1px 1px rgba(36,57,75,0.03)" },
    },
  },
  plugins: [],
};
