// GENERATED FILE. DO NOT EDIT.
// Source: design/tokens/adamago.json
// Regenerate: python3 design/tokens/scripts/build_tokens.py (or: make tokens)
//
// Tailwind CSS preset. Import design/tokens/build/tokens.css once (it defines
// the CSS variables used here), then add this file to `presets`.
// Colors support opacity modifiers, e.g. `bg-primary/10`.

/** @type {import('tailwindcss').Config} */
module.exports = {
  // Colors switch through CSS variables, so `dark:` is rarely needed.
  darkMode: ['selector', '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        "primary": 'rgb(var(--ag-color-primary-rgb) / <alpha-value>)',
        "action": 'rgb(var(--ag-color-action-rgb) / <alpha-value>)',
        "on-action": 'rgb(var(--ag-color-on-action-rgb) / <alpha-value>)',
        "action-pressed": 'rgb(var(--ag-color-action-pressed-rgb) / <alpha-value>)',
        "primary-soft": 'rgb(var(--ag-color-primary-soft-rgb) / <alpha-value>)',
        "on-primary-soft": 'rgb(var(--ag-color-on-primary-soft-rgb) / <alpha-value>)',
        "accent": 'rgb(var(--ag-color-accent-rgb) / <alpha-value>)',
        "on-accent": 'rgb(var(--ag-color-on-accent-rgb) / <alpha-value>)',
        "accent-text": 'rgb(var(--ag-color-accent-text-rgb) / <alpha-value>)',
        "bg": 'rgb(var(--ag-color-bg-rgb) / <alpha-value>)',
        "surface": 'rgb(var(--ag-color-surface-rgb) / <alpha-value>)',
        "surface-2": 'rgb(var(--ag-color-surface-2-rgb) / <alpha-value>)',
        "border": 'rgb(var(--ag-color-border-rgb) / <alpha-value>)',
        "text": 'rgb(var(--ag-color-text-rgb) / <alpha-value>)',
        "text-secondary": 'rgb(var(--ag-color-text-secondary-rgb) / <alpha-value>)',
        "success": 'rgb(var(--ag-color-success-rgb) / <alpha-value>)',
        "warning": 'rgb(var(--ag-color-warning-rgb) / <alpha-value>)',
        "error": 'rgb(var(--ag-color-error-rgb) / <alpha-value>)',
        "info": 'rgb(var(--ag-color-info-rgb) / <alpha-value>)',
        "icon-line": 'rgb(var(--ag-color-icon-line-rgb) / <alpha-value>)',
        "icon-accent": 'rgb(var(--ag-color-icon-accent-rgb) / <alpha-value>)',
        "icon-accent-muted": 'rgb(var(--ag-color-icon-accent-muted-rgb) / <alpha-value>)',
        "icon-bg": 'rgb(var(--ag-color-icon-bg-rgb) / <alpha-value>)',
        "icon-selected-bg": 'rgb(var(--ag-color-icon-selected-bg-rgb) / <alpha-value>)',
        "icon-selected-line": 'rgb(var(--ag-color-icon-selected-line-rgb) / <alpha-value>)',
      },
      fontFamily: {
        "display": ['var(--ag-font-display)'],
        "sans": ['var(--ag-font-body)'],
        "ethiopic": ['var(--ag-font-ethiopic)'],
      },
      fontSize: {
        "display": [
          'var(--ag-text-display-size)',
          { lineHeight: 'var(--ag-text-display-line-height)', fontWeight: 'var(--ag-text-display-weight)' },
        ],
        "h1": [
          'var(--ag-text-heading1-size)',
          { lineHeight: 'var(--ag-text-heading1-line-height)', fontWeight: 'var(--ag-text-heading1-weight)' },
        ],
        "h2": [
          'var(--ag-text-heading2-size)',
          { lineHeight: 'var(--ag-text-heading2-line-height)', fontWeight: 'var(--ag-text-heading2-weight)' },
        ],
        "title": [
          'var(--ag-text-title-size)',
          { lineHeight: 'var(--ag-text-title-line-height)', fontWeight: 'var(--ag-text-title-weight)' },
        ],
        "body": [
          'var(--ag-text-body-size)',
          { lineHeight: 'var(--ag-text-body-line-height)', fontWeight: 'var(--ag-text-body-weight)' },
        ],
        "body-sm": [
          'var(--ag-text-body-small-size)',
          { lineHeight: 'var(--ag-text-body-small-line-height)', fontWeight: 'var(--ag-text-body-small-weight)' },
        ],
        "caption": [
          'var(--ag-text-caption-size)',
          { lineHeight: 'var(--ag-text-caption-line-height)', fontWeight: 'var(--ag-text-caption-weight)' },
        ],
      },
      // Same keys as Tailwind's default scale (1 = 4 px), limited to the token scale.
      spacing: {
        "1": 'var(--ag-space-4)',
        "2": 'var(--ag-space-8)',
        "3": 'var(--ag-space-12)',
        "4": 'var(--ag-space-16)',
        "5": 'var(--ag-space-20)',
        "6": 'var(--ag-space-24)',
        "8": 'var(--ag-space-32)',
        "10": 'var(--ag-space-40)',
        "12": 'var(--ag-space-48)',
      },
      borderRadius: {
        "input": 'var(--ag-radius-input)',
        "button": 'var(--ag-radius-button)',
        "card": 'var(--ag-radius-card)',
        "sheet": 'var(--ag-radius-sheet)',
        "chip": 'var(--ag-radius-chip)',
      },
      boxShadow: {
        "card": 'var(--ag-shadow-card)',
        "float": 'var(--ag-shadow-float)',
      },
    },
  },
};
