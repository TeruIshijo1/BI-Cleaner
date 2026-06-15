/* app.js — Lógica de UI global de hospital_bi_cleaner */

// Animar barras de score al cargar la página
document.addEventListener("DOMContentLoaded", () => {
  animateScoreBars();
  animateRings();
});

function animateScoreBars() {
  document.querySelectorAll(".score-bar[data-score]").forEach(bar => {
    const target = parseFloat(bar.dataset.score || 0);
    bar.style.width = "0";
    requestAnimationFrame(() => {
      setTimeout(() => {
        bar.style.width = target + "%";
      }, 80);
    });
  });
}

function animateRings() {
  document.querySelectorAll(".ring-fill").forEach(ring => {
    const total   = 326.7;
    const current = parseFloat(ring.getAttribute("stroke-dashoffset") || total);
    ring.setAttribute("stroke-dashoffset", total);
    setTimeout(() => {
      ring.style.transition = "stroke-dashoffset 1.2s cubic-bezier(0.4,0,0.2,1)";
      ring.setAttribute("stroke-dashoffset", current);
    }, 150);
  });
}

// Auto-dismiss flash messages after 5s
document.querySelectorAll(".flash").forEach(f => {
  setTimeout(() => {
    f.style.transition = "opacity 0.4s";
    f.style.opacity    = "0";
    setTimeout(() => f.remove(), 400);
  }, 5000);
});

// Formatea números con separador de miles (usado en templates vía filter)
// También disponible globalmente para uso manual
function formatNum(n) {
  return Number(n).toLocaleString("es-MX");
}
