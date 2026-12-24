// Evaluate once per keyboard stop on a reviewed local test page.
// Never reads text, form values, URLs, storage or the clipboard.
(() => {
  const el = document.activeElement
  const screen = el?.closest("[data-loom-screen][data-loom-state]")
  if (!screen || !el.id || !el.dataset.loomPrimitive) throw Error("Focus a marked control first")
  const {x, y, width, height} = el.getBoundingClientRect()
  const style = getComputedStyle(el)
  const center = document.elementFromPoint(x + width / 2, y + height / 2)
  const root = document.documentElement
  return {
    screen: screen.dataset.loomScreen, state: screen.dataset.loomState,
    width: window.innerWidth, viewport: root.clientWidth, height: root.clientHeight,
    content: root.scrollWidth,
    key: {
      id: el.id,
      primitive: el.dataset.loomPrimitive,
      rect: [x, y, width, height],
      hit: el.contains(center) && el.checkVisibility({opacityProperty: true, visibilityProperty: true}),
      focusVisible: el.matches(":focus-visible") && style.outlineStyle !== "none" &&
        parseFloat(style.outlineWidth) > 0 && style.outlineColor !== "rgba(0, 0, 0, 0)"
    }
  }
})()
