---
name: spendly-ui-designer
description: Design and build modern, production-ready UI for the Spendly expense tracker (Flask, Jinja2, plain CSS), matching its existing look. Use this whenever the user wants to design, create, build, redesign, restyle, polish or improve any Spendly page or component, such as "design the expenses page", "create UI for adding an expense", "build a component for category filters" or "improve the dashboard". Also use it when they say a Spendly screen looks dated, cluttered or broken on phones, even if they never say "UI" or "design". Not for backend-only work such as routes, queries or tests.
disable-model-invocation: true
---

# Spendly UI Designer

Design pages and components that look like the same person designed all of Spendly: a calm, modern fintech product with clear figures and plenty of space.

## 1. Learn the current design

The code is the source of truth and it changes, so read it each time rather than relying on memory:

- `CLAUDE.md` for project rules, and any spec in `.claude/specs/` for this page. A spec's limits (for example "hardcoded data only") override the defaults here. Follow CLAUDE.md's subagent policy too.
- `static/css/style.css` for the variables in `:root` and the shared classes
- `templates/base.html` for the layout and blocks
- `templates/profile.html` and `static/css/profile.css`, if present. They are the best reference for signed-in pages: cards, stats, table, category badges and bars.

`landing.css` is a marketing page with its own hardcoded colours. Don't copy it into app pages.

**When the design is unclear, ask for a screenshot.** This applies when the code doesn't settle a choice that matters: the user mentions a look you can't find in the code, or existing pages disagree. Ask for photos of the existing design and say what you need to see. If the code already answers it, carry on without asking.

For a redesign, first name what is wrong with the current page. Fix that and keep what works.

## 2. Decide the structure

Before coding, share a short outline:

- **Layout:** the key sections in order, and how they stack on a phone
- **UX decisions:** the two or three choices that matter, each with its reason

Start from what the user came to the page to do. Make that the most prominent thing and give the page one primary action. Continue straight to the code unless a choice really needs the user's input.

## 3. Build it

**Where code goes**

- Pages: `templates/<page>.html`, extending `base.html`
- Page styles: `static/css/<page>.css`, loaded in `{% block head %}`. No `<style>` tags or `style=` attributes.
- Styles used by two or more pages: `style.css`. Move a class there when a second page needs it, instead of copying it.
- Markup repeated within a page: a Jinja macro
- Behaviour: vanilla JS, and only when HTML and CSS can't do it. `<dialog>`, `<details>` and form validation cover a lot.
- Links and form actions: `url_for()` only

Designing a page doesn't mean building its backend. CLAUDE.md protects stub routes, so implement one only if the task targets it. Otherwise build the template and CSS, and list the variables the route must supply.

**Visual rules**

| Aspect     | Rule                                                                                                                                                                      |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Colour     | Only `var(--…)`. Add a variable to `:root` if one is truly missing. Mostly neutrals, with `--accent` for emphasis and `--danger` only for errors and destructive actions. |
| Spacing    | 8px grid: multiples of `0.5rem`, with `0.25rem` for tight gaps such as icon to text                                                                                       |
| Cards      | `--paper-card`, 1px `--border`, `--radius-md`, `1.5rem` padding                                                                                                           |
| Shadows    | Resting cards rely on their border. Use a soft shadow for things that lift or float (hover, menus, dialogs), defined once as a variable.                                  |
| Type       | `--font-display` for page titles, section headings and headline figures; `--font-body` for the rest                                                                       |
| Money      | `₹1,234.50`, right-aligned in tables, with `font-variant-numeric: tabular-nums`                                                                                           |
| Categories | The `--cat-*` variables. Always show the name too, so colour is never the only signal.                                                                                    |

Remove anything that doesn't help the user read or act. Gradients, decorative illustrations, a row of near-identical cards and an icon on every heading make a page look generic.

**Icons**

Use Lucide through `assets/icons.html`, a Jinja macro holding real icon shapes, because the project has no npm packages. Copy it to `templates/icons.html` if it isn't there yet, then:

```jinja
{% from "icons.html" import icon %}
<button class="btn-primary" type="submit">{{ icon("plus") }} Add expense</button>
<button type="button">{{ icon("trash-2", label="Delete expense") }}</button>
```

- See the names with `grep -o "^    '[a-z0-9-]*'" templates/icons.html`. For another icon, copy its shapes from lucide.dev or Heroicons (24px outline). Don't write SVG paths from memory, because they come out subtly wrong.
- Category icons: Food `utensils`, Transport `bus`, Bills `file-text`, Health `heart-pulse`, Entertainment `clapperboard`, Shopping `shopping-bag`, Other `ellipsis`.
- Use an icon where it speeds up recognition: actions, categories, status and empty states.

**States and access**

- Design the states real data brings: empty (one line and a next step), errors, long names, large amounts and missing descriptions.
- Use real headings, labels, buttons and table headers. Keep a visible focus style, readable contrast, and touch targets of about 44px on phones.
- Breakpoints are 900px and 600px. On phones, important values must be visible without sideways scrolling. A scrolling table usually hides the amount, so give each row two lines instead.

## 4. Check it in the browser

CSS problems rarely show up in code, so look at the page. If a browser is available, run the app on port 5001 and take screenshots at about 1280px and 375px. Sign in as the demo user from `seed_db()` if the page needs it. Headless Chrome won't open a window as narrow as 375px, so put the page in a 375px-wide iframe.

Fix what you find, then run `pytest`. Stop any server you started. If you couldn't look at the page, say so.

## 5. Report

Put the code in the project files instead of pasting it all into chat. If the user only wants a proposal, show the code by file. Finish with:

1. **UI structure:** the layout and key UX decisions, updated if they changed
2. **Files:** what each new or changed file does
3. **Still needed:** data the route must supply, anything left as a stub, and anything you couldn't check
