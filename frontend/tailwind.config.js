/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#FAF9F6',
        card: '#FFFFFF',
        hairline: '#EAE7E1',
        ink: '#18181B',
        subtle: '#71717A',
        signal: {
          emerald: '#059669',
          amber: '#D97706',
          coral: '#E11D48',
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        soft: '0 2px 12px -2px rgba(24, 24, 27, 0.06), 0 1px 3px rgba(24, 24, 27, 0.04)',
        lifted: '0 12px 32px -8px rgba(24, 24, 27, 0.12), 0 2px 6px rgba(24, 24, 27, 0.05)',
      },
    },
  },
  plugins: [],
}
