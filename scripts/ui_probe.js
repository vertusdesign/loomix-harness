// Invoke on a marked control in a trusted, isolated fixture. No text, URLs, storage or events.
function loomixObserve(el) {
  const {component, state, theme} = el.dataset
  const rect = el.getBoundingClientRect()
  const style = getComputedStyle(el)
  const rgb = /^rgb\(\d+, \d+, \d+\)$/
  const noLayer = s => s.backgroundImage === 'none' && s.opacity === '1' &&
    s.mixBlendMode === 'normal' && s.filter === 'none' && s.maskImage === 'none' &&
    (!s.backdropFilter || s.backdropFilter === 'none')
  const plain = node => noLayer(getComputedStyle(node)) &&
    ['::before', '::after'].every(part => ['none', 'normal'].includes(getComputedStyle(node, part).content))
  // A conservative flat sRGB subset. A human must still confirm the actual text/background pair.
  let flat = rgb.test(style.color) && rgb.test(style.backgroundColor) && style.textShadow === 'none' &&
    (!style.webkitTextFillColor || style.webkitTextFillColor === style.color) &&
    (!style.webkitTextStrokeWidth || style.webkitTextStrokeWidth === '0px') &&
    !style.backgroundClip.includes('text') && style.boxShadow === 'none' && !el.childElementCount && !el.getAnimations().length
  for (let node = el; flat && node; node = node.parentElement) flat = plain(node)
  const visible = rect.width > 0 && rect.height > 0 && rect.left >= 0 && rect.top >= 0 &&
    rect.right <= innerWidth && rect.bottom <= innerHeight &&
    typeof el.checkVisibility === 'function' && el.checkVisibility({opacityProperty: true, visibilityProperty: true}) &&
    el.contains(document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2))
  return {component, state, theme, width: innerWidth, method: flat ? 'computed' : 'unknown',
    foreground: flat ? style.color : null, backgrounds: flat ? [style.backgroundColor] : [],
    font_px: parseFloat(style.fontSize), weight: Number(style.fontWeight), visible}
}
