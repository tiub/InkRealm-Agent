import fs from "fs";
import path from "path";

import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import AutoImport from "unplugin-auto-import/vite";
import { defineConfig } from "vite";
import checker from "vite-plugin-checker";
import * as lucideIcons from "lucide-react";

const allLucideExports = Object.keys(lucideIcons).filter((key) => key !== "default");

function getUsedLucideIcons() {
  const usedIcons = new Set<string>();
  const srcPath = path.resolve(__dirname, "./src");

  function scanDirectory(dir: string) {
    if (!fs.existsSync(dir)) {
      return;
    }

    for (const file of fs.readdirSync(dir)) {
      const filePath = path.join(dir, file);
      const stat = fs.statSync(filePath);

      if (stat.isDirectory()) {
        scanDirectory(filePath);
        continue;
      }

      if (!/\.(tsx?|jsx?)$/.test(file)) {
        continue;
      }

      const content = fs.readFileSync(filePath, "utf-8");
      for (const icon of allLucideExports) {
        const patterns = [
          new RegExp(`<${icon}[\\s/>]`, "g"),
          new RegExp(`[{\\s,=:]${icon}[\\s,})]`, "g"),
        ];

        if (patterns.some((pattern) => pattern.test(content))) {
          usedIcons.add(icon);
        }
      }
    }
  }

  scanDirectory(srcPath);
  return Array.from(usedIcons);
}

const usedLucideIcons = getUsedLucideIcons();

export default defineConfig({
  base: "/static/",
  plugins: [
    react(),
    tailwindcss(),
    AutoImport({
      dts: "auto-imports.d.ts",
      include: [/\.[tj]sx?$/],
      imports: [
        "react",
        {
          "lucide-react": usedLucideIcons,
        },
      ],
      eslintrc: {
        enabled: false,
      },
    }),
    checker({
      typescript: {
        tsconfigPath: "tsconfig.app.json",
      },
      enableBuild: true,
    }),
  ],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  build: {
    outDir: path.resolve(__dirname, "../agentworld_app/src/agentworld_app/web/static"),
    emptyOutDir: true,
  },
});
