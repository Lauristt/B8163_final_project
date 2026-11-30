document.addEventListener('DOMContentLoaded', () => {
  const picker = document.getElementById('loss-month');
  if (picker) {
    const update = () => {
      const image = document.getElementById('loss-image');
      image.src = `_static/figures/analytics/bleeding_by_period/${picker.value}.png`;
      image.alt = `Three largest losing positions for execution ${picker.value}`;
      document.getElementById('loss-svg').href = `_static/figures/analytics/bleeding_by_period/${picker.value}.svg`;
      document.getElementById('loss-caption').textContent = `Execution date: ${picker.value}. Ranked by negative contribution to entry NAV, after borrowing costs.`;
    };
    picker.addEventListener('change', update);
    update();
  }
});
