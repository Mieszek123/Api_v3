/** Magidoc static GraphQL documentation (GitLab Pages). */
export default {
  introspection: {
    type: "sdl",
    paths: ["graphql/schema.graphql"],
  },
  website: {
    template: "carbon-multi-page",
    options: {
      appTitle: "Testforge API v3",
      siteRoot: "/api_v3",
      queryGenerationFactories: {
        UUID: "00000000-0000-4000-8000-000000000001",
        Date: "2026-01-01",
        DateTime: "2026-01-01T12:00:00Z",
        Decimal: "1.00",
      },
      pages: [
        {
          title: "Introduction",
          content: `
# Testforge API v3

Auto-generated GraphQL documentation from the Strawberry schema.

- Live endpoint: [https://api.testforge.pl/graphql](https://api.testforge.pl/graphql) (GraphiQL)
- Schema SDL artifact: \`graphql/schema.graphql\` (CI)
`,
        },
      ],
    },
  },
}
