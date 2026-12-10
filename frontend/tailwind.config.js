/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Apple-inspired obsidian / liquid-glass dark palette
        bg:              "#050608",
        surface:         "#0d1017",
        "surface-2":     "#141824",
        "surface-3":     "#1c2233",
        border:          "rgba(255, 255, 255, 0.08)",
        "border-strong": "rgba(255, 255, 255, 0.16)",
        muted:           "#8692a6",
        "muted-2":       "#5c667a",
        text:            "#f5f7fa",
        "text-dim":      "#b4bfd4",
        accent:          "#0a84ff",
        "accent-2":      "#bf5af2",
        bull:            "#30d158",
        bear:            "#ff453a",
        warn:            "#ff9f0a",
        gold:            "#ffd60a",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "-apple-system", "BlinkMacSystemFont", "SF Pro Display", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        card:        "0 1px 0 rgba(255,255,255,0.06) inset, 0 8px 24px -8px rgba(0,0,0,0.55)",
        "card-lg":   "0 1px 0 rgba(255,255,255,0.08) inset, 0 20px 48px -12px rgba(0,0,0,0.7)",
        "glass":     "0 1px 0 rgba(255,255,255,0.08) inset, 0 -1px 0 rgba(0,0,0,0.35) inset, 0 12px 32px -8px rgba(0,0,0,0.6)",
        glow:        "0 0 0 1px rgba(10,132,255,0.35), 0 0 28px rgba(10,132,255,0.16)",
        "glow-bull": "0 0 0 1px rgba(48,209,88,0.3), 0 0 24px rgba(48,209,88,0.12)",
        "glow-bear": "0 0 0 1px rgba(255,69,58,0.3), 0 0 24px rgba(255,69,58,0.12)",
      },
      letterSpacing: {
        tightest: "-0.03em",
      },
    },
  },
  plugins: [],
};
