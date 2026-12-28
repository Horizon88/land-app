// Keep the browser's click path for mouse, keyboard and assistive technology.
// Cancel native tap synthesis before a pan can take over. Track the entire
// excursion so a drag back to its starting point never casts a vote.
function bindDecision(button, decide) {
  let start;
  button.style.touchAction = 'none';
  button.addEventListener('touchstart', event => {
    if (event.cancelable) event.preventDefault();
    start = event.touches.length === 1 ? event.touches[0] : null;
  }, {passive:false});
  function withinTap(point) {
    return start && point && point.identifier === start.identifier &&
      Math.hypot(point.clientX-start.clientX, point.clientY-start.clientY) <= 24;
  }
  button.addEventListener('touchmove', event => {
    if (event.touches.length !== 1 || !withinTap(event.touches[0])) start = null;
  });
  button.addEventListener('touchcancel', () => { start = null; });
  button.addEventListener('touchend', event => {
    const point = event.changedTouches[0];
    const tap = !event.touches.length && withinTap(point);
    start = null;
    if (!tap || !button.isConnected || button.disabled) return;
    const rect = button.getBoundingClientRect();
    if (point.clientX >= rect.left-8 && point.clientX <= rect.right+8 &&
        point.clientY >= rect.top-8 && point.clientY <= rect.bottom+8) decide();
  });
  button.onclick = event => {
    if (event.pointerType !== 'touch' && !event.sourceCapabilities?.firesTouchEvents) decide();
  };
}
