import next from "eslint-config-next/core-web-vitals";
import ts from "eslint-config-next/typescript";

const config = [
  ...next,
  ...ts,
  { ignores: [".next/**", "out/**", "public/sw.js", "storybook-static/**", "next-env.d.ts"] },
  {
    files: ["app/**/*.tsx", "components/**/*.tsx"],
    ignores: ["**/*.stories.tsx"],
    rules: {
      // Màu chỉ nằm ở design/tokens.css (§14.9)
      "no-restricted-syntax": [
        "error",
        { selector: "Literal[value=/#[0-9a-fA-F]{6}\\b/]", message: "Dùng token màu trong design/tokens.css." },
      ],
    },
  },
];

export default config;
