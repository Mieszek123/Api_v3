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
      appDescription: "GraphQL schema documentation for egzaminy/api_v3",
      siteRoot: "/api_v3",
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
