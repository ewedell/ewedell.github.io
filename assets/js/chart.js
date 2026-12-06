/* Citations-per-year histogram on the Publications page.
   The data comes from _data/scholar.json (written by scripts/update_scholar.py),
   which Jekyll inlines into the page as window.SCHOLAR_PER_YEAR. */

(function () {
  var perYear = window.SCHOLAR_PER_YEAR || [];
  var canvas = document.getElementById('histogram');
  if (!canvas || !perYear.length || typeof Chart === 'undefined') return;

  /* Wrap the canvas in a box sized to the number of bars but never wider than
     the page, and let Chart.js fill the box (fits on phones). */
  var colWidth = 60;
  var box = document.createElement('div');
  box.style.position = 'relative';
  box.style.height = '200px';
  box.style.width = (perYear.length + 1) * colWidth + 'px';
  box.style.maxWidth = '100%';
  canvas.parentNode.insertBefore(box, canvas);
  box.appendChild(canvas);

  new Chart(canvas, {
    type: 'bar',
    data: {
      labels: perYear.map(function (d) { return d.year; }),
      datasets: [{
        data: perYear.map(function (d) { return d.citations; }),
        borderWidth: 0,
        backgroundColor: 'rgba(50, 50, 50, 0.8)',
        barThickness: 20
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      events: [], /* no hover effects */
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true } }
    }
  });
})();
