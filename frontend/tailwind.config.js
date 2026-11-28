/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        ncu: {
          50: '#eef6ff',
          100: '#d9eaff',
          500: '#1f6fd1',
          600: '#1659ad',
          700: '#13478a',
        },
      },
      fontFamily: {
        sans: ['"Noto Sans TC"', '"Microsoft JhengHei"', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
