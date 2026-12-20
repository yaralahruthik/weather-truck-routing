import { defineConfig } from "orval";

export default defineConfig({
  api: {
    input: "../api/openapi.json",
    output: {
      target: "./src/api/generated/api.ts",
      schemas: "./src/api/generated/model",
      mode: "single",
      namingConvention: "kebab-case",
      client: "react-query",
      httpClient: "fetch",
      clean: true,
      override: {
        fetch: { includeHttpResponseReturnType: false },
        mutator: { path: "./src/api/request.ts", name: "request" },
        query: { useQuery: true, signal: true },
      },
    },
  },
});
