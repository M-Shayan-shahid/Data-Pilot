import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        // Data Pilot palette — derived from the light, airy data-science reference.
        // `ink` doubles as the near-white canvas tint used for muted tiles.
        ink: "#F4F5F7",
        inkDeep: "#EDEFF2",
        surface: "#FFFFFF",
        panel: "#F1F2F4",
        panelHover: "#E6E8EC",
        accent: "#3A3466",
        accentSoft: "#2B2651",
        plum: "#8B5E76",
        plumSoft: "#F5EDF1",
        iris: "#B4BFD6",
        irisSoft: "#EFF2F8",
        sand: "#E9E1DA",
        sandSoft: "#F7F2EE",
        sky: "#DDF0F7",
        butter: "#F8F1D5",
        teal: "#3F8F8B",
        amber: "#D9A24A",
        violet: "#7D6FA6",
        sage: "#4F7A5A",
        terracotta: "#B5635A",
        mist: "#191825",
        muted: "#6C6C7E",
        line: "#DEE1E6",
        lineSoft: "#EDEFF3",
        danger: "#B2443C",
        warning: "#A2721A",
        success: "#2F7F5F",
      },
      fontFamily: {
        sans: ["var(--font-sans)", "Segoe UI", "system-ui", "sans-serif"],
        display: ["var(--font-sans)", "Segoe UI", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "Consolas", "monospace"],
      },
      boxShadow: {
        soft: "0 12px 40px rgba(25,24,37,0.10)",
        glow: "0 0 0 1px rgba(58,52,102,0.16), 0 16px 32px -14px rgba(58,52,102,0.35)",
        panel: "0 1px 2px rgba(25,24,37,0.04), 0 10px 28px -22px rgba(25,24,37,0.35)",
        lift: "0 2px 4px rgba(25,24,37,0.04), 0 18px 40px -24px rgba(25,24,37,0.30)",
      },
      backgroundImage: {
        "accent-gradient": "linear-gradient(135deg, #3A3466 0%, #6A62A8 100%)",
        "plum-gradient": "linear-gradient(135deg, #8B5E76 0%, #B98AA0 100%)",
        "panel-gradient": "linear-gradient(160deg, #FFFFFF 0%, #F7F8FA 100%)",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: "0", transform: "translateY(14px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "fade-in": {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        "scale-in": {
          "0%": { opacity: "0", transform: "scale(0.96)" },
          "100%": { opacity: "1", transform: "scale(1)" },
        },
        "slide-in-right": {
          "0%": { opacity: "0", transform: "translateX(24px)" },
          "100%": { opacity: "1", transform: "translateX(0)" },
        },
        shimmer: {
          "0%": { backgroundPosition: "-200% 0" },
          "100%": { backgroundPosition: "200% 0" },
        },
        float: {
          "0%, 100%": { transform: "translateY(0)" },
          "50%": { transform: "translateY(-8px)" },
        },
        "typing-bounce": {
          "0%, 80%, 100%": { transform: "translateY(0)", opacity: "0.4" },
          "40%": { transform: "translateY(-4px)", opacity: "1" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.55s cubic-bezier(0.16,1,0.3,1) both",
        "fade-in": "fade-in 0.4s ease both",
        "scale-in": "scale-in 0.3s cubic-bezier(0.16,1,0.3,1) both",
        "slide-in-right": "slide-in-right 0.4s cubic-bezier(0.16,1,0.3,1) both",
        shimmer: "shimmer 2.4s linear infinite",
        float: "float 7s ease-in-out infinite",
        "typing-bounce": "typing-bounce 1.2s infinite",
      },
    },
  },
  plugins: [],
};

export default config;
