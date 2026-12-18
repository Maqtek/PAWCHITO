import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([

  globalIgnores([
    'dist',
    'public/mockServiceWorker.js',
    'src/api/generated/**',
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
      globals: globals.browser,
    },
  },
  {
    files: ['src/test/**/*.{ts,tsx}', '**/*.test.{ts,tsx}'],
    rules: { 'react-refresh/only-export-components': 'off' },
  },
  {
    // Leaflet — только в модуле карты: страницы работают с ClinicMap и LocationPicker (Р-69).
    files: ['src/**/*.{ts,tsx}'],
    ignores: ['src/features/map/**'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          paths: [
            { name: 'leaflet', message: 'Leaflet — только в src/features/map: используйте ClinicMap и LocationPicker.' },
            { name: 'react-leaflet', message: 'Leaflet — только в src/features/map: используйте ClinicMap и LocationPicker.' },
          ],
          patterns: [{ group: ['leaflet/*'], message: 'Leaflet — только в src/features/map.' }],
        },
      ],
    },
  },
])
