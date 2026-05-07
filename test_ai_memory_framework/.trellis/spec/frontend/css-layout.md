# CSS Layout Guidelines

> Flex scroll chain patterns and common pitfalls for single-file HTML demos.

---

## Critical Rule: Flex Scroll Chain

When building a scrollable region inside a nested flex layout, **every flex ancestor** in the chain must have `min-height: 0`. Without it, flex items default to `min-height: auto` and refuse to shrink, breaking `overflow-y: auto` on any descendant.

### The Full Chain Pattern

```
body (flex column, height: 100vh)
  └── .main (flex: 1, min-height: 0, overflow: hidden)      ← MUST have min-height: 0
        └── .panel (flex column, min-height: 0)              ← MUST have min-height: 0
              └── .scroll-container (flex: 1, min-height: 0, overflow-y: auto)  ← MUST have min-height: 0
                    └── content (expands freely)
```

**Every link in the chain matters.** Missing one `min-height: 0` silently breaks scrolling for everything below it.

### Wrong vs Correct

#### Wrong — scroll silently breaks
```css
.panel {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  /* missing min-height: 0 */
}
.scroll-container {
  flex: 1;
  overflow-y: auto;
  /* missing min-height: 0 */
}
```

#### Correct
```css
.panel {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-height: 0;  /* required */
}
.scroll-container {
  flex: 1;
  min-height: 0;  /* required even on the scroll container itself */
  overflow-y: auto;
}
```

### Checklist When Adding a Scroll Region

- [ ] The scrollable div has `overflow-y: auto` (or `scroll`)
- [ ] The scrollable div has `flex: 1` and `min-height: 0`
- [ ] Every flex-column ancestor up to a fixed-height root also has `min-height: 0`
- [ ] No ancestor has a fixed height unless intentional (use flex instead of calc)

---

## Common Mistake: Duplicate `display` in Inline Style

When an element starts hidden (`display: none`) and has other flex properties set as inline styles, do **not** include both `display: none` and `display: flex` in the same `style` attribute. The browser applies the last one, making the element visible immediately.

#### Wrong
```html
<!-- display:flex overrides display:none — element is always visible! -->
<div id="panel" style="display:none; flex:1; min-height:0; display:flex;">
```

#### Correct
```html
<!-- Only one display value in inline style -->
<div id="panel" style="display:none; flex:1; min-height:0;">
<!-- JS sets display:flex when needed -->
```
```javascript
panel.style.display = 'flex';  // in switchMode()
```

**Root cause**: When adding flex-layout properties to a hidden element, copy-paste or editing can accidentally insert a second `display` property at the end.

---

## Common Mistake: `calc()` Magic Numbers for Flex Children

Do not use `calc(100% - Npx)` to subtract a sibling's height. It creates a fragile dependency on exact pixel heights.

#### Wrong
```html
<div class="panel">
  <div class="panel-header">Header</div>              <!-- 33px tall -->
  <div class="content" style="height: calc(100% - 33px);">…</div>
</div>
```

#### Correct
```html
<div class="panel" style="display:flex; flex-direction:column;">
  <div class="panel-header" style="flex-shrink:0;">Header</div>
  <div class="content" style="flex:1; min-height:0; overflow-y:auto;">…</div>
</div>
```

Use `flex: 1` on the expanding child and `flex-shrink: 0` on the fixed-height sibling instead.

---

## Pattern: Per-Card Scrollable Body

For lists where each item/card may have long content, give each card body its own `max-height` and `overflow-y: auto` rather than relying solely on the outer container scroll. This prevents any single card from monopolising the viewport.

```css
.card-body {
  padding: 10px 12px;
  min-height: 0;
  max-height: clamp(180px, 36vh, 360px);
  overflow-y: auto;
}
```

Two scroll layers (outer list + inner card) are acceptable here; the outer layer navigates between cards, the inner layer reveals full card content.
