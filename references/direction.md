# Art direction and interface critique

Start with the audience's task, medium, brand, existing design system and hard constraints. Keep familiar controls, hierarchy and status feedback clear. Use authorized examples to study a specific problem. Extract principles, never copy a distinctive composition or upload private work for inspiration.

## Choose a visual language

Turn adjectives into visible choices. Separate a layout system, period influence, illustration technique and surface effect. Pick a primary direction and at most one supporting accent for a stated reason. Reuse established tokens and components before proposing changes. A style label alone cannot define the product.

| Direction | Translate it into decisions | Check the tradeoff |
|---|---|---|
| Swiss typography | Asymmetric grid, aligned text, scale for hierarchy | Long translations and narrow columns |
| Bauhaus | Geometric construction, few strong colors, modular forms | Control shape and meaning without color |
| Editorial | A lead image, typographic contrast, captions and measured columns | Reading order when columns collapse |
| Utilitarian | Compact rows, tabular numbers, clear separators, persistent labels | Target size and visible focus |
| Japandi | Restrained materials, warm neutrals, deliberate negative space | Muted text and hidden actions |
| Art Deco | Stepped geometry, repeated lines, controlled symmetry | Ornament competing with information |
| Art Nouveau | Organic contours and illustrated framing | Text clarity and crowded edges |
| Memphis | Playful shapes, contrasting patterns, off-axis balance | Visual noise around actions |
| Neo-brutalism | Heavy outlines, flat fills and offset shadows | Disabled, pressed and error states |
| Pixel art | A consistent pixel grid, integer scaling and limited palette | Fine detail and small text readability |
| Mixed media | One photographic anchor with a contrasting drawn layer | Rights, coherent scale and cropping |
| Glassmorphism | A translucent layer with a defined backing surface | Worst-case contrast, reduced transparency and rendering cost |
| Tenebrism | A narrow light source over a dark field | Shadow detail on low-brightness displays |

Brief the work with subject, audience, format, focal point, grid, type roles, color, texture, motion, constraints and exclusions. For open exploration, compare two distinct treatments of the same content at actual size. For a specified direction, refine that one. Explain which observable decision improved the task. Document reusable choices as semantic tokens or examples only after review.

Example. A logistics dashboard needs quick comparison across shifts. Align quantities and timestamps on a utilitarian grid. Save the patterned illustration for the empty state. Check scanning with delayed data, long station names and high contrast. A watch display instead needs a glanceable value and a low-power fallback.

## Compose a static piece

For a poster, cover, infographic or image export, first define physical or pixel size, intended distance, crop, locale, printer or display constraints and delivery format. Write one sentence about what the viewer should notice first. Sketch the mass of image, type and empty space before choosing decoration.

Use an original visual motif drawn from the subject. Align a small hierarchy of text roles. Keep a clear entry point and a quieter area for details. For a series, repeat the grid, vary one compositional decision per piece and check consistency as thumbnails. Preserve exact wording and data. Supply an accessible text equivalent for information carried by the image.

Verify font and image rights, glyph coverage, margins, bleed where required, transparency, resolution and color output. Render and inspect the actual export at thumbnail and delivery size for clipping, crowding, alignment, contrast and missing glyphs. Check every page. Retain the editable source when requested. State which checks were possible.

## Review a working website

Start with a representative task and its real content. Identify the first decision, primary action and recovery. If the logo were hidden, which choices still fit this product? Flag generic decoration only where it harms comprehension or conflicts with the system. Replace gratuitous panels with the natural structure of the data. Respect working patterns.

- Follow keyboard order and visible focus through opening, validation, cancellation and return. Check accessible names, links versus buttons, announcements, labels, autofill, paste, errors and preserved input.
- Try narrow and zoomed layouts, touch without hover, safe areas, dark and forced colors, reduced motion, long localized strings, RTL where supported and slow or missing data. Test empty, partial, error and loading states.
- Check media dimensions, layout shifts, responsive images, back and forward navigation, deep links, state after reload, duplicate submissions and continuity during hydration. Measure before claiming a performance improvement.
- Distinguish code observations from rendered behavior. Give a location, affected task, reproducible evidence, consequence, smallest fix and retest. Record unexamined states. Use [accessibility](accessibility.md) for applicable criteria. Keep web-specific checks off native interfaces.
