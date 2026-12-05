import js from '@eslint/js'
import globals from 'globals'
import jsxA11y from 'eslint-plugin-jsx-a11y'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores([
    'dist',
    'node_modules',
    'src-tauri/target',
    'src-tauri/runtime',
    'src-tauri/web',
  ]),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      ecmaVersion: 2020,
      globals: globals.browser,
    },
  },
  {
    // Accessibility guard. A label that is not tied to its control leaves the
    // field without an announced name, which no test caught: the label and
    // the input both render, they just are not associated. Only the rules the
    // codebase actually satisfies are enabled, so lint fails on regressions
    // instead of drowning the suite in pre-existing noise.
    files: ['**/*.tsx'],
    plugins: { 'jsx-a11y': jsxA11y },
    rules: {
      'jsx-a11y/label-has-associated-control': [
        'error',
        { assert: 'either', depth: 3 },
      ],
    },
  },
  {
    // Standalone browser harness mounts its own root; it is not an HMR module.
    files: ['tests/control-harness.tsx'],
    rules: { 'react-refresh/only-export-components': 'off' },
  },
  {
    // Store tests intentionally use compact partial fixtures to exercise
    // slice composition; production code remains typechecked strictly.
    files: ['**/*.test.{ts,tsx}'],
    rules: { '@typescript-eslint/no-explicit-any': 'off' },
  },
])
