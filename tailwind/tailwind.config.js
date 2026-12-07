/** Tailwind for the About page. Build: cd tailwind && npm install && npm run build
 *  tw- prefix and no preflight, so it never clashes with the Bootstrap styles of the other pages. */
module.exports = {
  prefix: 'tw-',
  content: ['../backend/templates/public/about.html'],
  corePlugins: { preflight: false },
  theme: { extend: { fontFamily: { serif: ['Georgia', 'Cambria', '"Times New Roman"', 'serif'] } } },
};
