/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Design System Colors
        background: '#F6F8FB',
        foreground: '#111827',
        primary: '#3B82F6',
        'primary-dark': '#2563EB',
        secondary: '#10B981',
        accent: '#F59E0B',
        muted: '#F3F4F6',
        border: '#E5E7EB',
      },
      fontFamily: {
        sans: ['-apple-system', 'BlinkMacSystemFont', 'Segoe UI', 'Roboto', 'Helvetica Neue', 'Arial', 'sans-serif'],
      },
      borderRadius: {
        'md': '6px',
        'lg': '8px',
      },
      boxShadow: {
        'none': 'none',
      },
      transitionDuration: {
        '200': '200ms',
        '300': '300ms',
      },
    },
  },
  plugins: [],
}
