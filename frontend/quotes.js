/* Daily training quotes — one per day, no author names. */
(() => {
  const QUOTES = [
    "You don't have to feel ready. You have to start.",
    "Strength is built on ordinary days.",
    "One honest rep beats ten rushed ones.",
    "Form first. Weight follows.",
    "Rest is part of training, not a break from it.",
    "Add a little. Repeat.",
    "Compete with your last session, nobody else.",
    "Train for the life you want at sixty.",
    "Progress hides until you look back a month.",
    "Good day or bad day, the work still counts.",
  ];

  function dailyQuote(date = new Date()) {
    const start = new Date(date.getFullYear(), 0, 0);
    const dayOfYear = Math.floor((date - start) / 86400000);
    return QUOTES[Math.abs(dayOfYear) % QUOTES.length];
  }

  function applyQuotes(root = document) {
    const text = dailyQuote();
    root.querySelectorAll("[data-daily-quote]").forEach((el) => {
      el.textContent = text;
    });
  }

  window.IMPULSO_QUOTES = QUOTES.slice();
  window.dailyQuote = dailyQuote;
  window.applyDailyQuotes = applyQuotes;

  document.addEventListener("DOMContentLoaded", () => applyQuotes());
})();
