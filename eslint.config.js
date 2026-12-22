import js from "@eslint/js";
import tsPlugin from "@typescript-eslint/eslint-plugin";
import tsParser from "@typescript-eslint/parser";
import prettierConfig from "eslint-config-prettier";
import importPlugin from "eslint-plugin-import";
import simpleImportSort from "eslint-plugin-simple-import-sort";
import sveltePlugin from "eslint-plugin-svelte";
import svelteParser from "svelte-eslint-parser";

export default [
  js.configs.recommended,
  {
    files: ["**/*.{js,ts,svelte}"],
    plugins: {
      "@typescript-eslint": tsPlugin,
      svelte: sveltePlugin,
      "simple-import-sort": simpleImportSort,
      import: importPlugin,
    },
    languageOptions: {
      parser: tsParser,
      parserOptions: {
        ecmaVersion: 2020,
        sourceType: "module",
        extraFileExtensions: [".svelte"],
      },
      globals: {
        // Browser globals
        window: "readonly",
        document: "readonly",
        console: "readonly",
        fetch: "readonly",
        setTimeout: "readonly",
        clearTimeout: "readonly",
        Blob: "readonly",
        URL: "readonly",
        URLSearchParams: "readonly",
        HTMLDivElement: "readonly",
        CustomEvent: "readonly",
        ResizeObserver: "readonly",
        // DOM types
        Event: "readonly",
        Element: "readonly",
        EventTarget: "readonly",
        HTMLElement: "readonly",
        KeyboardEvent: "readonly",
        HTMLInputElement: "readonly",
        HTMLSelectElement: "readonly",
        MouseEvent: "readonly",
        WheelEvent: "readonly",
        PointerEvent: "readonly",
        FocusEvent: "readonly",
        Node: "readonly",
        HTMLButtonElement: "readonly",
        navigator: "readonly",
        Document: "readonly",
        Storage: "readonly",
        // Node.js globals
        process: "readonly",
      },
    },
    rules: {
      ...tsPlugin.configs.recommended.rules,
      ...sveltePlugin.configs.recommended.rules,
      "simple-import-sort/imports": "error",
      "simple-import-sort/exports": "error",
      "import/first": "error",
      "import/newline-after-import": "error",
      "import/no-duplicates": "error",
      "svelte/no-at-html-tags": "off",
      "no-undef": "error",
      "@typescript-eslint/no-unused-expressions": [
        "error",
        {
          allowShortCircuit: true,
          allowTernary: true,
          allowTaggedTemplates: true,
        },
      ],
    },
  },
  {
    files: ["**/*.svelte"],
    languageOptions: {
      parser: svelteParser,
      parserOptions: {
        parser: tsParser,
      },
    },
  },
  prettierConfig,
];
