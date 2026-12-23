import type { NextConfig } from "next";

const config: NextConfig = {
  output: "export", // một bản build cho web và Capacitor
  trailingSlash: true,
  reactStrictMode: true,
  agentRules: false,
  reactCompiler: true,
  images: { unoptimized: true },
};

export default config;
