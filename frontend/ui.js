/* Placeholder cards shown while a list loads */
const skeletons = (n = 6) =>
  Array.from({ length: n }, () => `<div class="card skeleton" aria-hidden="true"><i></i><i></i><i></i></div>`).join("");
