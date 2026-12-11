/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        synapse: {
          bg: '#05080D',
          bgSecondary: '#0A111B',
          panel: '#0D1723',
          accent: '#00D9FF',
          accentBlue: '#168BFF',
          success: '#00E5A8',
          warning: '#FFB547',
          critical: '#FF455C',
          text: '#E8F4FF',
          textMuted: '#8196AA',
        },
      },
      fontFamily: {
        hud: ['"Rajdhani"', '"Space Grotesk"', 'sans-serif'],
        sans: ['"Inter"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      boxShadow: {
        hud: '0 0 24px rgba(0, 217, 255, 0.12)',
        hudStrong: '0 0 32px rgba(0, 217, 255, 0.25)',
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'scanline': 'scanline 4s linear infinite',
      },
      keyframes: {
        scanline: {
          '0%': { transform: 'translateY(-100%)' },
          '100%': { transform: 'translateY(100%)' },
        },
      },
    },
  },
  plugins: [],
};
