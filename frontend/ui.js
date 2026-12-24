/* Placeholder cards shown while a list loads */
const skeletons = (n = 6) =>
  Array.from({ length: n }, () => `<div class="card skeleton" aria-hidden="true"><i></i><i></i><i></i></div>`).join("");

document.querySelectorAll("link[data-nonblocking-stylesheet]").forEach((link) => {
  const enableStylesheet = () => {
    link.media = "all";
  };
  if (link.sheet) {
    enableStylesheet();
  } else {
    link.addEventListener("load", enableStylesheet, { once: true });
    link.addEventListener("error", enableStylesheet, { once: true });
  }
});
