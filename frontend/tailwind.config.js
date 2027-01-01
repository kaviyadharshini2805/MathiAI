/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        gov: {
          blue: '#1E3A8A',
          gold: '#F59E0B',
          dark: '#0F172A',
          light: '#F8FAFC'
        }
      }
    },
  },
  plugins: [],
}
