/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./templates/**/*.html",
    "./registrations/**/*.py",
    "./static/js/**/*.js",
  ],
  theme: {
    extend: {
      colors: {
        cream: "#F2E9DC",
        navy: "#071F34",
        forest: "#413F2F",
        terra: "#956845",
        sage: "#8A785F",
        paper: "#F8F2EA",
      },
      fontFamily: { display: ["Georgia", "serif"] },
    },
  },
  plugins: [],
};
