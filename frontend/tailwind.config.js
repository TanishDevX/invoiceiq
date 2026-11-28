/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          '-apple-system',
          'BlinkMacSystemFont',
          '"Segoe UI"',
          'Roboto',
          '"Helvetica Neue"',
          'Arial',
          'sans-serif',
        ],
      },
      colors: {
        decision: {
          approve: { DEFAULT: '#10b981', light: '#d1fae5', text: '#065f46' },
          review:  { DEFAULT: '#f59e0b', light: '#fef3c7', text: '#78350f' },
          hold:    { DEFAULT: '#f97316', light: '#ffedd5', text: '#7c2d12' },
          reject:  { DEFAULT: '#ef4444', light: '#fee2e2', text: '#7f1d1d' },
        },
      },
    },
  },
  plugins: [],
}
