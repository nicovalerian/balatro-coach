/** @type {import('tailwindcss').Config} */
const rgb = (name) => `rgb(var(--${name}) / <alpha-value>)`;

module.exports = {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      colors: {
        border: "hsl(var(--border))",
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        secondary: {
          DEFAULT: "hsl(var(--secondary))",
          foreground: "hsl(var(--secondary-foreground))",
        },
        destructive: {
          DEFAULT: "hsl(var(--destructive))",
          foreground: "hsl(var(--destructive-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        accent: {
          DEFAULT: "hsl(var(--accent-hsl))",
          foreground: "hsl(var(--foreground))",
        },
        popover: {
          DEFAULT: "hsl(var(--popover))",
          foreground: "hsl(var(--popover-foreground))",
        },
        card: {
          DEFAULT: "hsl(var(--card))",
          foreground: "hsl(var(--card-foreground))",
        },
        // Balatro palette, driven by the RGB triplets in index.css
        ink: {
          DEFAULT: rgb("ink"),
          muted: rgb("ink-muted"),
          subtle: rgb("ink-subtle"),
        },
        gold: { DEFAULT: rgb("gold"), soft: rgb("gold-soft") },
        chips: rgb("chips"),
        mult: rgb("mult"),
        sky: rgb("sky"),
        felt: { glow: rgb("felt-glow") },
        suit: {
          heart: rgb("suit-heart"),
          diamond: rgb("suit-diamond"),
          club: rgb("suit-club"),
          spade: rgb("suit-spade"),
        },
        line: {
          DEFAULT: rgb("rule"),
          strong: rgb("rule-2"),
        },
        amber: { DEFAULT: rgb("accent"), soft: rgb("accent-soft"), ink: rgb("accent-ink") },
        cool: { DEFAULT: rgb("cool"), soft: rgb("cool-soft") },
        ok: { DEFAULT: rgb("ok"), soft: rgb("ok-soft") },
        bad: { DEFAULT: rgb("bad"), soft: rgb("bad-soft") },
        paper: { DEFAULT: rgb("paper"), 2: rgb("paper-2"), 3: rgb("paper-3") },
        control: rgb("control"),
        money: rgb("money"),
        orange: rgb("orange"),
        "chips-text": rgb("chips-text"),
        "mult-text": rgb("mult-text"),
      },
      borderRadius: {
        shell: "var(--radius-shell)",
        panel: "var(--radius-panel)",
        control: "var(--radius-control)",
        lg: "var(--radius-panel)",
        md: "var(--radius-control)",
        sm: "var(--radius-chip)",
      },
      fontFamily: {
        sans: ["Host Grotesk", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "monospace"],
        pixel: ["M6x11plus", "Host Grotesk", "monospace"],
      },
      transitionTimingFunction: {
        out: "var(--ease-out)",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
