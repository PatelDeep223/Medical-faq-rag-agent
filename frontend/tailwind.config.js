/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './pages/**/*.{js,ts,jsx,tsx,mdx}',
    './components/**/*.{js,ts,jsx,tsx,mdx}',
    './app/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        // Reva teal — single brand system (unifies chat widget + landing)
        primary: {
          50: '#ecfeff',
          100: '#cffafe',
          200: '#a5f3f5',
          300: '#67e5ea',
          400: '#1AC8D0', // --reva-teal-400 · gradient start
          500: '#12B0BC', // --reva-teal-500 · hover / mid
          600: '#0B93A6', // --reva-teal-600 · solid primary / gradient end
          700: '#0a7d8e',
          800: '#0c6675',
          900: '#0e5562',
        },
        accent: {
          50: '#ecfeff',
          100: '#cffafe',
          400: '#1AC8D0',
          500: '#16C2CB', // --reva-accent · wordmark accent dot
          600: '#0B93A6',
          700: '#0a7d8e',
        },
        ink: '#0A1628', // --reva-ink · dark sections / wordmark
      },
      fontFamily: {
        sans: ['var(--font-inter)', 'system-ui', 'sans-serif'],
      },
      animation: {
        'slide-up': 'slideUp 0.3s ease-out',
        'fade-in': 'fadeIn 0.2s ease-in',
      },
      keyframes: {
        slideUp: {
          '0%': { transform: 'translateY(20px)', opacity: '0' },
          '100%': { transform: 'translateY(0)', opacity: '1' },
        },
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
      },
    },
  },
  plugins: [],
}
