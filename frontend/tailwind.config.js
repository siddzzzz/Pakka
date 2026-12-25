/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#000000',
        surface: '#0C0C0C',
        panel: '#111111',
        border: '#262626',
        muted: '#737373',
        signal: {
          emerald: '#10B981',
          amber: '#F59E0B',
          gray: '#525252',
          crimson: '#EF4444',
        },
      },
      fontFamily: {
        sans: ['"Space Grotesk"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
    },
  },
  plugins: [],
}
